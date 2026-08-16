# -*- coding: utf-8 -*-
"""
统一反馈 JSON 协议 —— MCP2 所有工具返回的统一结构。

skill 依据 error_class / diff_bits 分流：
  编译错 → 改代码；断言错 → 查手册定位差异位；环境错 → 挂起等用户。

返回结构：
{
  "ok": bool,
  "stage": "discover|build|flash|run|trace",     # 执行到哪一步
  "error_class": "",          # none/compile/link/flash/run/serial/probe/env
  "message": "",              # 人类可读摘要
  "logs": {},                 # {build/flash/serial: "..."} 分级日志
  "test": {                   # run 阶段的断言结果
      "case_id": 0,
      "status": "PASS|FAIL",  # 0x5A/0xEE 映射
      "reg_addr": "0x40010800",
      "expect": "0x44444444",
      "actual": "0x44004444",
      "diff_bits": ["bit13", "bit12"],   # skill 据此定位差异位
  },
  "registers": { },           # GDB 回读的寄存器快照 {名:值}
  "artifacts": { "elf": "...", "hex": "...", "serial_port": "COM3" }
}

错误分类语义：
  compile  — 编译/语法错误（返回错误行）
  link     — 链接错误（符号/内存溢出）
  flash    — 烧录失败（连接/校验）
  run      — 运行期断言失败（test 字段带 diff_bits）
  serial   — 串口打不开/无输出
  probe    — 探针识别失败（stlink/jlink 未知）
  env      — 工具链/环境缺项（提示用户给目录）
"""

from __future__ import annotations


def ok(stage: str, message: str = "", **kw) -> dict:
    r = {"ok": True, "stage": stage, "error_class": "", "message": message,
         "logs": {}, "test": None, "registers": {}, "artifacts": {}}
    r.update(kw)
    return r


def fail(stage: str, error_class: str, message: str, **kw) -> dict:
    r = {"ok": False, "stage": stage, "error_class": error_class,
         "message": message, "logs": {}, "test": None,
         "registers": {}, "artifacts": {}}
    r.update(kw)
    return r


def diff_bits(expect: int, actual: int, width: int = 32) -> list:
    """计算 expect 与 actual 的差异位编号列表（skill 定位用）。"""
    diff = expect ^ actual
    return [f"bit{i}" for i in range(width) if (diff >> i) & 1]


def status_label(v: int) -> str:
    """0x5A → PASS, 0xEE → FAIL, 其他 → UNKNOWN。"""
    return {0x5A: "PASS", 0xEE: "FAIL"}.get(v & 0xFF, "UNKNOWN")
