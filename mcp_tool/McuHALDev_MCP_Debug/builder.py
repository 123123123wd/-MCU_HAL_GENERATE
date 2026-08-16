# -*- coding: utf-8 -*-
"""
编译器：调用 cmake + ninja/make 编译工程。

输入：工程目录（含 CMakeLists.txt）+ toolchain.json
输出：.elf/.hex 路径 + 编译日志（结构化错误行）。

流程：
  ① 读 toolchain.json（工具路径）与 CMakeLists.txt（芯片/源文件）
  ② 若缺 CMakeLists 或用户用 Makefile/Keil，走备用路径（见 builder_fallback）
  ③ cmake -S <proj> -B <build> -G Ninja -DCMAKE_TOOLCHAIN_FILE=<交叉编译器>
  ④ cmake --build <build> → 捕获 stdout/stderr，提取错误行
  ⑤ 定位产物 .elf/.hex，返回

编译错误提取：匹配 "file.c:line:col: error:" 等格式，供 skill 定位。
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import feedback

ERROR_RE = re.compile(r"(.+?\.c):(\d+):(\d+):\s*(error|warning):\s*(.+)")


def _load_toolchain(project_dir: Path) -> dict:
    tc = project_dir / "toolchain.json"
    if tc.exists():
        return json.loads(tc.read_text(encoding="utf-8"))
    return {}


def _parse_build_log(log: str) -> list[dict]:
    errors = []
    for m in ERROR_RE.finditer(log):
        errors.append({
            "file": m.group(1), "line": int(m.group(2)),
            "col": int(m.group(3)), "level": m.group(4),
            "msg": m.group(5),
        })
    return errors


def build(project_dir: str | Path) -> dict:
    """编译工程。返回统一反馈（含 artifacts.elf/.hex 与日志）。"""
    project_dir = Path(project_dir)
    tc = _load_toolchain(project_dir)
    if not tc.get("cmake") or not tc.get("gcc"):
        return feedback.fail("build", "env",
                             "toolchain.json 缺少 cmake/gcc，先跑 discover_toolchain")

    cmake = tc["cmake"]
    build_dir = project_dir / "build"
    build_dir.mkdir(exist_ok=True)

    # 交叉编译器前缀目录
    gcc_dir = Path(tc["gcc"]).parent
    toolchain_prefix = str(gcc_dir / "arm-none-eabi-")

    cmd_configure = [
        cmake, "-S", str(project_dir), "-B", str(build_dir),
        "-G", "Ninja" if tc.get("ninja") else "Unix Makefiles",
        "-DCMAKE_C_COMPILER=" + toolchain_prefix + "gcc",
        "-DCMAKE_CXX_COMPILER=" + toolchain_prefix + "g++",
    ]

    logs = {}
    try:
        r1 = subprocess.run(cmd_configure, capture_output=True, text=True,
                            timeout=120)
        logs["configure"] = (r1.stdout or "") + (r1.stderr or "")
        if r1.returncode != 0:
            return feedback.fail("build", "compile", "CMake 配置失败",
                                 logs={"configure": logs["configure"][-2000:]})
    except subprocess.TimeoutExpired:
        return feedback.fail("build", "env", "cmake 配置超时(120s)")

    cmd_build = [cmake, "--build", str(build_dir), "--parallel"]
    try:
        r2 = subprocess.run(cmd_build, capture_output=True, text=True,
                            timeout=180)
        logs["build"] = (r2.stdout or "") + (r2.stderr or "")
    except subprocess.TimeoutExpired:
        return feedback.fail("build", "env", "编译超时(180s)", logs=logs)

    errors = _parse_build_log(logs["build"])
    if r2.returncode != 0 or errors:
        return feedback.fail("build", "compile" if errors else "link",
                             f"编译失败 {len(errors)} 个错误",
                             logs=logs, extra={"errors": errors[:20]})

    # 定位产物
    elf, hexf = None, None
    for p in build_dir.rglob("*.elf"):
        elf = str(p)
        break
    for p in build_dir.rglob("*.hex"):
        hexf = str(p)
        break
    if not elf:
        return feedback.fail("build", "link", "未找到 .elf 产物", logs=logs)

    return feedback.ok("build", f"编译成功 {elf}",
                       artifacts={"elf": elf, "hex": hexf or ""},
                       logs=logs,
                       extra={"errors": errors, "toolchain": tc.get("chip", "")})


def builder_fallback(project_dir: str | Path) -> dict:
    """备用：无 CMakeLists 时尝试 make（工程自带 Makefile）。"""
    project_dir = Path(project_dir)
    make = _load_toolchain(project_dir).get("make")
    if not make:
        return feedback.fail("build", "env",
                             "无 CMakeLists 且无 make，请检查工程结构")
    try:
        r = subprocess.run([make], cwd=str(project_dir), capture_output=True,
                           text=True, timeout=120)
        logs = {"build": (r.stdout or "") + (r.stderr or "")}
        errors = _parse_build_log(logs["build"])
        if r.returncode != 0:
            return feedback.fail("build", "compile" if errors else "link",
                                 f"make 失败 {len(errors)} 错误",
                                 logs=logs, extra={"errors": errors[:20]})
        elf = next((str(p) for p in project_dir.rglob("*.elf")), None)
        return feedback.ok("build", "make 编译成功",
                           artifacts={"elf": elf or ""}, logs=logs)
    except subprocess.TimeoutExpired:
        return feedback.fail("build", "env", "make 超时(120s)")
