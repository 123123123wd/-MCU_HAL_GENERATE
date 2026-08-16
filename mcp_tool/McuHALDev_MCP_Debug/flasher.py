# -*- coding: utf-8 -*-
"""
烧录器：OpenOCD 烧录 + 复位 + 探针自动识别。

真板可用；无板时由仿真后端（renode/qemu）替换同一接口。

流程：
  ① 识别探针：stlink/jlink/daplink（尝试 common probe 配置，失败让用户确认）
  ② 生成 OpenOCD 配置（interface=<probe> + target=<chip>）
  ③ openocd -f <cfg> -c "program <elf> verify reset exit"
  ④ 解析输出 → 成功/失败 + 日志

探针识别（try_probe_scan）：逐个尝试常见 interface 配置，
  连接成功即确定为该 probe（写入 toolchain.json 缓存）。
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

import feedback

PROBE_INTERFACES = {
    "stlink": "interface/stlink.cfg",
    "jlink": "interface/jlink.cfg",
    "daplink": "interface/cmsis-dap.cfg",
}

# 常见芯片 → OpenOCD target 配置
TARGET_MAP = {
    "stm32f103": "target/stm32f1x.cfg",
    "stm32f4": "target/stm32f4x.cfg",
    "stm32f0": "target/stm32f0x.cfg",
    "stm32l0": "target/stm32l0.cfg",
    "stm32wb": "target/stm32wbx.cfg",
}


def _load_toolchain(project_dir: Path) -> dict:
    tc = project_dir / "toolchain.json"
    if tc.exists():
        return json.loads(tc.read_text(encoding="utf-8"))
    return {}


def _pick_target(chip: str) -> str:
    for k, cfg in TARGET_MAP.items():
        if k in (chip or "").lower():
            return cfg
    return "target/stm32f1x.cfg"  # 默认 F1


def try_probe_scan(project_dir: str | Path) -> dict:
    """尝试识别探针：逐个试 probe 接口，返回成功者。"""
    project_dir = Path(project_dir)
    tc = _load_toolchain(project_dir)
    openocd = tc.get("openocd")
    if not openocd:
        return {"probe": "", "error": "toolchain.json 缺 openocd"}
    chip = tc.get("chip", "")
    for probe, iface in PROBE_INTERFACES.items():
        try:
            cfg = (Path(openocd).parent.parent / "share/openocd/scripts"
                   / iface)
            cmd = [openocd, "-f", str(cfg),
                   "-f", _pick_target(chip),
                   "-c", "init; shutdown"]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            if r.returncode == 0:
                tc["probe"] = probe
                (project_dir / "toolchain.json").write_text(
                    json.dumps(tc, ensure_ascii=False, indent=2),
                    encoding="utf-8")
                return {"probe": probe, "ok": True}
        except Exception:
            continue
    return {"probe": "", "ok": False, "error": "未能自动识别探针，请确认硬件连接"}


def flash(project_dir: str | Path, elf_path: str) -> dict:
    """烧录 .elf 到目标板。"""
    project_dir = Path(project_dir)
    elf_path = Path(elf_path)
    tc = _load_toolchain(project_dir)
    openocd = tc.get("openocd")
    if not openocd:
        return feedback.fail("flash", "env", "toolchain.json 缺 openocd")

    probe = tc.get("probe")
    if not probe:
        scan = try_probe_scan(project_dir)
        probe = scan.get("probe", "")
        if not probe:
            return feedback.fail("flash", "probe",
                                 scan.get("error", "探针识别失败"))

    iface = PROBE_INTERFACES.get(probe)
    target = _pick_target(tc.get("chip", ""))
    cfg_dir = Path(openocd).parent.parent / "share/openocd/scripts"

    cmd = [
        openocd,
        "-f", str(cfg_dir / iface),
        "-f", str(cfg_dir / target),
        "-c", f"program {elf_path} verify reset exit",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        log = (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return feedback.fail("flash", "env", "烧录超时(60s)")

    if r.returncode == 0:
        return feedback.ok("flash", f"烧录成功 {elf_path.name}",
                           logs={"flash": log[-2000:]})
    return feedback.fail("flash", "flash", "烧录失败",
                         logs={"flash": log[-2000:]})


def reset(project_dir: str | Path) -> dict:
    """复位目标板（跑测试前重置状态，保证可复现）。"""
    project_dir = Path(project_dir)
    tc = _load_toolchain(project_dir)
    openocd = tc.get("openocd")
    probe = tc.get("probe")
    if not openocd or not probe:
        return feedback.fail("flash", "probe", "缺 openocd/probe")
    cfg_dir = Path(openocd).parent.parent / "share/openocd/scripts"
    cmd = [openocd, "-f", str(cfg_dir / PROBE_INTERFACES[probe]),
           "-f", str(cfg_dir / _pick_target(tc.get("chip", ""))),
           "-c", "init; reset halt; exit"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return feedback.fail("flash", "env", "复位超时(30s)")
    if r.returncode == 0:
        return feedback.ok("flash", "复位成功")
    return feedback.fail("flash", "flash", "复位失败",
                         logs={"flash": (r.stderr or "")[-1000:]})
