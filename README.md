# McuHALDev —— 单片机 HAL 层自动生成工具链

一套"参考手册 → 自动生成外设 HAL 层 → 编译烧录调试 → 经验沉淀"的闭环 AI 工具。
由 **1 个 skill + 2 个 MCP 服务** 组成，全部本地运行、离线可用。

```
┌────────────────────────────────────────────────────────────────────┐
│                    skill  hal_generator（大脑）                     │
│        任务解析 · 交替推理 · 代码生成 · 失败分析 · 经验沉淀          │
└──────────┬───────────────────────────┬─────────────────────────────┘
           │ 查+推理                    │ 编译/烧录/调试
           ▼                            ▼
┌─────────────────────┐       ┌──────────────────────────┐
│ MCP1 FindLib（眼睛） │       │ MCP2 Debug（手）          │
│ 手册→Markdown/CSV/  │       │ 工具链发现·编译·OpenOCD   │
│ 向量库/依赖图谱      │       │ 烧录·GDB调试·串口采集     │
└─────────┬───────────┘       └────────────┬─────────────┘
          ▼                                ▼
     五层知识库                       编译产物+反馈JSON
   (md/csv/vector/graph/img)        (elf/hex/test_result)
```

---

## 一、目录结构

```
mcp_dev/
├─ mcp_tool/
│  ├─ .venv/                      共用虚拟环境（两个 MCP 共用，不臃肿）
│  ├─ McuHALDev_MCP_FindLib/      MCP1：参考手册→知识库
│  │  ├─ server.py                MCP Server（6工具）
│  │  ├─ converter/               PDF→Markdown + 结构化提取
│  │  ├─ embeddings.py            本地向量化（bge-small-zh + sqlite-vec）
│  │  ├─ dependency.py            依赖图谱（三来源+置信度）
│  │  ├─ cli.py                   本地命令行调试
│  │  ├─ requirements.txt
│  │  └─ README.md                详细文档
│  ├─ McuHALDev_MCP_Debug/        MCP2：编译/烧录/调试
│  │  ├─ server.py                MCP Server（7工具）
│  │  ├─ toolchain.py             工具链发现（PATH/用户目录/CubeCLT）
│  │  ├─ builder.py               编译（cmake+ninja，错误行提取）
│  │  ├─ flasher.py               OpenOCD 烧录+复位+探针识别
│  │  ├─ debugger.py              GDB 自动化（读test_result/断点）
│  │  ├─ serial_io.py             pyserial 串口采集
│  │  ├─ feedback.py              统一反馈JSON协议
│  │  ├─ requirements.txt
│  │  └─ (README.md)
│  └─ README.md                   本文档
├─ skill_tool/
│  ├─ SKILL.md                    hal_generator skill 源文件
│  ├─ gpio_hal.h                  模板参考（抽象接口风格）
│  └─ gpio_hal_stm32.c            模板参考（标准库实现风格）
└─ sucai_pdf/                     参考手册 PDF 素材（如 PMC1111.pdf）
```

---

## 二、安装环境（一次装好，两个 MCP 共用）

### 2.1 前置条件
- Windows + Python 3.12 或 3.14（已验证）
- 参考手册 PDF（如 STM32F10xxx 中文 RM0008）
- 可选的 STM32CubeCLT（工具链）与开发板

### 2.2 创建虚拟环境

```bat
cd mcp_dev\mcp_tool
python -m venv .venv
.venv\Scripts\activate
```

### 2.3 安装依赖（全部走清华镜像，注意版本）

```bat
pip install -r McuHALDev_MCP_FindLib\requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install -r McuHALDev_MCP_Debug\requirements.txt  -i https://pypi.tuna.tsinghua.edu.cn/simple
```

**各库清单与版本（已验证可用的版本号）：**

| 库 | 版本 | 用途 | 归属 |
|---|---|---|---|
| `mcp` | 2.0.0 | MCP 协议 SDK | 两个 MCP |
| `PyMuPDF` | 1.28.2 | PDF 解析/表格/图片 | MCP1 |
| `pdfplumber` | 0.11.10 | 复杂表格兜底 | MCP1 |
| `sentence-transformers` | 5.7.0 | 本地向量化 | MCP1 |
| `torch` | 2.13.0+cpu | embedding 推理（CPU版） | MCP1 |
| `sqlite-vec` | 0.1.9 | 向量存储 | MCP1 |
| `modelscope` | 1.39.1 | 国内模型下载 | MCP1 |
| `transformers` | 5.15.0 | 模型加载依赖 | MCP1 |
| `pyserial` | 3.5 | 串口采集 | MCP2 |

> 版本要求：`mcp>=2.0.0`（1.x 的 lowlevel API 不同）、`pyserial>=3.5`。
> **务必用 `requirements.txt` 固定版本**，避免升级引入不兼容。

