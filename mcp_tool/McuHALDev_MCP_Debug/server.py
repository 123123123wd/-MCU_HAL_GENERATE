# -*- coding: utf-8 -*-
"""
McuHALDev_MCP_Debug —— MCP Server 入口（编译/烧录/调试）。

暴露工具（skill 通过标准 MCP 协议调用）：
  discover_toolchain(project_dir, user_dirs)  扫描工具链，返回缺失清单
  build(project_dir)                          编译，返回 elf/hex + 编译日志
  flash(project_dir, elf)                     烧录 + 复位
  run_test(project_dir, elf, port, baud)      跑测试，GDB 读 test_result + 串口
  debug_trace(project_dir, elf, case_id)      GDB 断点 test_probe 步过
  list_serial_ports()                         枚举串口

传输：stdio。与 MCP1 共用 mcp_tool\.venv。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mcp.server.lowlevel import Server
from mcp.server.lowlevel.server import NotificationOptions
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server
import mcp.types as types
import anyio

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import feedback  # noqa: E402
from toolchain import discover, validate_user_dir, resolve_cmake_info  # noqa: E402
from builder import build, builder_fallback  # noqa: E402
from flasher import flash, reset, try_probe_scan  # noqa: E402
from debugger import run_gdb_read, debug_trace, read_registers  # noqa: E402
from serial_io import list_serial_ports, open_serial, SerialChannel  # noqa: E402


# ---------------------------------------------------------------------------
# 工具实现（同步）
# ---------------------------------------------------------------------------

def _tool_discover(project_dir: str, user_dirs: list | None = None) -> dict:
    r = discover(project_dir, user_dirs)
    return r


def _tool_build(project_dir: str, fallback: bool = False) -> dict:
    if fallback:
        return builder_fallback(project_dir)
    return build(project_dir)


def _tool_flash(project_dir: str, elf: str, do_reset: bool = True) -> dict:
    result = flash(project_dir, elf)
    if result.get("ok") and do_reset:
        reset(project_dir)
    return result


def _tool_run_test(project_dir: str, elf: str, port: str = "",
                   baud: int = 115200) -> dict:
    """跑测试：先复位，再 GDB 读 test_result，串口采集作辅助。"""
    r = reset(project_dir)
    if not r.get("ok"):
        return r
    gdb = run_gdb_read(project_dir, elf)
    # 串口采集（可选，不影响 GDB 主结果）
    serial_out = ""
    if port:
        ch = SerialChannel(port, baud)
        if ch.open():
            serial_out = ch.read_text()
            ch.close()
    if not gdb.get("ok"):
        return gdb
    gdb["serial_out"] = serial_out
    return gdb


def _tool_debug_trace(project_dir: str, elf: str, case_id: int) -> dict:
    return debug_trace(project_dir, elf, case_id)


def _tool_list_serial() -> dict:
    return {"ports": list_serial_ports()}


def _tool_cmake_info(project_dir: str) -> dict:
    return resolve_cmake_info(project_dir)


# ---------------------------------------------------------------------------
# MCP Server 装配
# ---------------------------------------------------------------------------

def _make_server() -> Server:
    TOOLS = {
        "discover_toolchain": {
            "fn": _tool_discover,
            "schema": {
                "project_dir": {"type": "string", "description": "工程目录"},
                "user_dirs": {"type": "array", "items": {"type": "string"},
                              "description": "用户补充的工具目录（可选）"},
            },
            "desc": "扫描工具链(gcc/cmake/ninja/make/openocd)，缺失则提示补目录",
        },
        "build": {
            "fn": _tool_build,
            "schema": {
                "project_dir": {"type": "string"},
                "fallback": {"type": "boolean",
                             "description": "无 CMakeLists 时尝试 make"},
            },
            "desc": "编译工程，返回 elf/hex + 结构化编译错误",
        },
        "flash": {
            "fn": _tool_flash,
            "schema": {
                "project_dir": {"type": "string"},
                "elf": {"type": "string", "description": ".elf 路径"},
                "do_reset": {"type": "boolean", "description": "烧后复位"},
            },
            "desc": "OpenOCD 烧录+复位，自动识别探针",
        },
        "run_test": {
            "fn": _tool_run_test,
            "schema": {
                "project_dir": {"type": "string"},
                "elf": {"type": "string"},
                "port": {"type": "string", "description": "串口 COM 口(可选)"},
                "baud": {"type": "integer", "description": "波特率"},
            },
            "desc": "跑测试：GDB 读 test_result + 串口采集",
        },
        "debug_trace": {
            "fn": _tool_debug_trace,
            "schema": {
                "project_dir": {"type": "string"},
                "elf": {"type": "string"},
                "case_id": {"type": "integer", "description": "目标用例号"},
            },
            "desc": "GDB 断点 test_probe 条件步过（疑难定位）",
        },
        "list_serial_ports": {
            "fn": _tool_list_serial,
            "schema": {},
            "desc": "枚举可用串口",
        },
        "cmake_info": {
            "fn": _tool_cmake_info,
            "schema": {"project_dir": {"type": "string"}},
            "desc": "解析 CMakeLists.txt（芯片/工程名/源文件）",
        },
    }

    async def list_tools(ctx, params=None):
        return types.ListToolsResult(
            tools=[
                types.Tool(name=name, description=meta["desc"],
                           inputSchema={"type": "object",
                                       "properties": meta["schema"]})
                for name, meta in TOOLS.items()
            ]
        )

    async def call_tool(ctx, params):
        meta = TOOLS.get(params.name)
        if meta is None:
            raise ValueError(f"未知工具: {params.name}")
        args = params.arguments or {}
        try:
            result = meta["fn"](**args)
        except Exception as e:
            result = feedback.fail(params.name, "env", f"工具异常: {e}")
        return types.CallToolResult(
            content=[types.TextContent(
                type="text",
                text=json.dumps(result, ensure_ascii=False, indent=2))])

    return Server("McuHALDev_MCP_Debug",
                  on_list_tools=list_tools,
                  on_call_tool=call_tool)


async def _run_stdio() -> None:
    server = _make_server()
    init_opts = InitializationOptions(
        server_name="McuHALDev_MCP_Debug",
        server_version="0.1.0",
        capabilities=server.get_capabilities(
            notification_options=NotificationOptions(),
            experimental_capabilities={}),
    )
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, init_opts,
                         raise_exceptions=True)


def main() -> None:
    anyio.run(_run_stdio)


if __name__ == "__main__":
    main()
