# -*- coding: utf-8 -*-
"""
工具链发现：PATH 扫描 → 常见目录扫描 → toolchain.json 缓存。

流程（供 skill 的 discover_toolchain 调用）：
  ① 扫描 PATH 环境变量：where arm-none-eabi-gcc / cmake / ninja / make / openocd
  ② 常见安装目录兜底扫描（找不到时）
  ③ 仍缺项 → 返回缺失清单，由 skill 提示用户给目录
  ④ 用户给目录 → 在该目录再次扫描验证
  ⑤ 结果缓存到 <project_dir>/toolchain.json，下次直接读缓存

toolchain.json 结构：
{
  "gcc":  "D:/.../bin/arm-none-eabi-gcc.exe",
  "cmake": "D:/.../cmake.exe",
  "ninja": "D:/.../ninja.exe",
  "make":  "D:/.../make.exe",
  "openocd": "D:/.../openocd.exe",
  "probe": "stlink",          # stlink/jlink/daplink（用户确认或自动识别）
  "chip": "stm32f103c8",      # 从 CMakeLists 或用户提供
  "found_via": "path|dir|user",
}
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

TOOL_NAMES = {
    "gcc": "arm-none-eabi-gcc",
    "cmake": "cmake",
    "ninja": "ninja",
    "make": "make",
    "openocd": "openocd",
}

# 常见安装目录兜底（Windows）
FALLBACK_DIRS = [
    r"C:\Program Files (x86)\GNU Arm Embedded Toolchain",
    r"C:\Program Files\GNU Arm Embedded Toolchain",
    r"C:\Program Files (x86)\STMicroelectronics\STM32CubeIDE",
    r"C:\ST\STM32CubeIDE",
    r"C:\Program Files\OpenOCD",
    r"C:\Program Files (x86)\OpenOCD",
    r"C:\Program Files\CMake",
    r"C:\Program Files\Ninja",
]

CACHE_NAME = "toolchain.json"


def _find_in_dir(root: str | Path, exe: str) -> str:
    """在目录树中递归查找指定 exe。"""
    root = Path(root)
    if not root.exists():
        return ""
    for p in root.rglob(exe + ".exe"):
        return str(p)
    for p in root.rglob(exe):
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return ""


def _scan_path() -> dict:
    found = {}
    for key, name in TOOL_NAMES.items():
        path = shutil.which(name)
        if path:
            found[key] = path
    return found


def _scan_fallback_dirs() -> dict:
    found = {}
    for key, name in TOOL_NAMES.items():
        if key in found:
            continue
        for d in FALLBACK_DIRS:
            p = _find_in_dir(d, name)
            if p:
                found[key] = p
                break
    return found


# STM32CubeCLT 特有子目录结构（工具分散安装）
CUBECLT_SUBDIRS = {
    "gcc":    ["GNU-tools-for-STM32/bin", "bin"],
    "cmake":  ["CMake/bin", "cmake/bin"],
    "ninja":  ["Ninja/bin", "ninja/bin"],
    "make":   ["make/bin", "GNU-tools-for-STM32/bin"],
    "openocd": ["openocd/bin", "bin"],
}


def _scan_user_dirs(user_dirs: list | None) -> dict:
    """扫描用户给出的目录。每个目录支持两种形态：
      a) 直接含 bin（bin 下有 gcc 等）
      b) STM32CubeCLT 根目录（工具在 CUBECLT_SUBDIRS 子目录）
    """
    found = {}
    for d in user_dirs or []:
        base = Path(d)
        if not base.exists():
            continue
        for key, name in TOOL_NAMES.items():
            if key in found:
                continue
            # 优先匹配 STM32CubeCLT 已知子目录
            for sub in CUBECLT_SUBDIRS.get(key, []):
                p = base / sub / (name + ".exe")
                if p.exists():
                    found[key] = str(p)
                    break
                p = base / sub / name
                if p.is_file() and os.access(p, os.X_OK):
                    found[key] = str(p)
                    break
            if key not in found:
                # 全树递归兜底
                p = _find_in_dir(base, name)
                if p:
                    found[key] = p
    return found


def discover(project_dir: str | Path, user_dirs: list | None = None,
             use_cache: bool = True) -> dict:
    """扫描工具链，优先级：
       ① 用户给出的目录（含 STM32CubeCLT 根目录）—— 最高优先
       ② 系统环境变量 PATH
       ③ 常见安装目录兜底
       全无 → missing 报错，由 skill 提示用户给出目录。
    """
    project_dir = Path(project_dir)
    cache_path = project_dir / CACHE_NAME

    if use_cache and cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        if cached.get("found_via") == "user" or cached.get("complete"):
            return {"found": cached, "missing": [],
                    "toolchain_json_path": str(cache_path),
                    "from_cache": True}

    # ① 用户目录优先
    found = _scan_user_dirs(user_dirs)
    found_via = "user"

    # ② 系统变量补缺
    if len(found) < len(TOOL_NAMES):
        path_found = _scan_path()
        for k, v in path_found.items():
            if k not in found:
                found[k] = v
                found_via = "path"

    # ③ 常见安装目录补缺
    if len(found) < len(TOOL_NAMES):
        fallback = _scan_fallback_dirs()
        for k, v in fallback.items():
            if k not in found:
                found[k] = v
                found_via = "fallback"

    missing = [k for k in TOOL_NAMES if k not in found]

    config = {
        **{k: found.get(k, "") for k in TOOL_NAMES},
        "probe": "",          # 待确认/自动识别
        "chip": "",           # 从 CMakeLists 解析或用户提供
        "found_via": found_via,
        "complete": len(missing) == 0,
    }
    project_dir.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(config, ensure_ascii=False, indent=2),
                          encoding="utf-8")

    # 全无 → 报错，让用户给出目录
    if missing:
        return {"found": config, "missing": missing,
                "error": "工具链缺项: " + ", ".join(missing) +
                         "。请提供工具所在目录（如 STM32CubeCLT 根目录）",
                "toolchain_json_path": str(cache_path), "from_cache": False}

    return {"found": config, "missing": [],
            "toolchain_json_path": str(cache_path), "from_cache": False}


def resolve_cmake_info(project_dir: str | Path) -> dict:
    """从 CMakeLists.txt 解析芯片型号/源文件（尽量不执行 cmake）。"""
    project_dir = Path(project_dir)
    cmake_txt = project_dir / "CMakeLists.txt"
    info = {"chip": "", "project_name": "", "source_files": []}
    if not cmake_txt.exists():
        return info
    text = cmake_txt.read_text(encoding="utf-8", errors="replace")
    import re
    m = re.search(r"project\s*\(\s*(\w+)", text, re.I)
    if m:
        info["project_name"] = m.group(1)
    # 常见芯片宏：-DSTM32F103xB / stm32f103c8 / CORE_M3
    m = re.search(r"STM32F\d+\w*", text)
    if m:
        info["chip"] = m.group(0).lower()
    m = re.search(r"add_executable\s*\(\s*\w+\s+([^)]+)", text)
    if m:
        info["source_files"] = [s.strip() for s in m.group(1).split()
                                if s.strip()]
    return info


def validate_user_dir(directory: str | Path) -> dict:
    """验证用户给的目录里有哪些工具，返回发现结果。"""
    directory = Path(directory)
    if not directory.exists():
        return {"valid": False, "message": f"目录不存在: {directory}",
                "found": {}}
    found = {}
    for key, name in TOOL_NAMES.items():
        p = _find_in_dir(directory, name)
        if p:
            found[key] = p
    return {"valid": len(found) > 0, "found": found,
            "message": f"在 {directory} 找到 {len(found)} 个工具"}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--dir", action="append", help="用户补充的工具目录")
    a = ap.parse_args()
    r = discover(a.project, a.dir)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    print("cmake:", json.dumps(resolve_cmake_info(a.project), ensure_ascii=False))