### 2.4 下载 embedding 模型（ModelScope 国内源，离线可用）

```bat
python -c "from modelscope import snapshot_download; print(snapshot_download('BAAI/bge-small-zh-v1.5', revision='master'))"
```

模型约 100MB，缓存到 `C:\Users\<用户>\.cache\modelscope\models\BAAI--bge-small-zh-v1.5\snapshots\master`。
`embeddings.py` 会自动探测用户目录，也可用环境变量 `MCU_EMBED_MODEL_DIR` 覆盖。

### 2.5 配置工具链（STM32CubeCLT）

将 CubeCLT 各 bin 加入用户 PATH（或用 MCP2 的 `discover_toolchain` 自动发现）：
```bat
C:\ST\STM32CubeCLT_1.21.0\GNU-tools-for-STM32\bin     (arm-none-eabi-gcc)
C:\ST\STM32CubeCLT_1.21.0\CMake\bin                   (cmake)
C:\ST\STM32CubeCLT_1.21.0\Ninja\bin                   (ninja)
C:\ST\STM32CubeCLT_1.21.0\OpenOCD-*\bin               (openocd)
```

---

## 三、接入 opencode

### 3.1 配置 MCP 服务

编辑 `C:\Users\<用户>\.config\opencode\opencode.jsonc`：

```jsonc
{
  "mcp": {
    "McuHALDev_MCP_FindLib": {
      "type": "stdio",
      "command": "I:\\mcp_dev\\mcp_tool\\.venv\\Scripts\\python.exe",
      "args": ["-X", "utf8", "I:\\mcp_dev\\mcp_tool\\McuHALDev_MCP_FindLib\\server.py"],
      "enabled": true
    },
    "McuHALDev_MCP_Debug": {
      "type": "stdio",
      "command": "I:\\mcp_dev\\mcp_tool\\.venv\\Scripts\\python.exe",
      "args": ["-X", "utf8", "I:\\mcp_dev\\mcp_tool\\McuHALDev_MCP_Debug\\server.py"],
      "enabled": true
    }
  }
}
```

> 两个 MCP 用**同一个** `.venv` 的 python.exe，这是特意为之（依赖无冲突、省磁盘）。

### 3.2 部署 skill

把 `skill_tool\SKILL.md` 复制到 opencode 的 skill 目录：

```bat
xcopy /E /I /Y I:\mcp_dev\skill_tool\SKILL.md C:\Users\21981\.config\opencode\skill\hal_generator\
```

（如已有 hal_generator 目录，覆盖 SKILL.md 即可）

### 3.3 验证

```
opencode 内输入：
  > /mcp                        # 查看 MCP 连接状态
  > 列出手册章节               # 触发 list_chapters
```

或本地直测 MCP server：
```bat
cd McuHALDev_MCP_FindLib
python cli.py --pdf ..\..\sucai_pdf\PMC1111.pdf --chapter 8 --out output
```

---

## 四、使用教程

### 场景：生成 GPIO HAL 层

**用户输入**（触发 skill）：
```
> 参考手册在 sucai_pdf\PMC1111.pdf，帮我生成 GPIO 外设的 HAL 层。
> 参照 reference 模板风格（gpio_hal.h/.c），工程目录 D:\STM32LEARN\xxx。
```

**skill 自动执行流程：**
```
① 解析任务 → 手册路径/外设GPIO/工程目录/模板
② MCP1 转换手册第8章 → Markdown + CSV + 向量库 + 依赖图谱
③ 依赖图谱 → 得知 GPIO 依赖 RCC(时钟)/EXTI/AFIO
④ 交替推理：MCP1查 → skill思考 → 检查清单(时钟✓配置✓...) 全勾
⑤ 定位工程标准库 STM32F10x_StdPeriph_Driver
⑥ 生成 hal_gpio.c/.h 到 <工程>/MCU_PERIPH_OPS/
⑦ MCP1 回查校验（寄存器/位段/复位值）
⑧ 生成测试代码（test_probe + test_result）
⑨ MCP2 编译 → 烧录 → 跑测试 → GDB 读 test_result
⑩ 失败则分析差异位→改代码→重跑；通过→沉淀经验
```

### 手动调用 MCP 工具（调试用）

```
# 看手册章节
McuHALDev_MCP_FindLib.list_chapters(pdf="...PMC1111.pdf")

# 转换章节
McuHALDev_MCP_FindLib.convert_chapter(pdf="...", chapter_no="8", out="output")

# 查寄存器
McuHALDev_MCP_FindLib.query_register(out="output", register="GPIOx_CRL")

# 语义查位段
McuHALDev_MCP_FindLib.semantic_search(out="output", query="配置推挽输出")

# 扫描工具链
McuHALDev_MCP_Debug.discover_toolchain(project_dir="D:\\STM32LEARN\\xxx")

# 编译
McuHALDev_MCP_Debug.build(project_dir="D:\\STM32LEARN\\xxx")

# 跑测试
McuHALDev_MCP_Debug.run_test(project_dir="...", elf="...build\\app.elf",
                             port="COM3", baud=115200)
```

