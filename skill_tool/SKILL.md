---
name: hal_generator
description: |
  硬件抽象层（HAL层）自动生成器。用户提供单片机参考手册 PDF 和参考代码风格目录后，
  自动完成"手册转换 → 交替推理 → HAL 代码生成 → 回查校验 → 编译烧录调试 → 经验沉淀"全流程。
  每个寄存器读/写操作都能在参考手册中找到出处，生成的接口与 reference 文件夹风格一致。
triggers:
  - pattern: "(生成|编写|写|实现|开发).*(HAL|hal层|外设驱动|驱动层|gpio|GPIO|USART|UART|TIM|ADC|DMA|SPI|I2C|CAN|PWM)"
    type: regex
  - pattern: "(参考手册|手册|datasheet).*(hal|外设|驱动|寄存器)"
    type: regex
  - pattern: ".*(参考手册).*(生成|写|开发).*"
    type: regex
steps:
  # ============================================================
  # S0 任务解析
  # ============================================================
  - tool: parse_request
    params:
      request: "{{ user_request }}"
    output: task
    description: "解析出：手册PDF路径、外设名(GPIO/USART等)、reference风格目录(含模板)、工程目录project_dir、目标系列"

  # ============================================================
  # S1 手册就绪检查（查知识库）
  # ============================================================
  - tool: check_manual_cache
    params:
      manual_path: "{{ task.manual_path }}"
      peripheral: "{{ task.peripheral }}"
    output: manual_status
    description: "检查①手册是否已转换 ②是否命中同手册+同外设成功经验，命中则跳过S2-S4直接复用全景"

  - if: manual_status.converted == false
    then:
      # ============================================================
      # S2 手册转换（MCP1 McuHALDev_MCP_FindLib）
      # ============================================================
      - tool: McuHALDev_MCP_FindLib_convert
        params:
          manual_path: "{{ task.manual_path }}"
        output: manual_md
        description: "PDF→Markdown，保留寄存器表格逻辑；构建依赖图谱(交叉引用+种子模板)，产出 手册md/ + 依赖图谱.json"

  # ============================================================
  # S3 经验检索（知识库）
  # ============================================================
  - tool: search_experience
    params:
      peripheral: "{{ task.peripheral }}"
      series: "{{ task.series }}"
    output: experiences
    description: "检索 experiences/successful 与 experiences/failures，载入相似外设的成功套路与踩坑教训"

  # ============================================================
  # S4 交替推理循环（skill ↔ MCP1）★核心★
  # ============================================================
  - tool: iterative_reasoning
    params:
      task: "{{ task }}"
      manual_md: "{{ manual_md }}"
      experiences: "{{ experiences }}"
    output: panorama_draft
    description: |
      循环执行：MCP1按需查询章节 → skill思考 → 更新初始化检查清单 → 仍缺则继续查询。
      检查清单（全勾才退出循环）：
        - [ ] 时钟链（RCC使能该外设时钟）
        - [ ] 复位（如需要外设复位释放）
        - [ ] 配置链（外设核心寄存器配置）
        - [ ] 中断链（如需要：EXTI/NVIC）
        - [ ] DMA链（如需要：请求映射）
      中间结论增量写入 workdir/panorama_<外设>.md 临时缓存

  # ============================================================
  # S5 全景拼装（MCP1）
  # ============================================================
  - tool: McuHALDev_MCP_FindLib_assemble
    params:
      draft: "{{ panorama_draft }}"
      peripheral: "{{ task.peripheral }}"
    output: panorama
    description: "基于临时缓存+查询片段，拼装《外设全景上下文.md》"

  # ============================================================
  # S5.5 定位工程标准库 + HAL层目录（skill 文件搜索）
  # ============================================================
  - tool: file_search
    params:
      pattern: "**/STM32F10x_StdPeriph_Driver/**"
      root: "{{ task.project_dir }}"
    output: stdlib_dir
    description: |
      在工程目录搜索 "STM32F10x_StdPeriph_Driver" 定位标准库。
      找到后读取其 Inc/ 下的关键头文件，提取可用 API：
        - stm32f10x_gpio.h   GPIO_Init/GPIO_SetBits/GPIO_ResetBits/GPIO_ReadInputDataBit...
        - stm32f10x_rcc.h    RCC_APB2PeriphClockCmd...
        - stm32f10x.h        寄存器/外设类型定义
      若未找到 → 标记 stdlib_available=false，后续实现层退回裸寄存器（依赖 CSV 字典）。

  # ============================================================
  # S5.6 定位/创建 HAL层产物目录 MCU_PERIPH_OPS
  # ============================================================
  - tool: ensure_dir
    params:
      root: "{{ task.project_dir }}"
      dirname: "MCU_PERIPH_OPS"
    output: hal_output_dir
    description: |
      在工程中寻找 HAL 层文件夹（如 Drivers/HAL、Hardware、HAL_Driver 等）：
        - 找到 → 在其下定位或新建 "MCU_PERIPH_OPS" 子目录
        - 未找到 → 直接在工程根目录新建 "MCU_PERIPH_OPS"
      所有生成的 hal_<外设>.c/.h 均存放于此目录。

  # ============================================================
  # S6 生成HAL（skill 推理）
  # ============================================================
  - tool: code_generate
    params:
      panorama: "{{ panorama }}"
      reference_dir: "{{ task.reference_dir }}"
      stdlib_dir: "{{ stdlib_dir }}"
      hal_output_dir: "{{ hal_output_dir }}"
      peripheral: "{{ task.peripheral }}"
    output: hal_code
    description: |
      分层策略：
      - .h 接口层：从手册全景理解外设能力，生成抽象接口（枚举+函数指针操作表）
      - .c 实现层：若 stdlib_available=true，参照工程标准库 API 实现；
                    若 false，按 CSV 字典裸寄存器实现
      参照 reference 风格生成 hal_<外设>.c/.h，要求：
      1. 每个寄存器读/写操作必须带手册出处注释（章节/表号）
      2. 提供对外接口（初始化/配置/读写）
      3. Doxygen 注释 + 防重包含宏
      4. 生成的文件写入 {{ hal_output_dir }}（即工程 HAL 层下的 MCU_PERIPH_OPS/）
    on_failure: goto S7

  # ============================================================
  # S7 回查校验（MCP1）
  # ============================================================
  - tool: McuHALDev_MCP_FindLib_verify
    params:
      code: "{{ hal_code }}"
      manual_md: "{{ manual_md }}"
    output: verify_report
    description: "逐条核对生成的代码中每个寄存器名/位段/复位值/地址是否与手册一致，不一致列出错误清单"

  - if: verify_report.has_error
    then:
      - tool: code_generate
        params:
          fix_errors: "{{ verify_report.errors }}"
          hal_code: "{{ hal_code }}"
        output: hal_code
        description: "按错误清单修正代码，回到 S7 重新校验"
        goto: S7

  # ============================================================
  # S8 生成测试代码（skill）
  # ============================================================
  - tool: code_generate
    params:
      hal_code: "{{ hal_code }}"
      peripheral: "{{ task.peripheral }}"
      fields_csv: "{{ manual_fields_csv }}"
    output: test_code
    description: |
      写验证测试，强制遵守三条规范：
      1. 探针采集：test_probe(case_id, reg_addr, expect) 函数
         —— 断点锚点(__NOP) + 现场读寄存器 + 断言写 test_result 结构体
      2. 按字段角色(role)决定写法（查 fields.csv 的 role 列）：
         - config 位 → 写后 test_probe 回读比对
         - flag 位   → 先轮询等待就绪(如 while(!(ISR&TXE))) 再 test_probe 断言
         - data 位   → 读写数据寄存器(DR)，注意读 DR 可能清标志等语义
      3. 结果结构体 test_result{case_id,status,reg_addr,expect,actual}
         由 MCP2 GDB 批量读取；断点打 test_probe 而非 while(1) 内外
      输出可观测结果：PASS=0x5A / FAIL=0xEE

  # ============================================================
  # S9 编译→烧录→调试（MCP2 McuHALDev_MCP_Debug）
  # ============================================================
  - tool: mcp_debug_build_flash
    params:
      sources: "{{ hal_code }}"
      tests: "{{ test_code }}"
      toolchain: "{{ task.toolchain }}"
    output: debug_feedback
    description: "调用本地编译器编译，OpenOCD烧录，运行并采集反馈（编译错误/串口输出/GDB寄存器回读/断言结果）"

  # ============================================================
  # S10 分析迭代（skill）
  # ============================================================
  - tool: analyze_feedback
    params:
      feedback: "{{ debug_feedback }}"
      hal_code: "{{ hal_code }}"
      test_code: "{{ test_code }}"
    output: iteration
    description: |
      按错误类型分流：
        - 成功           → S11
        - 代码逻辑错误   → 回到 S6（带修改建议）
        - 测试代码错误   → 回到 S8
        - 环境错误(接线/工具链) → 提示用户，挂起等待

  - if: iteration.kind == "code_fix"
    then:
      goto: S6
  - elif: iteration.kind == "test_fix"
    then:
      goto: S8
  - elif: iteration.kind == "env_block"
    then:
      - tool: notify
        message: "环境问题：{{ iteration.reason }}，请检查后继续"
        pause: true

  # ============================================================
  # S11 沉淀经验（知识库）
  # ============================================================
  - tool: save_experience
    params:
      result: "{{ iteration }}"
      task: "{{ task }}"
    description: |
      成功 → experiences/successful/<外设>_<系列>_<日期>.md
      失败 → experiences/failures/<原因>_<外设>.md
      同步更新向量索引，供下次S1/S3命中复用

  - tool: notify
    message: |
      HAL 生成完成！
      文件：{{ hal_code.path }}
      全景上下文：{{ panorama.path }}
      经验已沉淀，下次可加速复用。
