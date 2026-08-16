# McuHALDev_MCP_FindLib

参考手册 → 可查询知识库的 MCP 服务。把单片机参考手册(PDF)转换成 **Markdown + CSV 字典 + 本地向量库 + 依赖图谱 + 图片** 五层知识，供 skill 在"查+推理"循环中按需精确/语义检索。

> 本组件是 **McuHALDev（HAL 层自动生成器）** 套件中的 **MCP1 = 眼睛**。
> 配套：skill `hal_generator`（大脑）、MCP2 `McuHALDev_MCP_Debug`（手，调试，待开发）。

---

## 一、功能总览

```
参考手册 PDF
    │
    ▼
convert_chapter ───► Markdown（原文可溯，含表格逻辑）
    │                ├─ images/     框图/波形图 PNG（标题关联）
    │                ├─ tables.json 结构化（位段/枚举/引用）
    │                ├─ registers.csv  寄存器字典（精确查）
    │                ├─ fields.csv     位段字典（精确查）
    │                └─ vector.db      向量库（语义查）
    │
    └──► dependency_graph.json  外设→前置依赖图谱（带置信度）
```

**五层知识的分工：**

| 层 | 文件 | 用途 | 查询方式 |
|---|---|---|---|
| 原文 | `md/*.md` | 追溯出处、核对原文 | 全文 |
| 结构化 | `tables.json` | 位段/枚举/跨表引用 | JSON |
| 精确字典 | `registers.csv` / `fields.csv` | 查偏移/复位值/位段 | 精确匹配 |
| 语义字典 | `vector.db` (sqlite-vec) | "配置推挽输出"→命中位段 | 模糊检索 |
| 依赖图谱 | `dependency_graph.json` | GPIO→RCC(时钟)/EXTI/AFIO | 图查询 |

---

## 二、安装环境

### 2.1 准备 Python 3.12 + 虚拟环境

```bat
python -m venv .venv
.venv\Scripts\activate
```

### 2.2 安装依赖（国内镜像）

```bat
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> 注意：`requirements.txt` 里 torch 是 **CPU 版**（通过 PyPI 默认源安装）。本机为 Intel 核显（无独显），已验证可跑。若有 NVIDIA 显卡想加速，改装 CUDA 版：
> ```bat
> pip install torch --index-url https://download.pytorch.org/whl/cu121
> ```

### 2.3 下载本地 embedding 模型

向量化用 **BAAI/bge-small-zh-v1.5**（中文，512维，约 100MB，CPU 可跑）。已内置 ModelScope 国内源下载：

```bat
python -c "from modelscope import snapshot_download; print(snapshot_download('BAAI/bge-small-zh-v1.5', revision='master'))"
```

模型默认缓存到 `C:\Users\<用户>\.cache\modelscope\models\BAAI--bge-small-zh-v1.5\snapshots\master`，`embeddings.py` 里的 `DEFAULT_MODEL_DIR` 指向它。若路径不同，改 `embeddings.py` 顶部常量。

### 2.4 验证

```bat
# 1) 列出手册章节
python cli.py --pdf 手册.pdf --list

# 2) 转换 GPIO 章节（第8章）
python cli.py --pdf 手册.pdf --chapter 8 --out output

# 3) 语义检索
python embeddings.py --search output\vector.db "配置推挽输出"

# 4) 构建依赖图谱
python dependency.py --pdf 手册.pdf --out output
```

---

## 三、工作原理

### 3.1 转换流水线（`convert_chapter`）

1. **章节定位**：从 PDF 书签(TOC)构建章节表，过滤"伪一级标题"（如 `时钟控制寄存器(RCC_CR)`）
2. **页眉页脚清洗**：按位置(y<80 / y>页底)过滤页眉页脚噪音
3. **内容分流**：每页拆成 表格 / 图片 / 文本 三类，分别处理再按坐标合并
   - 表格用 `find_tables()` 提取，保留单元格逻辑（位图+位段描述自动合并成规范表）
   - 图片用 `get_image_info()` 定位、`get_pixmap(clip)` 裁剪成 PNG，匹配"图N xxx"标题
   - 文本用块坐标流式重排，保段落顺序；内容级去重避免表格重复渲染
4. **结构化提取**：解析三类关键表
   - 寄存器位图（31..0 + rw + 位段名）
   - 位段描述（位范围 → 位段名 → 枚举值/含义），支持表格型 + 文本型两种布局
   - 地址映像表（偏移 + 寄存器名 + 复位值），作为偏移的权威来源回填
5. **字典导出**：`registers.csv` / `fields.csv`
6. **向量化**：fields 逐行编码 → `vector.db`（sqlite-vec）
7. **依赖图谱**：扫描引用 + 动词语义 + 种子模板，带置信度

### 3.2 依赖图谱三来源

| 来源 | 置信度 | 说明 |
|---|---|---|
| 显式引用 | `auto_ref` | 扫描"第N章/寄存器名"，带上下文校验（只取"使能/复位/参考"语境） |
| 动词语义 | `heuristic` | 检测"应当首先/必须/使能"等前置依赖动词 |
| 种子模板 | `template` | 内置 STM32 外设依赖先验（GPIO→RCC/EXTI/AFIO...），新架构需重配 |

**对全新手册**：来源1自动生成基础图谱；来源2靠规则粗判；skill 端对低置信依赖走"查证"流程兜底。

### 3.3 与 skill 的协作（查+推理循环）

```
skill(我) 思考缺什么 ──► 调 MCP1 工具 ──► 拿到结构化结果 ──► 推理更新检查清单 ──► 够了吗?
        ▲                                                                      │
        └──────────────── 不够就再查（最多到 检查清单全勾）◄──────────────────┘
