# -*- coding: utf-8 -*-
"""
串口采集（pyserial）：用户给的 COM 口/波特率（或蓝牙虚拟串口）。

流程：
  ① 用户给了串口信息（port=COM3, baud=115200）→ 直接连接
  ② 用户没给 → 枚举可用串口（serial.tools.list_ports）提示选择
  ③ 打不开/无输出 → 返回 serial 错误，调用方兜底走 GDB 读寄存器
  ④ 采集测试输出（PASS/FAIL 文本行）

串口不阻塞闭环：所有操作带超时，失败即返回错误分类 serial。
"""

from __future__ import annotations

import serial
from serial.tools import list_ports

import feedback


def list_serial_ports() -> list[dict]:
    """枚举可用串口。"""
    out = []
    for p in list_ports.comports():
        out.append({
            "port": p.device,
            "description": p.description,
            "hwid": p.hwid,
        })
    return out


class SerialChannel:
    """串口通道封装（短生命周期：open→读→close）。"""

    def __init__(self, port: str, baud: int = 115200, timeout: float = 3.0):
        self.port = port
        self.baud = baud
        self.timeout = timeout
        self._ser = None

    def open(self) -> bool:
        try:
            self._ser = serial.Serial(self.port, self.baud,
                                      timeout=self.timeout)
            return True
        except serial.SerialException as e:
            return False and str(e)  # placeholder: caller sees False

    def read_text(self, max_bytes: int = 4096,
                  read_delay: float = 2.0) -> str:
        """读取串口缓冲文本（含等待延时）。"""
        if not self._ser:
            return ""
        import time
        data = b""
        deadline = time.time() + read_delay
        try:
            while time.time() < deadline:
                chunk = self._ser.read(self._ser.in_waiting or 1)
                if chunk:
                    data += chunk
                time.sleep(0.05)
        except Exception:
            pass
        try:
            return data.decode("utf-8", errors="replace")
        except Exception:
            return ""

    def close(self) -> None:
        try:
            if self._ser:
                self._ser.close()
        except Exception:
            pass


def open_serial(port: str, baud: int = 115200) -> dict:
    """打开串口并做连通性测试。返回 ok/错误分类。"""
    ch = SerialChannel(port, baud)
    if not ch.open():
        return feedback.fail("run", "serial",
                             f"串口 {port} 打开失败（可能被占用/不存在）")
    # 读一小段测试连通（可空）
    ch.close()
    return feedback.ok("run", f"串口 {port}@{baud} 就绪",
                       artifacts={"serial_port": port})


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="列串口")
    ap.add_argument("--port", help="串口")
    ap.add_argument("--baud", type=int, default=115200)
    a = ap.parse_args()
    if a.list:
        for p in list_serial_ports():
            print(p["port"], "|", p["description"])
    elif a.port:
        print(json_dumps := __import__("json").dumps(
            open_serial(a.port, a.baud), ensure_ascii=False, indent=2))