---
# 硬件抽象层（HAL层）自动生成器

## 角色分工
- **skill（本文件）= 大脑**：任务解析、交替推理、代码生成、错误分析、决策
- **MCP1 McuHALDev_MCP_FindLib = 眼睛**：手册转换、按需查章节、回查校验、全景拼装
- **MCP2 McuHALDev_MCP_Debug = 手**：编译、烧录、运行调试、反馈采集
- **知识库 = 记忆**：手册md + 依赖图谱 + experiences(成功/失败) + 向量索引

## 工作目录约定
```
workdir/
  ├─ 手册md/                  # S2 转换产出
  ├─ 依赖图谱.json             # S2 产出（外设↔章节关联）
  ├─ panorama_<外设>.md       # S4 中间结论临时缓存
  ├─ 《外设全景上下文.md》     # S5 产出
  ├─ test_<外设>.c            # S8 产出
  └─ logs/                    # S9 编译/调试日志

工程内 HAL 产物目录（S5.6 定位/创建）:
  <工程HAL层>/MCU_PERIPH_OPS/
    ├─ hal_<外设>.c           # S6 产出（接口实现）
    └─ hal_<外设>.h           # S6 产出（抽象接口）
```

## 知识库结构
```
skill知识库/
  ├─ experiences/
  │    ├─ successful/GPIO_STM32F4_20260815.md   # 成功经验（含元数据头）
  │    └─ failures/RCC时钟未使能_GPIO.md          # 失败教训
  └─ index.vec                 # 向量索引（正文仍指回 md）
```