```

skill 查询决策模板：

| 场景 | 调哪个工具 |
|---|---|
| 写外设前"要先开什么时钟/中断？" | `query_dependency` |
| "GPIOx_CRL 偏移/复位值/位段是什么？" | `query_register` |
| "推挽复用输出怎么写？" | `semantic_search` |
| 生成完代码"寄存器/位段对不对？" | `verify_code` |

中间推理结论写入 `panorama_<外设>.md` 增量缓存，最后由 MCP1 拼《外设全景上下文》。

---

## 四、文件说明

```
McuHALDev_MCP_FindLib/
├─ server.py               MCP Server 入口（stdio），暴露6个工具
├─ cli.py                  本地命令行测试（不经过 MCP）
├─ embeddings.py           本地向量化（bge-small-zh + sqlite-vec）
├─ dependency.py           依赖图谱构建（三来源+置信度）
├─ requirements.txt        依赖清单
├─ converter/
│  ├─ pdf_converter.py     PDF→Markdown 核心（章节定位/页眉过滤/表格图片文本合并/规范表渲染）
│  └─ table_parser.py      结构化提取（位图/位段/地址映像/文本位段/CSV导出）
└─ output/                 转换产物（md/ csv/ json/ vector.db 等）
```

| 文件 | 职责 | 关键入口 |
|---|---|---|
| `server.py` | MCP 协议层，把 6 个内部函数暴露为工具 | `main()` → `anyio.run(_run_stdio)` |
| `cli.py` | 脱离 MCP 的本地调试 | `--list / --chapter / --keyword` |
| `converter/pdf_converter.py` | 章节级 PDF→Markdown+图片 | `convert_chapter()` |
| `converter/table_parser.py` | 位段/枚举/偏移/引用结构化 → JSON+CSV | `parse_chapter_tables()` |
| `embeddings.py` | 向量库构建/语义检索 | `build_vector_db()` / `semantic_search()` |
| `dependency.py` | 依赖图谱 | `build_dependency_graph()` |

---

## 五、MCP 工具接口

| 工具 | 参数 | 返回 |
|---|---|---|
| `list_chapters` | `pdf` | 章节列表（号/标题/页） |
| `convert_chapter` | `pdf, chapter_no\|keyword, out` | Markdown+CSV+向量库+依赖图谱 路径 |
| `query_register` | `out, register` | 寄存器偏移/复位值/位段 |
| `semantic_search` | `out, query, top_k` | 相关位段（含相似度） |
| `query_dependency` | `pdf, chapter_no, out` | 外设前置依赖 |
| `verify_code` | `out, code` | 代码中寄存器/位段是否与手册一致 |

---

## 六、接入 opencode / 其他工具

### 6.1 接入 opencode（全局配置）

编辑 `C:\Users\<用户>\.config\opencode\opencode.json`，加入 MCP server：

```json
{
  "mcp": {
    "McuHALDev_MCP_FindLib": {
      "type": "stdio",
      "command": "D:\\Users\\Administrator\\wxw\\mcp_dev\\mcp_tool\\.venv\\Scripts\\python.exe",
      "args": [
        "-X", "utf8",
        "D:\\Users\\Administrator\\wxw\\mcp_dev\\mcp_tool\\McuHALDev_MCP_FindLib\\server.py"
      ]
    }
  }
}
```

> 用 `.venv\Scripts\python.exe` 的绝对路径，确保用对虚拟环境。

### 6.2 接入其他 MCP 客户端（Claude / Cursor / 通用）

只要是支持 MCP stdio 传输的客户端，配置方式相同——把启动命令指向 `server.py`：

```json
{
  "mcpServers": {
    "McuHALDev_MCP_FindLib": {
      "command": "D:\\...\\mcp_tool\\.venv\\Scripts\\python.exe",
      "args": ["-X", "utf8", "D:\\...\\McuHALDev_MCP_FindLib\\server.py"]
    }
  }
}
```

### 6.3 本地自测（不接客户端）

```bat
# 模拟一次协议握手（脚本自己发 JSON-RPC）
python -X utf8 -c "import server; print('ok')"
```

或直接把 server 接入任意 MCP 调试器（如 `npx @modelcontextprotocol/inspector`）。

---

## 七、已知限制

- 位图（31..0 图形布局）以 PNG 留档，未解析成"bit27=CNF3"结构化映射（可依赖 CSV 位范围推断）
- 文本型位段枚举遇半角冒号（`0:`）可能漏提
- 种子模板仅覆盖 STM32 常见外设，新架构需自行补充 `dependency.py` 的 `SEED_TEMPLATE`
- 依赖图谱的 `heuristic` 来源可能有少量误报（skill 端按置信度查证兜底）

## 八、开发计划

- [x] PDF→Markdown（表格逻辑保留、框图裁剪）
- [x] 结构化提取（位段枚举/地址映像/引用）
- [x] CSV 字典 + 本地向量库（bge-small-zh）
- [x] 依赖图谱（三来源+置信度）
- [x] MCP Server 封装（6 工具）
- [ ] skill `hal_generator` 完整编排
- [ ] MCP2 `McuHALDev_MCP_Debug`（编译/烧录/调试）
- [ ] 经验知识库（成功/失败沉淀）
