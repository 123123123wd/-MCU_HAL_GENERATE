# -*- coding: utf-8 -*-
"""
GDB 自动化：读取 test_result 结构体 / 断点 test_probe 步过。

两种模式：
  run_gdb_read  — 跑测试到结束，GDB 批量读取 test_result（自动闭环用，快）
  debug_trace   — GDB 断点 test_probe + 条件 + 步过，逐步采集（疑难时用）

通过 OpenOCD 的 GDB server 连接（端口 3333），执行 GDB 脚本：
  target remote :3333
  load
  monitor reset halt
  break test_probe        （trace 模式：condition case_id==N）
  continue / step
  print test_result        （读结构体字段）
  x/4wx &test_result       （按地址读原始内存，更稳）

输出：test_result 解析 + 寄存器快照 + 各用例 diff_bits。
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

import feedback

GDB_PORT = 3333


def _load_toolchain(project_dir: Path) -> dict:
    import json
    tc = project_dir / "toolchain.json"
    if tc.exists():
        return json.loads(tc.read_text(encoding="utf-8"))
    return {}


def _gdb_cmd(gdb_path: str, elf: str, script: str, timeout: int = 120) -> str:
    """执行一段 GDB 脚本，返回原始输出。"""
    with tempfile.NamedTemporaryFile("w", suffix=".gdb", delete=False,
                                     encoding="utf-8") as f:
        f.write(script)
        script_path = f.name
    try:
        r = subprocess.run([gdb_path, "-batch", "-x", script_path, elf],
                           capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "") + (r.stderr or "")
    finally:
        Path(script_path).unlink(missing_ok=True)


def _parse_test_result(gdb_out: str) -> dict:
    """从 GDB 输出解析 test_result 结构体。"""
    result = {"case_id": None, "status": None, "reg_addr": None,
              "expect": None, "actual": None}
    # 形如 $1 = {case_id = 1, status = 90 'Z', reg_addr = ..., ...}
    m = re.search(r"case_id\s*=\s*(\d+)", gdb_out)
    if m:
        result["case_id"] = int(m.group(1))
    for key in ("status", "reg_addr", "expect", "actual"):
        m = re.search(rf"{key}\s*=\s*([0-9x]+)", gdb_out)
        if m:
            val = m.group(1)
            result[key] = int(val, 16) if val.lower().startswith("0x") \
                else int(val)
    return result


def run_gdb_read(project_dir: str | Path, elf: str,
                 symbols: dict | None = None) -> dict:
    """跑程序并读 test_result。symbols 可指定附加要读的寄存器/变量地址。"""
    project_dir = Path(project_dir)
    tc = _load_toolchain(project_dir)
    gdb = str(Path(tc["gcc"]).parent / "arm-none-eabi-gdb")
    if not Path(gdb).exists():
        gdb = "arm-none-eabi-gdb"  # 依赖 PATH

    script = f"""
target remote :{GDB_PORT}
load
monitor reset halt
continue
set $tr = &test_result
print *$tr
"""
    out = _gdb_cmd(gdb, elf, script)
    parsed = _parse_test_result(out)
    if parsed["status"] is None:
        return feedback.fail("run", "run",
                             "未读到 test_result（测试可能未跑完或符号缺失）",
                             logs={"gdb": out[-1500:]})
    label = feedback.status_label(parsed["status"])
    if label == "FAIL" and parsed["expect"] is not None \
            and parsed["actual"] is not None:
        parsed["diff_bits"] = feedback.diff_bits(parsed["expect"],
                                                 parsed["actual"])
    return feedback.ok(
        "run", f"test_result status={label} case={parsed['case_id']}",
        test=parsed,
        registers={},
        logs={"gdb": out[-2000:]},
    )


def debug_trace(project_dir: str | Path, elf: str, case_id: int) -> dict:
    """断点 test_probe + 条件，步过指定用例，采集寄存器。"""
    project_dir = Path(project_dir)
    tc = _load_toolchain(project_dir)
    gdb = str(Path(tc["gcc"]).parent / "arm-none-eabi-gdb")
    script = f"""
target remote :{GDB_PORT}
load
monitor reset halt
break test_probe if case_id == {case_id}
continue
print test_result.case_id
print test_result.actual
print test_result.expect
print test_result.status
step
print *(&test_result)
"""
    out = _gdb_cmd(gdb, elf, script)
    parsed = _parse_test_result(out)
    if parsed["status"] is None:
        return feedback.fail("trace", "run",
                             "断点未命中或符号缺失", logs={"gdb": out[-1500:]})
    return feedback.ok("trace", f"case {case_id} 步过完成", test=parsed,
                       registers={}, logs={"gdb": out[-2000:]})


def read_registers(project_dir: str | Path, elf: str,
                   addrs: list) -> dict:
    """批量读指定地址的寄存器快照（如 RCC->APB2ENR）。"""
    project_dir = Path(project_dir)
    tc = _load_toolchain(project_dir)
    gdb = str(Path(tc["gcc"]).parent / "arm-none-eabi-gdb")
    lines = [f"target remote :{GDB_PORT}", "monitor reset halt"]
    for i, a in enumerate(addrs):
        lines.append(f"x/wx {a}")
    lines.append("quit")
    out = _gdb_cmd(gdb, elf, "\n".join(lines), timeout=60)
    regs = {}
    # 解析 "0x40021018 <address>:  0x0000003d" 形式
    for m in re.finditer(r"(0x[0-9a-f]+).*?:\s*(0x[0-9a-f]+)", out,
                         re.I):
        regs[m.group(1)] = m.group(2)
    return feedback.ok("run", f"读取 {len(regs)} 个寄存器",
                       registers=regs, logs={"gdb": out[-1500:]})