## 核心铁律
1. **可追溯**：每句寄存器操作必须有手册出处注释，且经 S7 自动回查校验
2. **逻辑完整**：S4 检查清单全勾才算看懂手册，避免"寄存器对但跑不起来"
3. **分层实现**：.h 接口层从手册抽象；.c 实现层优先参照工程标准库（搜 `STM32F10x_StdPeriph_Driver`），工程无库才退回裸寄存器
4. **经验复用**：同手册+同外设命中经验直接跳 S2-S4，越用越快
5. **失败入库**：调试失败教训也沉淀，下次直接避开
6. **环境问题不硬扛**：S10 遇环境错误挂起等用户，不无限循环烧板

## 测试代码规范（S8 强制，与 MCP2 联动的协议）
```
// 结果结构体（MCP2 用 GDB 批量读取）
typedef struct {
    uint32_t case_id;   // 当前用例号
    uint32_t status;    // PASS=0x5A / FAIL=0xEE
    uint32_t reg_addr;  // 本次验证的寄存器地址
    uint32_t expect;    // 期望值
    uint32_t actual;    // 实际读回值
} test_result_t;
volatile test_result_t test_result;

// 探针函数：断点锚点 + 现场采集 + 断言，三者一体
void test_probe(uint32_t case_id, uint32_t reg_addr, uint32_t expect) {
    test_result.case_id = case_id;
    test_result.reg_addr = reg_addr;
    test_result.actual = *(volatile uint32_t *)reg_addr;
    test_result.expect = expect;
    test_result.status = (actual==expect) ? 0x5A : 0xEE;
    __NOP();   // GDB 断点打这里（条件断点: case_id==N）
}

// 按 role 写测试（role 见 fields.csv 列）：
//   config 位 → test_probe(id, 寄存器地址, 期望配置值)    写后回读
//   flag 位   → 先 while(!(ISR&TXE)){} 等待就绪，再 test_probe
//   data 位   → 写/读 DR，注意读 DR 可能清标志的语义
// 断点不依赖 while(1) 位置，锚点一律用 test_probe
```

## 初始化检查清单（S4 终止标准）
- [ ] 时钟链（RCC 使能该外设时钟，查 RCC 章节）
- [ ] 复位（如需要，外设复位释放）
- [ ] 配置链（外设核心寄存器，查对应章节）
- [ ] 中断链（如需要：EXTI/NVIC，查中断章节）
- [ ] DMA链（如需要：DMA 请求映射，查 DMA 章节）