---

## 五、实例参考

### 实例1：GPIO 寄存器查询

```
问：GPIOx_CRL 的偏移和复位值？
答：MCP1 query_register(GPIOx_CRL)
    → offset=0x000, reset=0x44444444
    → CNFy[1:0]: bits 31:30 27:26... 00=模拟输入 01=浮空 ...
    → MODEy[1:0]: bits 29:28 25:24... 00=输入 01=输出10MHz ...
```

### 实例2：语义检索

```
问：配置推挽复用输出怎么写？
答：MCP1 semantic_search("配置推挽复用输出")
    → GPIOx_CRL CNFy[1:0] enum: 10=复用功能推挽输出模式
    → GPIOx_CRL MODEy[1:0] enum: 10=输出50MHz
```

### 实例3：依赖查询

```
问：写 GPIO 需要先配什么？
答：MCP1 query_dependency(chapter_no="8")
    → ch8→RCC (clock_enable, 证据:"应当首先打开AFIO的时钟")
    → ch8→EXTI (interrupt, template)
    → ch8→AFIO (remap, template)
```

### 实例4：依赖图谱输出示例（dependency_graph.json）

```json
{
  "source": "ch8",
  "target": "7 互联型产品的复位和时钟控制(RCC)",
  "type": "clock_enable",
  "confidence": "auto_ref",
  "evidence": "应当首先打开AFIO的时钟。参考第6.3.7节APB2外设时钟使能"
}
```

---

## 六、工具包使用原理

### 6.1 五层知识库（MCP1 产出）

| 层 | 文件 | 用途 | 查询方式 |
|---|---|---|---|
| 原文 | `md/*.md` | 追溯出处/核对原文 | 全文 |
| 结构化 | `tables.json` | 位段/枚举/跨表引用 | JSON |
| 精确字典 | `registers.csv`/`fields.csv` | 查偏移/复位值/位段（含 role: config/flag/data） | 精确匹配 |
| 语义字典 | `vector.db` | "配置推挽输出"→命中位段 | 模糊检索 |
| 依赖图谱 | `dependency_graph.json` | GPIO→RCC/EXTI/AFIO 前置依赖 | 图查询 |

### 6.2 查+推理闭环（skill ↔ MCP1）

```
skill 思考缺什么 → 调 MCP1 工具 → 拿到结构化结果 → 更新检查清单 → 够了吗?
     ▲                                                          │
     └──────────── 不够就再查（直到 时钟✓复位✓配置✓中断✓DMA✓ 全勾）──┘
```

### 6.3 编译调试闭环（skill ↔ MCP2）

```
MCP2 编译 → 烧录 → 跑测试 → GDB 读 test_result（含 diff_bits）
   ↓ 失败
skill 分析 diff_bits（如 bit13:12=MODE 配错）→ 查手册 → 改代码 → 重跑
   ↓ 通过
沉淀经验到知识库，下次复用
```

### 6.4 测试代码协议（探针 + 结果寄存器）

```c
typedef struct { uint32_t case_id, status, reg_addr, expect, actual; } test_result_t;
// test_probe(case_id, reg_addr, expect)：断点锚点 + 现场读寄存器 + 断言
// status: 0x5A=PASS 0xEE=FAIL，MCP2 用 GDB 批量读取
// 按 role 写测试：config 位回读比对；flag 位先轮询等待再断言；data 位注意读DR清标志
```

### 6.5 三层依赖来源（自动生成）

| 来源 | 置信度 | 说明 |
|---|---|---|
| 显式引用 | auto_ref | 扫描"第N章/寄存器名"+上下文校验 |
| 动词语义 | heuristic | 检测"应当首先/必须/使能" |
| 种子模板 | template | 内置 STM32 外设依赖先验 |

---

## 七、常见问题

**Q1：两个 MCP 为什么共用 venv？**
A：MCP2 只需 mcp+pyserial，与 MCP1 无依赖冲突；独立 venv 会重复安装 torch(122MB)+模型，浪费磁盘。

**Q2：没有开发板能用吗？**
A：能。编译验证+skill 全流程无板可跑；调试环节可用 Renode/QEMU 仿真代替，真板只改 toolchain.json 的 probe。

**Q3：向量化需要联网吗？**
A：仅首次下载模型（ModelScope 国内源）需要，之后全离线 CPU 推理。

**Q4：新品牌参考手册能自动生成依赖图谱吗？**
A：显式引用层自动生成；种子模板需按新架构补充（dependency.py 的 SEED_TEMPLATE）；低置信依赖由 skill 查证兜底。
