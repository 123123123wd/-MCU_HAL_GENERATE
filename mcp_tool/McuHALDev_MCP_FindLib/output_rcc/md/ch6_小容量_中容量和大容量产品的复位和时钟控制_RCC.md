# 第6章 小容量、中容量和大容量产品的复位和时钟控制(RCC)

小容量产品是指闪存存储器容量在16K至32K字节之间的STM32F101xx、STM32F102xx和
STM32F103xx微控制器。

中容量产品是指闪存存储器容量在64K至128K字节之间的STM32F101xx、STM32F102xx和
STM32F103xx微控制器。

大容量产品是指闪存存储器容量在256K至512K字节之间的STM32F101xx和STM32F103xx微控
制器。

互联型产品是指STM32F105xx和STM32F107xx微控制器。

本章内容适用于小容量、中容量和大容量产品，互联型产品的相关内容在下一章讨论。


### 6.1 复位


STM32F10xxx支持三种复位形式，分别为系统复位、上电复位和备份区域复位。


#### 6.1.1 系统复位


除了时钟控制器的RCC_CSR寄存器中的复位标志位和备份区域中的寄存器(见图4)以外，系统
复位将复位所有寄存器至它们的复位状态。

当发生以下任一事件时，产生一个系统复位：

1. NRST引脚上的低电平(外部复位)
2. 窗口看门狗计数终止(WWDG复位)
3. 独立看门狗计数终止(IWDG复位)
4. 软件复位(SW复位)
5. 低功耗管理复位
可通过查看RCC_CSR控制状态寄存器中的复位状态标志位识别复位事件来源。

软件复位

通过将Cortex™-M3中断应用和复位控制寄存器中的SYSRESETREQ位置’1’，可实现软件复
位。请参考Cortex™-M3技术参考手册获得进一步信息。

低功耗管理复位

在以下两种情况下可产生低功耗管理复位：

1. 在进入待机模式时产生低功耗管理复位：
通过将用户选择字节中的nRST_STDBY位置’1’将使能该复位。这时，即使执行了进入待
机模式的过程，系统将被复位而不是进入待机模式。
2. 在进入停止模式时产生低功耗管理复位：
通过将用户选择字节中的nRST_STOP位置’1’将使能该复位。这时，即使执行了进入停机
模式的过程，系统将被复位而不是进入停机模式。

关于用户选择字节的进一步信息，请参考STM32F10xxx闪存编程手册。


#### 6.1.2 电源复位


当以下事件中之一发生时，产生电源复位：

1. 上电/掉电复位(POR/PDR复位)
2. 从待机模式中返回
图4)
电源复位将复位除了备份区域外的所有寄存器。(见

图中复位源将最终作用于RESET引脚，并在复位过程中保持低电平。复位入口矢量被固定在地
址0x0000_0004。更多细节，参阅表55：其它STM32F10xxx产品(小容量、中容量和大容量)的
向量表。

芯片内部的复位信号会在NRST引脚上输出，脉冲发生器保证每一个(外部或内部)复位源都能有
至少20μs的脉冲延时；当NRST引脚被拉低产生外部复位时，它将产生复位脉冲。

图7
复位电路


![figure](images/p055_fig.png)



#### 6.1.3 备份域复位


备份区域拥有两个专门的复位，它们只影响备份区域(见图4)。

当以下事件中之一发生时，产生备份区域复位。

1. 软件复位，备份区域复位可由设置备份域控制寄存器 (RCC_BDCR)(见6.3.9节)中的
BDRST位产生。
2. 在VDD和VBAT两者掉电的前提下，VDD或VBAT上电将引发备份区域复位。


### 6.2 时钟


三种不同的时钟源可被用来驱动系统时钟(SYSCLK)：

● HSI振荡器时钟

● HSE振荡器时钟

● PLL时钟

这些设备有以下2种二级时钟源：

● 40kHz低速内部RC，可以用于驱动独立看门狗和通过程序选择驱动RTC。RTC用于从停机/
待机模式下自动唤醒系统。

● 32.768kHz低速外部晶体也可用来通过程序选择驱动RTC(RTCCLK)。

当不被使用时，任一个时钟源都可被独立地启动或关闭，由此优化系统功耗。


![figure](images/p056_fig.png)



![figure](images/p056_fig.png)



![figure](images/p056_fig.png)


1．当HSI被用于作为PLL时钟的输入时，系统时钟能得到的最大频率是64MHz。
2．对于内部和外部时钟源的特性，请参考相应产品数据手册中“电气特性”章节。
用户可通过多个预分频器配置AHB、高速APB(APB2)和低速APB(APB1)域的频率。AHB和
APB2域的最大频率是72MHz。APB1域的最大允许频率是36MHz。SDIO接口的时钟频率固定
为HCLK/2。

RCC通过AHB时钟(HCLK)8分频后作为Cortex系统定时器(SysTick)的外部时钟。通过对SysTick
控制与状态寄存器的设置，可选择上述时钟或Cortex(HCLK)时钟作为SysTick时钟。ADC时钟
由高速APB2时钟经2、4、6或8分频后获得。

定时器时钟频率分配由硬件按以下2种情况自动设置：

1. 如果相应的APB预分频系数是1，定时器的时钟频率与所在APB总线频率一致。
2. 否则，定时器的时钟频率被设为与其相连的APB总线频率的2倍。


#### 6.2.1 HSE时钟


HSE/LSE时钟源
图9

|  | 硬件配置 |
|---|---|
| 外部时钟 |  |
| 晶体/陶瓷谐振器 |  |

![figure](images/p057_fig.png)


在时钟控制寄存器RCC_CR中的HSERDY位用来指示高速外部振荡器是否稳定。在启动时，直
到这一位被硬件置’1’，时钟才被释放出来。如果在时钟中断寄存器RCC_CIR中允许产生中断，
将会产生相应中断。

HSE晶体可以通过设置时钟控制寄存器里RCC_CR中的HSEON位被启动和关闭。


#### 6.2.2 HSI时钟


HSI时钟信号由内部8MHz的RC振荡器产生，可直接作为系统时钟或在2分频后作为PLL输入。

HSI RC振荡器能够在不需要任何外部器件的条件下提供系统时钟。它的启动时间比HSE晶体振
荡器短。然而，即使在校准之后它的时钟频率精度仍较差。

校准

制造工艺决定了不同芯片的RC振荡器频率会不同，这就是为什么每个芯片的HSI时钟频率在出
厂前已经被ST校准到1%(25°C)的原因。系统复位时，工厂校准值被装载到时钟控制寄存器的
HSICAL[7:0]位。

如果用户的应用基于不同的电压或环境温度，这将会影响RC振荡器的精度。可以通过时钟控制
寄存器里的HSITRIM[4:0]位来调整HSI频率。

时钟控制寄存器中的HSIRDY位用来指示HSI RC振荡器是否稳定。在时钟启动过程中，直到这
一位被硬件置’1’，HSI RC输出时钟才被释放。HSI RC可由时钟控制寄存器中的HSION位来启
动和关闭。

如果HSE晶体振荡器失效，HSI时钟会被作为备用时钟源。参考6.2.7

节时钟安全系统。


#### 6.2.3 PLL


内部PLL可以用来倍频HSI RC的输出时钟或HSE晶体输出时钟。参考图8和时钟控制寄存器。

PLL的设置(选择HIS振荡器除2或HSE振荡器为PLL的输入时钟，和选择倍频因子)必须在其被激
活前完成。一旦PLL被激活，这些参数就不能被改动。

如果PLL中断在时钟中断寄存器里被允许，当PLL准备就绪时，可产生中断申请。

如果需要在应用中使用USB接口，PLL必须被设置为输出48或72MHZ时钟，用于提供48MHz的
USBCLK时钟。


#### 6.2.4 LSE时钟


LSE晶体是一个32.768kHz的低速外部晶体或陶瓷谐振器。它为实时时钟或者其他定时功能提供
一个低功耗且精确的时钟源。

LSE晶体通过在备份域控制寄存器(RCC_BDCR)里的LSEON位启动和关闭。

在备份域控制寄存器(RCC_BDCR)里的LSERDY指示LSE晶体振荡是否稳定。在启动阶段，直
到这个位被硬件置’1’后，LSE时钟信号才被释放出来。如果在时钟中断寄存器里被允许，可产
生中断申请。

外部时钟源(LSE旁路)

在这个模式里必须提供一个32.768kHz频率的外部时钟源。你可以通过设置在备份域控制寄存器
(RCC_BDCR)里的LSEBYP和LSEON位来选择这个模式。具有50%占空比的外部时钟信号(方
波、正弦波或三角波)必须连到OSC32_IN引脚，同时保证OSC32_OUT引脚悬空，见图9。


#### 6.2.5 LSI时钟


LSI RC担当一个低功耗时钟源的角色，它可以在停机和待机模式下保持运行，为独立看门狗和
自动唤醒单元提供时钟。LSI时钟频率大约40kHz(在30kHz和60kHz之间)。进一步信息请参考数
据手册中有关电气特性部分。

LSI RC可以通过控制/状态寄存器(RCC_CSR)里的LSION位来启动或关闭。

在控制/状态寄存器(RCC_CSR)里的LSIRDY位指示低速内部振荡器是否稳定。在启动阶段，直
到这个位被硬件设置为’1’后，此时钟才被释放。如果在时钟中断寄存器(RCC_CIR)里被允许，
将产生LSI中断申请。

注意： 只有大容量和互联型产品可以进行LSI校准

LSI校准

可以通过校准内部低速振荡器LSI来补偿其频率偏移，从而获得精度可接受的RTC时间基数，以
及独立看门狗(IWDG)的超时时间(当这些外设以LSI为时钟源)。

校准可以通过使用TIM5的输入时钟(TIM5_CLK)测量LSI时钟频率实现。测量以HSE的精度为保
证，软件可以通过调整RTC的20位预分频器来获得精确的RTC时钟基数，以及通过计算得到精
确的独立看门狗(IWDG)的超时时间。

LSI校准步骤如下：

1. 打开TIM5，设置通道4为输入捕获模式；
2. 设置AFIO_MAPR的TIM5_CH4_IREMAP位为’1’，在内部把LSI连接到TIM5的通道4；
3. 通过TIM5的捕获/比较4事件或者中断来测量LSI时钟频率；
4. 根据测量结果和期望的RTC时间基数和独立看门狗的超时时间，设置20位预分频器。

系统复位后，HSI振荡器被选为系统时钟。当时钟源被直接或通过PLL间接作为系统时钟时，它
将不能被停止。

只有当目标时钟源准备就绪了(经过启动稳定阶段的延迟或PLL稳定)，从一个时钟源到另一个时
钟源的切换才会发生。在被选择时钟源没有就绪时，系统时钟的切换不会发生。直至目标时钟
源就绪，才发生切换。

在时钟控制寄存器(RCC_CR)里的状态位指示哪个时钟已经准备好了，哪个时钟目前被用作系统
时钟。


#### 6.2.7 时钟安全系统(CSS)


时钟安全系统可以通过软件被激活。一旦其被激活，时钟监测器将在HSE振荡器启动延迟后被
使能，并在HSE时钟关闭后关闭。

如果HSE时钟发生故障，HSE振荡器被自动关闭，时钟失效事件将被送到高级定时器(TIM1和
TIM8)的刹车输入端，并产生时钟安全中断CSSI，允许软件完成营救操作。此CSSI中断连接到
Cortex™-M3的NMI中断(不可屏蔽中断)。

注意： 一旦CSS被激活，并且HSE时钟出现故障，CSS中断就产生，并且NMI也自动产生。NMI将被不

断执行，直到CSS中断挂起位被清除。因此，在NMI的处理程序中必须通过设置时钟中断寄存器
(RCC_CIR)里的CSSC位来清除CSS中断。

如果HSE振荡器被直接或间接地作为系统时钟，(间接的意思是：它被作为PLL输入时钟，并且
PLL时钟被作为系统时钟)，时钟故障将导致系统时钟自动切换到HSI振荡器，同时外部HSE振荡
器被关闭。在时钟失效时，如果HSE振荡器时钟(被分频或未被分频)是用作系统时钟的PLL的输
入时钟，PLL也将被关闭。


#### 6.2.8 RTC时钟


通过设置备份域控制寄存器(RCC_BDCR) 里的RTCSEL[1:0] 位，RTCCLK 时钟源可以由
HSE/128、LSE或LSI时钟提供。除非备份域复位，此选择不能被改变。

LSE时钟在备份域里，但HSE和LSI时钟不是。因此：

● 如果LSE被选为RTC时钟：

─
只要VBAT维持供电，尽管VDD供电被切断，RTC仍继续工作。

● 如果LSI被选为自动唤醒单元(AWU)时钟：

─
如果VDD供电被切断， AWU状态不能被保证。有关LSI校准，详见6.2.5

节LSI时钟。

● 如果HSE时钟128分频后作为RTC时钟：

─
如果VDD供电被切断或内部电压调压器被关闭(1.8V域的供电被切断)，则RTC状态不确
定。
─
必须设置电源控制寄存器(见4.4.1节)的DPB位(取消后备区域的写保护)为’1’。


#### 6.2.9 看门狗时钟


如果独立看门狗已经由硬件选项或软件启动，LSI振荡器将被强制在打开状态，并且不能被关
闭。在LSI振荡器稳定后，时钟供应给IWDG。


#### 6.2.10 时钟输出


微控制器允许输出时钟信号到外部MCO引脚。

相应的GPIO端口寄存器必须被配置为相应功能。以下四个时钟信号可被选作MCO时钟：

● SYSCLK

● HSI

● HSE

时钟的选择由时钟配置寄存器(RCC_CFGR)中的MCO[2:0]位控制。


### 6.3 RCC寄存器描述


请参考第1章中有关寄存器描述中用到的缩写。


#### 6.3.1 时钟控制寄存器(RCC_CR)


偏移地址: 0x00

复位值: 0x000 XX83，X代表未定义

访问: 无等待状态, 字, 半字 和字节访问

| 位 | 位段 | 描述 |
|---|---|---|
| 31:26 |  | 保留，始终读为0。 |
| 25 |  | PLLRDY：PLL时钟就绪标志 (PLL clock ready flag)
PLL锁定后由硬件置’1’。
0：PLL未锁定；
1：PLL锁定。 |
| 24 |  | PLLON：PLL使能 (PLL enable)
由软件置’1’或清零。
当进入待机和停止模式时，该位由硬件清零。当PLL时钟被用作或被选择将要作为系统时钟
时，该位不能被清零。
0：PLL关闭；
1：PLL使能。 |
| 23:20 |  | 保留，始终读为0。 |
| 19 |  | CSSON：时钟安全系统使能 (Clock security system enable)
由软件置’1’或清零以使能时钟监测器。
0：时钟监测器关闭；
1：如果外部4-16MHz振荡器就绪，时钟监测器开启。 |
| 18 |  | HSEBYP：外部高速时钟旁路 (External high-speed clock bypass)
在调试模式下由软件置’1’或清零来旁路外部晶体振荡器。只有在外部4-16MHz振荡器关闭的情
况下，才能写入该位。
0：外部4-16MHz振荡器没有旁路；
1：外部4-16MHz外部晶体振荡器被旁路。 |
| 17 |  | HSERDY：外部高速时钟就绪标志 (External high-speed clock ready flag)
由硬件置’1’来指示外部4-16MHz振荡器已经稳定。在HSEON位清零后，该位需要6个外部4-
25MHz振荡器周期清零。
0：外部4-16MHz振荡器没有就绪；
1：外部4-16MHz振荡器就绪。 |
| 位16 | HSEON：外部高速时钟使能 (External high-speed clock enable) 由软件置’1’或清零。 当进入待机和停止模式时，该位由硬件清零，关闭4-16MHz外部振荡器。当外部4-16MHz振荡 器被用作或被选择将要作为系统时钟时，该位不能被清零。 0：HSE振荡器关闭； 1：HSE振荡器开启。 |
|---|---|
| 位15:8 | HSICAL[7:0]：内部高速时钟校准 (Internal high-speed clock calibration) 在系统启动时，这些位被自动初始化 |
| 位7:3 | HSITRIM[4:0]：内部高速时钟调整 (Internal high-speed clock trimming) 由软件写入来调整内部高速时钟，它们被叠加在HSICAL[5:0]数值上。 这些位在HSICAL[7:0]的基础上，让用户可以输入一个调整数值，根据电压和温度的变化调整 内部HSI RC振荡器的频率。 默认数值为16，可以把HSI调整到8MHz±1%；每步HSICAL的变化调整约40kHz。 |
| 位2 | 保留，始终读为0。 |
| 位1 | HSIRDY：内部高速时钟就绪标志 (Internal high-speed clock ready flag) 由硬件置’1’来指示内部8MHz振荡器已经稳定。在HSION位清零后，该位需要6个内部8MHz振 荡器周期清零。 0：内部8MHz振荡器没有就绪； 1：内部8MHz振荡器就绪。 |
| 位0 | HSION：内部高速时钟使能 (Internal high-speed clock enable) 由软件置’1’或清零。 当从待机和停止模式返回或用作系统时钟的外部4-16MHz振荡器发生故障时，该位由硬件置’1’ 来启动内部8MHz的RC振荡器。当内部8MHz振荡器被直接或间接地用作或被选择将要作为系 统时钟时，该位不能被清零。 0：内部8MHz振荡器关闭； 1：内部8MHz振荡器开启。 |

#### 6.3.2 时钟配置寄存器(RCC_CFGR)


偏移地址: 0x04

复位值: 0x0000 0000

访问: 0到2个等待周期，字，半字和字节访问

只有当访问发生在时钟切换时，才会插入1或2个等待周期。

| 位 | 位段 | 描述 |
|---|---|---|
| 31:27 |  | 保留，始终读为0。 |
| 位26:24 | MCO： 微控制器时钟输出 (Microcontroller clock output) 由软件置’1’或清零。 0xx：没有时钟输出； 100：系统时钟(SYSCLK)输出； 101：内部RC振荡器时钟(HSI)输出； 110：外部振荡器时钟(HSE)输出； 111：PLL时钟2分频后输出。 注意：- 该时钟输出在启动和切换MCO时钟源时可能会被截断。 - 在系统时钟作为输出至MCO引脚时，请保证输出时钟频率不超过50MHz (I/O口最高频率)。 |
|---|---|
| 位22 | USBPRE：USB预分频 (USB prescaler) 由软件置’1’或清’0’来产生48MHz的USB时钟。在RCC APB1ENR寄存器中使能USB时钟之 _ 前，必须保证该位已经有效。如果USB时钟被使能，该位不能被清零。 0：PLL时钟1.5倍分频作为USB时钟 1：PLL时钟直接作为USB时钟 |
| 位21:18 | PLLMUL：PLL倍频系数 (PLL multiplication factor) 由软件设置来确定PLL倍频系数。只有在PLL关闭的情况下才可被写入。 注意：PLL的输出频率不能超过72MHz 0000：PLL 2倍频输出 1000：PLL 10倍频输出 0001：PLL 3倍频输出 1001：PLL 11倍频输出 0010：PLL 4倍频输出 1010：PLL 12倍频输出 0011：PLL 5倍频输出 1011：PLL 13倍频输出 0100：PLL 6倍频输出 1100：PLL 14倍频输出 0101：PLL 7倍频输出 1101：PLL 15倍频输出 0110：PLL 8倍频输出 1110：PLL 16倍频输出 0111：PLL 9倍频输出 1111：PLL 16倍频输出 |
| 位17 | PLLXTPRE：HSE分频器作为PLL输入 (HSE divider for PLL entry) 由软件置’1’或清’0’来分频HSE后作为PLL输入时钟。只能在关闭PLL时才能写入此位。 0：HSE不分频 1：HSE 2分频 |
| 位16 | PLLSRC：PLL输入时钟源 (PLL entry clock source) 由软件置’1’或清’0’来选择PLL输入时钟源。只能在关闭PLL时才能写入此位。 0：HSI振荡器时钟经2分频后作为PLL输入时钟 1：HSE时钟作为PLL输入时钟。 |
| 位15:14 | ADCPRE[1:0]：ADC预分频 (ADC prescaler) 由软件置’1’或清’0’来确定ADC时钟频率 00：PCLK2 2分频后作为ADC时钟 01：PCLK2 4分频后作为ADC时钟 10：PCLK2 6分频后作为ADC时钟 11：PCLK2 8分频后作为ADC时钟 |
| 位13:11 | PPRE2[2:0]：高速APB预分频(APB2) (APB high-speed prescaler (APB2)) 由软件置’1’或清’0’来控制高速APB2时钟(PCLK2)的预分频系数。 0xx：HCLK不分频 100：HCLK 2分频 101：HCLK 4分频 110：HCLK 8分频 111：HCLK 16分频 |
| 位10:8 | PPRE1[2:0]：低速APB预分频(APB1) (APB low-speed prescaler (APB1)) 由软件置’1’或清’0’来控制低速APB1时钟(PCLK1)的预分频系数。 警告：软件必须保证APB1时钟频率不超过36MHz。 0xx：HCLK不分频 100：HCLK 2分频 101：HCLK 4分频 110：HCLK 8分频 111：HCLK 16分频 |
|---|---|
| 位7:4 | HPRE[3:0]： AHB预分频 (AHB Prescaler) 由软件置’1’或清’0’来控制AHB时钟的预分频系数。 0xxx：SYSCLK不分频 1000：SYSCLK 2分频 1100：SYSCLK 64分频 1001：SYSCLK 4分频 1101：SYSCLK 128分频 1010：SYSCLK 8分频 1110：SYSCLK 256分频 1011：SYSCLK 16分频 1111：SYSCLK 512分频 注意：当AHB时钟的预分频系数大于1时，必须开启预取缓冲器。详见闪存读取(第2.3.3节)。 |
| 位3:2 | SWS[1:0]：系统时钟切换状态 (System clock switch status) 由硬件置’1’或清’0’来指示哪一个时钟源被作为系统时钟。 00：HSI作为系统时钟； 01：HSE作为系统时钟； 10：PLL输出作为系统时钟； 11：不可用。 |
| 位1:0 | SW[1:0]：系统时钟切换 (System clock switch) 由软件置’1’或清’0’来选择系统时钟源。 在从停止或待机模式中返回时或直接或间接作为系统时钟的HSE出现故障时，由硬件强制选择 HSI作为系统时钟(如果时钟安全系统已经启动) 00：HSI作为系统时钟； 01：HSE作为系统时钟； 10：PLL输出作为系统时钟； 11：不可用。 |

#### 6.3.3 时钟中断寄存器 (RCC_CIR)


偏移地址: 0x08

复位值: 0x0000 0000

访问:无等待周期, 字, 半字 和字节访问

| 位 | 位段 | 描述 |
|---|---|---|
| 31:24 |  | 保留，始终读为0。 |
| 23 |  | CSSC：清除时钟安全系统中断 (Clock security system interrupt clear)
由软件置’1’来清除CSSF安全系统中断标志位CSSF。
0：无作用；
1：清除CSSF安全系统中断标志位。 |
| 位22:21 | 保留，始终读为0。 |
|---|---|
| 位20 | PLLRDYC：清除PLL就绪中断 (PLL ready interrupt clear) 由软件置’1’来清除PLL就绪中断标志位PLLRDYF。 0：无作用； 1：清除PLL就绪中断标志位PLLRDYF。 |
| 位19 | HSERDYC：清除HSE就绪中断 (HSE ready interrupt clear) 由软件置’1’来清除HSE就绪中断标志位HSERDYF。 0：无作用； 1：清除HSE就绪中断标志位HSERDYF。 |
| 位18 | HSIRDYC： 清除HSI就绪中断 (HSI ready interrupt clear) 由软件置’1’来清除HSI就绪中断标志位HSIRDYF。 0：无作用； 1：清除HSI就绪中断标志位HSIRDYF。 |
| 位17 | LSERDYC：清除LSE就绪中断 (LSE ready interrupt clear) 由软件置’1’来清除LSE就绪中断标志位LSERDYF。 0：无作用； 1：清除LSE就绪中断标志位LSERDYF。 |
| 位16 | LSIRDYC：清除LSI就绪中断 (LSI ready interrupt clear) 由软件置’1’来清除LSI就绪中断标志位LSIRDYF。 0：无作用； 1：清除LSI就绪中断标志位LSIRDYF。 |
| 位15:13 | 保留，始终读为0。 |
| 位12 | PLLRDYIE：PLL就绪中断使能 (PLL ready interrupt enable) 由软件置’1’或清’0’来使能或关闭PLL就绪中断。 0：PLL就绪中断关闭； 1：PLL就绪中断使能。 |
| 位11 | HSERDYIE：HSE就绪中断使能 (HSE ready interrupt enable) 由软件置’1’或清’0’来使能或关闭外部4-16MHz振荡器就绪中断。 0：HSE就绪中断关闭； 1：HSE就绪中断使能。 |
| 位10 | HSIRDYIE：HSI就绪中断使能 (HSI ready interrupt enable) 由软件置’1’或清’0’来使能或关闭内部8MHz RC振荡器就绪中断。 0：HSI就绪中断关闭； 1：HSI就绪中断使能。 |
| 位9 | LSERDYIE：LSE就绪中断使能 (LSE ready interrupt enable) 由软件置’1’或清’0’来使能或关闭外部32kHz RC振荡器就绪中断。 0：LSE就绪中断关闭； 1：LSE就绪中断使能。 |
| 位8 | LSIRDYIE：LSI就绪中断使能 (LSI ready interrupt enable) 由软件置’1’或清’0’来使能或关闭内部40kHz RC振荡器就绪中断。 0：LSI就绪中断关闭； 1：LSI就绪中断使能。 |
| 位7 | CSSF：时钟安全系统中断标志 (Clock security system interrupt flag) 在外部4-16MHz振荡器时钟出现故障时，由硬件置’1’。 由软件通过置’1’ CSSC位来清除。 0：无HSE时钟失效产生的安全系统中断； 1：HSE时钟失效导致了时钟安全系统中断。 |
| 位6:5 | 保留，始终读为0。 |
| 位4 | PLLRDYF：PLL就绪中断标志 (PLL ready interrupt flag) 在PLL就绪且PLLRDYIE位被置’1’时，由硬件置’1’。 由软件通过置’1’ PLLRDYC位来清除。 0：无PLL上锁产生的时钟就绪中断； 1：PLL上锁导致时钟就绪中断。 |
|---|---|
| 位3 | HSERDYF：HSE就绪中断标志 (HSE ready interrupt flag) 在外部低速时钟就绪且HSERDYIE位被置’1’时，由硬件置’1’。 由软件通过置’1’ HSERDYC位来清除。 0：无外部4-16MHz振荡器产生的时钟就绪中断； 1：外部4-16MHz振荡器导致时钟就绪中断。 |
| 位2 | HSIRDYF：HSI就绪中断标志 (HSI ready interrupt flag) 在内部高速时钟就绪且HSIRDYIE位被置’1’时，由硬件置’1’。 由软件通过置’1’ HSIRDYC位来清除。 0：无内部8MHz RC振荡器产生的时钟就绪中断； 1：内部8MHz RC振荡器导致时钟就绪中断。 |
| 位1 | LSERDYF：LSE就绪中断标志 (LSE ready interrupt flag) 在外部低速时钟就绪且LSERDYIE位被置’1’时，由硬件置’1’。 由软件通过置’1’ LSERDYC位来清除。 0：无外部32kHz振荡器产生的时钟就绪中断； 1：外部32kHz振荡器导致时钟就绪中断。 |
| 位0 | LSIRDYF：LSI就绪中断标志 (LSI ready interrupt flag) 在内部低速时钟就绪且LSIRDYIE位被置’1’时，由硬件置’1’。 由软件通过置’1’ LSIRDYC位来清除。 0：无内部40kHz RC振荡器产生的时钟就绪中断； 1：内部40kHz RC振荡器导致时钟就绪中断。 |

#### 6.3.4 APB2 外设复位寄存器 (RCC_APB2RSTR)


偏移地址: 0x0C

复位值: 0x0000 0000

访问：无等待周期, 字, 半字 和字节访问

| 位 | 位段 | 描述 |
|---|---|---|
| 31:16 |  | 保留，始终读为0。 |
| 15 |  | ADC3RST：ADC3接口复位 (ADC3 interface reset)
由软件置’1’或清’0’
0：无作用；
1：复位ADC3接口。 |
| 14 |  | USART1RST：USART1复位 (USART1 reset)
由软件置’1’或清’0’
0：无作用；
1：复位USART1。 |
| 位13 | TIM8RST：TIM8定时器复位 (TIM8 timer reset) 由软件置’1’或清’0’ 0：无作用； 1：复位TIM8定时器。 |
|---|---|
| 位12 | SPI1RST：SPI1复位 (SPI 1 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位SPI1。 |
| 位11 | TIM1RST：TIM1定时器复位 (TIM1 timer reset) 由软件置’1’或清’0’ 0：无作用； 1：复位TIM1定时器。 |
| 位10 | ADC2RST：ADC2接口复位 (ADC 2 interface reset) 由软件置’1’或清’0’ 0：无作用； 1：复位ADC2接口。 |
| 位9 | ADC1RST：ADC1接口复位 (ADC 1 interface reset) 由软件置’1’或清’0’ 0：无作用； 1：复位ADC1接口。 |
| 位8 | IOPGRST：IO端口G复位 (IO port G reset) 由软件置’1’或清’0’ 0：无作用； 1：复位IO端口G。 |
| 位7 | IOPFRST：IO端口F复位 (IO port F reset) 由软件置’1’或清’0’ 0：无作用； 1：复位IO端口F。 |
| 位6 | IOPERST：IO端口E复位 (IO port E reset) 由软件置’1’或清’0’ 0：无作用； 1：复位IO端口E。 |
| 位5 | IOPDRST：IO端口D复位 (IO port D reset) 由软件置’1’或清’0’ 0：无作用； 1：复位IO端口D。 |
| 位4 | IOPCRST：IO端口C复位 (IO port C reset) 由软件置’1’或清’0’ 0：无作用； 1：复位IO端口C。 |
| 位3 | IOPBRST：IO端口B复位 (IO port B reset) 由软件置’1’或清’0’ 0：无作用； 1：复位IO端口B。 |
| 位2 | IOPARST：IO端口A复位 (IO port A reset) 由软件置’1’或清’0’ 0：无作用； 1：复位IO端口A。 |
| 位1 | 保留，始终读为0。 |
| 位0 | AFIORST：辅助功能IO复位 (Alternate function I/O reset) 由软件置’1’或清’0’ 0：无作用； 1：复位辅助功能。 |
|---|---|

#### 6.3.5 APB1 外设复位寄存器 (RCC_APB1RSTR)


偏移地址：0x10

复位值：0x0000 0000

访问：无等待周期，字， 半字和字节访问

| 位 | 位段 | 描述 |
|---|---|---|
| 31:30 |  | 保留，始终读为0。 |
| 29 |  | DACRST：DAC接口复位 (DAC interface reset)
由软件置’1’或清’0’
0：无作用；
1：复位DAC接口。 |
| 28 |  | PWRRST：电源接口复位 (Power interface reset)
由软件置’1’或清’0’
0：无作用；
1：复位电源接口。 |
| 27 |  | BKPRST：备份接口复位 (Backup interface reset)
由软件置’1’或清’0’
0：无作用；
1：复位备份接口。 |
| 26 |  | 保留，始终读为0。 |
| 25 |  | CANRST：CAN复位 (CAN reset)
由软件置’1’或清’0’
0：无作用；
1：复位CAN。 |
| 24 |  | 保留，始终读为0。 |
| 23 |  | USBRST：USB复位 (USB reset)
由软件置’1’或清’0’
0：无作用；
1：复位USB。 |
| 22 |  | I2C2RST：I2C 2复位 (I2C 2 reset)
由软件置’1’或清’0’
0：无作用；
1：复位I2C 2。 |
| 21 |  | I2C1RST：I2C 1复位 (I2C 1 reset)
由软件置’1’或清’0’
0：无作用；
1：复位I2C 1。 |
| 位20 | UART5RST：UART5复位 (UART 5 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位UART5。 |
|---|---|
| 位19 | UART4RST：UART4复位 (UART 4 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位UART4。 |
| 位18 | USART3RST：USART3复位 (USART 3 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位USART3。 |
| 位17 | USART2RST：USART2复位 (USART 2 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位USART2。 |
| 位16 | 保留，始终读为0。 |
| 位15 | SPI3RST SPI3 复位 (SPI 3 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位SPI3。 |
| 位14 | SPI2RST：SPI2复位 (SPI 2 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位SPI2。 |
| 位13:12 | 保留，始终读为0。 |
| 位11 | WWDGRST：窗口看门狗复位 (Window watchdog reset) 由软件置’1’或清’0’ 0：无作用； 1：复位窗口看门狗。 |
| 位10:6 | 保留，始终读为0。 |
| 位5 | TIM7RST：定时器7复位 (Timer 7 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位TIM7定时器。 |
| 位4 | TIM6RST：定时器6复位 (Timer 6 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位TIM6定时器。 |
| 位3 | TIM5RST：定时器5复位 (Timer 5 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位TIM5定时器。 |
| 位2 | TIM4RST：定时器4复位 (Timer 4 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位TIM4定时器。 |
| 位1 | TIM3RST：定时器3复位 (Timer 3 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位TIM3定时器。 |
|---|---|
| 位0 | TIM2RST：定时器2复位 (Timer 2 reset) 由软件置’1’或清’0’ 0：无作用； 1：复位TIM2定时器。 |

#### 6.3.6 AHB外设时钟使能寄存器 (RCC_AHBENR)


偏移地址：0x14

复位值：0x0000 0014

访问：无等待周期, 字, 半字 和字节访问

注：
当外设时钟没有启用时，软件不能读出外设寄存器的数值，返回的数值始终是0x0。

| 位 | 位段 | 描述 |
|---|---|---|
| 31:11 |  | 保留，始终读为0。 |
| 10 |  | SDIOEN：SDIO时钟使能 (SDIO clock enable)
由软件置’1’或清’0’。
0：SDIO时钟关闭；
1：SDIO时钟开启。 |
| 9 |  | 保留，始终读为0。 |
| 8 |  | FSMCEN：FSMC时钟使能 (FSMC clock enable)
由软件置’1’或清’0’。
0：FSMC时钟关闭；
1：FSMC时钟开启。 |
| 7 |  | 保留，始终读为0。 |
| 6 |  | CRCEN：CRC时钟使能 (CRC clock enable)
由软件置’1’或清’0’。
0：CRC时钟关闭；
1：CRC时钟开启。 |
| 5 |  | 保留，始终读为0。 |
| 4 |  | FLITFEN：闪存接口电路时钟使能 (FLITF clock enable)
由软件置’1’或清’0’来开启或关闭睡眠模式时闪存接口电路时钟。
0：睡眠模式时闪存接口电路时钟关闭；
1：睡眠模式时闪存接口电路时钟开启。 |
| 3 |  | 保留，始终读为0。 |
| 2 |  | SRAMEN：SRAM时钟使能 (SRAM interface clock enable)
由软件置’1’或清’0’来开启或关闭睡眠模式时SRAM时钟。
0：睡眠模式时SRAM时钟关闭；
1：睡眠模式时SRAM时钟开启。 |
| 位1 | DMA2EN：DMA2时钟使能 (DMA2 clock enable) 由软件置’1’或清’0’。 0：DMA2时钟关闭； 1：DMA2时钟开启。 |
|---|---|
| 位0 | DMA1EN：DMA1时钟使能 (DMA1 clock enable) 由软件置’1’或清’0’。 0：DMA1时钟关闭； 1：DMA1时钟开启。 |

#### 6.3.7 APB2 外设时钟使能寄存器(RCC_APB2ENR)


偏移地址：0x18

复位值：0x0000 0000

访问：字，半字和字节访问

通常无访问等待周期。但在APB2总线上的外设被访问时，将插入等待状态直到APB2的外设访
问结束。

注：
当外设时钟没有启用时，软件不能读出外设寄存器的数值，返回的数值始终是0x0。

| 位 | 位段 | 描述 |
|---|---|---|
| 31:16 |  | 保留，始终读为0。 |
| 15 |  | ADC3EN：ADC3接口时钟使能 (ADC 3 interface clock enable)
由软件置’1’或清’0’
0：ADC3接口时钟关闭；
1：ADC3接口时钟开启。 |
| 14 |  | USART1EN：USART1时钟使能 (USART1 clock enable)
由软件置’1’或清’0’
0：USART1时钟关闭；
1：USART1时钟开启。 |
| 13 |  | TIM8EN：TIM8定时器时钟使能 (TIM8 Timer clock enable)
由软件置’1’或清’0’
0：TIM8定时器时钟关闭；
1：TIM8定时器时钟开启。 |
| 12 |  | SPI1EN：SPI1时钟使能 (SPI 1 clock enable)
由软件置’1’或清’0’
0：SPI1时钟关闭；
1：SPI1时钟开启。 |
| 11 |  | TIM1EN：TIM1定时器时钟使能 (TIM1 Timer clock enable)
由软件置’1’或清’0’
0：TIM1定时器时钟关闭；
1：TIM1定时器时钟开启。 |
| 10 |  | ADC2EN：ADC2接口时钟使能 (ADC 2 interface clock enable)
由软件置’1’或清’0’
0：ADC2接口时钟关闭；
1：ADC2接口时钟开启。 |
| 位9 | ADC1EN：ADC1接口时钟使能 (ADC 1 interface clock enable) 由软件置’1’或清’0’ 0：ADC1接口时钟关闭； 1：ADC1接口时钟开启。 |
|---|---|
| 位8 | IOPGEN：IO端口G时钟使能 (I/O port G clock enable) 由软件置’1’或清’0’ 0：IO端口G时钟关闭； 1：IO端口G时钟开启。 |
| 位7 | IOPFEN：IO端口F时钟使能 (I/O port F clock enable) 由软件置’1’或清’0’ 0：IO端口F时钟关闭； 1：IO端口F时钟开启。 |
| 位6 | IOPEEN：IO端口E时钟使能 (I/O port E clock enable) 由软件置’1’或清’0’ 0：IO端口E时钟关闭； 1：IO端口E时钟开启。 |
| 位5 | IOPDEN：IO端口D时钟使能 (I/O port D clock enable) 由软件置’1’或清’0’ 0：IO端口D时钟关闭； 1：IO端口D时钟开启。 |
| 位4 | IOPCEN：IO端口C时钟使能 (I/O port C clock enable) 由软件置’1’或清’0’ 0：IO端口C时钟关闭； 1：IO端口C时钟开启。 |
| 位3 | IOPBEN：IO端口B时钟使能 (I/O port B clock enable) 由软件置’1’或清’0’ 0：IO端口B时钟关闭； 1：IO端口B时钟开启。 |
| 位2 | IOPAEN：IO端口A时钟使能 (I/O port A clock enable) 由软件置’1’或清’0’ 0：IO端口A时钟关闭； 1：IO端口A时钟开启。 |
| 位1 | 保留，始终读为0。 |
| 位0 | AFIOEN：辅助功能IO时钟使能 (Alternate function I/O clock enable) 由软件置’1’或清’0’ 0：辅助功能IO时钟关闭； 1：辅助功能IO时钟开启。 |

#### 6.3.8 APB1 外设时钟使能寄存器(RCC_APB1ENR)


偏移地址：0x1C

复位值：0x0000 0000

访问：字、半字和字节访问

通常无访问等待周期。但在APB1总线上的外设被访问时，将插入等待状态直到APB1外设访问
结束。

注：
当外设时钟没有启用时，软件不能读出外设寄存器的数值，返回的数值始终是0x0。

| 位 | 位段 | 描述 |
|---|---|---|
| 31:30 |  | 保留，始终读为0。 |
| 29 |  | DACEN: DAC接口时钟使能 (DAC interface clock enable)
由软件置’1’或清’0’
0：DAC接口时钟关闭；
1：DAC接口时钟开启。 |
| 28 |  | PWREN：电源接口时钟使能 (Power interface clock enable)
由软件置’1’或清’0’
0：电源接口时钟关闭；
1：电源接口时钟开启。 |
| 27 |  | BKPEN：备份接口时钟使能 (Backup interface clock enable)
由软件置’1’或清’0’
0：备份接口时钟关闭；
1：备份接口时钟开启。 |
| 26 |  | 保留，始终读为0。 |
| 25 |  | CANEN：CAN时钟使能 (CAN clock enable)
由软件置’1’或清’0’
0：CAN时钟关闭；
1：CAN时钟开启。 |
| 24 |  | 保留，始终读为0。 |
| 23 |  | USBEN：USB时钟使能 (USB clock enable)
由软件置’1’或清’0’
0：USB时钟关闭；
1：USB时钟开启。 |
| 22 |  | I2C2EN：I2C 2时钟使能 (I2C 2 clock enable)
由软件置’1’或清’0’
0：I2C 2时钟关闭；
1：I2C 2时钟开启。 |
| 21 |  | I2C1EN：I2C 1时钟使能 (I2C 1 clock enable)
由软件置’1’或清’0’
0：I2C 1时钟关闭；
1：I2C 1时钟开启。 |
| 20 |  | UART5EN：UART5时钟使能 (UART 5 clock enable)
由软件置’1’或清’0’
0：UART5时钟关闭；
1：UART5时钟开启。 |
| 19 |  | UART4EN：UART4时钟使能 (UART 4 clock enable)
由软件置’1’或清’0’
0：UART4时钟关闭；
1：UART4时钟开启。 |
| 位18 | USART3EN：USART3时钟使能 (USART 3 clock enable) 由软件置’1’或清’0’ 0：USART3时钟关闭； 1：USART3时钟开启。 |
|---|---|
| 位17 | USART2EN：USART2时钟使能 (USART 2 clock enable) 由软件置’1’或清’0’ 0：USART2时钟关闭； 1：USART2时钟开启。 |
| 位16 | 保留，始终读为0。 |
| 位15 | SPI3EN：SPI 3时钟使能 (SPI 3 clock enable) 由软件置’1’或清’0’ 0：SPI 3时钟关闭； 1：SPI 3时钟开启。 |
| 位14 | SPI2EN：SPI 2时钟使能 (SPI 2 clock enable) 由软件置’1’或清’0’ 0：SPI 2时钟关闭； 1：SPI 2时钟开启。 |
| 位13:12 | 保留，始终读为0。 |
| 位11 | WWDGEN：窗口看门狗时钟使能 (Window watchdog clock enable) 由软件置’1’或清’0’ 0：窗口看门狗时钟关闭； 1：窗口看门狗时钟开启。 |
| 位10:6 | 保留，始终读为0。 |
| 位5 | TIM7EN：定时器7时钟使能 (Timer 7 clock enable) 由软件置’1’或清’0’ 0：定时器7时钟关闭； 1：定时器7时钟开启。 |
| 位4 | TIM6EN：定时器6时钟使能 (Timer 6 clock enable) 由软件置’1’或清’0’ 0：定时器6时钟关闭； 1：定时器6时钟开启。 |
| 位3 | TIM5EN：定时器5时钟使能 (Timer 5 clock enable) 由软件置’1’或清’0’ 0：定时器5时钟关闭； 1：定时器5时钟开启。 |
| 位2 | TIM4EN：定时器4时钟使能 (Timer 4 clock enable) 由软件置’1’或清’0’ 0：定时器4时钟关闭； 1：定时器4时钟开启。 |
| 位1 | TIM3EN：定时器3时钟使能 (Timer 3 clock enable) 由软件置’1’或清’0’ 0：定时器3时钟关闭； 1：定时器3时钟开启。 |
| 位0 | TIM2EN：定时器2时钟使能 (Timer 2 clock enable) 由软件置’1’或清’0’ 0：定时器2时钟关闭； 1：定时器2时钟开启。 |
偏移地址：0x20

复位值：0x0000 0000，只能由备份域复位有效复位

访问：0到3等待周期，字、半字和字节访问

当连续对该寄存器进行访问时，将插入等待状态。

此，这些位在复位后处于写保护状态，只有在电源控制寄存器(PWR_CR)中的DBP位置’1’后才
能对这些位进行改动。进一步信息请参考5.1节。这些位只能由备份域复位清除(见6.1.3节)。任
何内部或外部复位都不会影响这些位。

| 位 | 位段 | 描述 |
|---|---|---|
| 31:17 |  | 保留，始终读为0。 |
| 16 |  | BDRST：备份域软件复位 (Backup domain software reset)
由软件置’1’或清’0’
0：复位未激活；
1：复位整个备份域。 |
| 15 |  | RTCEN：RTC时钟使能 (RTC clock enable)
由软件置’1’或清’0’
0：RTC时钟关闭；
1：RTC时钟开启。 |
| 14:10 |  | 保留，始终读为0。 |
| 9:8 |  | RTCSEL[1:0]：RTC时钟源选择 (RTC clock source selection)
由软件设置来选择RTC时钟源。一旦RTC时钟源被选定，直到下次后备域被复位，它不能在被
改变。可通过设置BDRST位来清除。
00：无时钟；
01：LSE振荡器作为RTC时钟；
10：LSI振荡器作为RTC时钟；
11：HSE振荡器在128分频后作为RTC时钟。 |
| 7:3 |  | 保留，始终读为0。 |
| 2 |  | LSEBYP：外部低速时钟振荡器旁路 (External low-speed oscillator bypass)
在调试模式下由软件置’1’或清’0’来旁路LSE。只有在外部32kHz振荡器关闭时，才能写入该位
0：LSE时钟未被旁路；
1：LSE时钟被旁路。 |
| 1 |  | LSERDY：外部低速LSE就绪 (External low-speed oscillator ready)
由硬件置’1’或清’0’来指示是否外部32kHz振荡器就绪。在LSEON被清零后，该位需要6个外部
低速振荡器的周期才被清零。
0：外部32kHz振荡器未就绪；
1：外部32kHz振荡器就绪。 |
| 0 |  | LSEON：外部低速振荡器使能 (External low-speed oscillator enable)
由软件置’1’或清’0’
0：外部32kHz振荡器关闭；
1：外部32kHz振荡器开启。 |
偏移地址：0x24

复位值：0x0C00 0000，除复位标志外由系统复位清除，复位标志只能由电源复位清除。

访问：0到3等待周期，字、半字和字节访问

当连续对该寄存器进行访问时，将插入等待状态。

| 位 | 位段 | 描述 |
|---|---|---|
| 31 |  | LPWRRSTF：低功耗复位标志 (Low-power reset flag)
在低功耗管理复位发生时由硬件置’1’；由软件通过写RMVF位清除。
0：无低功耗管理复位发生;
1：发生低功耗管理复位.
关于低功耗管理复位的详细信息，请参考6.1.1节的”低功耗管理复位”。 |
| 30 |  | WWDGRSTF：窗口看门狗复位标志 (Window watchdog reset flag)
在窗口看门狗复位发生时由硬件置’1’；由软件通过写RMVF位清除。
0：无窗口看门狗复位发生；
1：发生窗口看门狗复位。 |
| 29 |  | IWDGRSTF：独立看门狗复位标志 (Independent watchdog reset flag)
在独立看门狗复位发生在V 区域时由硬件置’1’；由软件通过写RMVF位清除。
DD
0：无独立看门狗复位发生；
1：发生独立看门狗复位。 |
| 28 |  | SFTRSTF：软件复位标志 (Software reset flag)
在软件复位发生时由硬件置’1’；由软件通过写RMVF位清除。
0：无软件复位发生；
1：发生软件复位。 |
| 27 |  | PORRSTF：上电/掉电复位标志 (POR/PDR reset flag)
在上电/掉电复位发生时由硬件置’1’；由软件通过写RMVF位清除。
0：无上电/掉电复位发生；
1：发生上电/掉电复位。 |
| 26 |  | PINRSTF：NRST引脚复位标志 (PIN reset flag)
在NRST引脚复位发生时由硬件置’1’；由软件通过写RMVF位清除。
0：无NRST引脚复位发生；
1：发生NRST引脚复位。 |
| 25 |  | 保留，读操作返回0 |
| 24 |  | RMVF：清除复位标志 (Remove reset flag)
由软件置’1’来清除复位标志。
0：无作用；
1：清除复位标志。 |
| 23:2 |  | 保留，读操作返回0 |
| 1 |  | LSIRDY：内部低速振荡器就绪 (Internal low-speed oscillator ready)
由硬件置’1或清’0’来指示内部40kHz RC振荡器是否就绪。在LSION清零后，3个内部40kHz RC
振荡器的周期后LSIRDY被清零。
0：内部40kHz RC振荡器时钟未就绪；
1：内部40kHz RC振荡器时钟就绪。 |
| 位0 | LSION：内部低速振荡器使能 (Internal low-speed oscillator enable) 由软件置’1或清’0’。 0：内部40kHz RC振荡器关闭； 1：内部40kHz RC振荡器开启。 |
|---|---|
1：内部40kHz RC振荡器开启。


**表15 RCC寄存器地址映像和复位值**


| 偏移 | 寄存器 | 31 | 30 | 29 | 28 | 27 | 26 | 25 | 24 | 23 | 22 | 21 | 20 | 19 | 18 | 17 | 16 | 15 | 14 | 13 | 12 | 11 | 10 | 9 | 8 | 7 | 6 | 5 | 4 | 3 | 2 | 1 | 0 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 000h | RCC CR _ | 保留 |  |  |  |  |  | PLLRDY 0 | PLLON 0 | 保留 |  |  |  | CSSON 0 | HSEBYP 0 | HSERDY 0 | HSEON 0 | HSICAL[7:0] 0 0 0 0 0 0 0 0 |  |  |  |  |  |  |  | HSITRIM[4:0] 1 0 0 0 0 |  |  |  |  | 保留 | HSIRDY 1 | HSION 1 |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 004h | RCC CFGR _ | 保留 |  |  |  |  | MCO[2:0] 0 0 0 |  |  | 保留 | USBPRE 0 | PLLMUL[3:0] 0 0 0 0 |  |  |  | PLLXTPRE 0 | PLLSRC 0 | ADC PRE [1:0] 0 0 |  | PRRE2 [2:0] 0 0 0 |  |  | PRRE1 [2:0] 0 0 0 |  |  | HPRE[3:0] 0 0 0 0 |  |  |  | SWS[1:0 ] 0 0 |  | SW[1:0] 0 0 |  |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 008h | RCC CIR _ | 保留 |  |  |  |  |  |  |  | CSSC 0 | 保留 |  | PLLRDYC 0 | HSERDYC 0 | HSIRDYC 0 | LSERDYC 0 | LSIRDYC 0 | 保留 |  |  | PLLRDYIE 0 | HSERDYIE 0 | HSIRDYIE 0 | LSERDYIE 0 | LSIRDYIE 0 | CSSF 0 | 保留 |  | PLLRDYF 0 | HSERDYF 0 | HSIRDYF 0 | LSERDYF 0 | LSIRDYF 0 |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 00Ch | RCC APB2RSTR _ | 保留 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | ADC3RST 0 | USART1RST 0 | TIM8RST 0 | SPIRST 0 | TIM1RST 0 | ADC2RST 0 | ADC1RST 0 | IOPGRST 0 | IOPFRST 0 | IOPERST 0 | IOPDRST 0 | IOPCRST 0 | IOPBRST 0 | IOPARST 0 | 保留 | AFIORST 0 |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 010h | RCC APB1RSTR _ | 保留 |  | DACRST 0 | PWRRST 0 | BKPRST 0 | 保留 | CANRST 0 | 保留 | USBRST 0 | I2C2RST 0 | I2C1RST 0 | UART5RST 0 | UART4RST 0 | USART3RST 0 | USART2RST 0 | 保留 | SPI3RST 0 | SPI2RST 0 | 保留 |  | WWDGRST 0 | 保留 |  |  |  |  | TIM7RST 0 | TIM6RST 0 | TIM5RST 0 | TIM4RST 0 | TIM3RST 0 | TIM2RST 0 |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 014h | RCC AHBENR _ | 保留 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | SDIOEN 0 | 保留 | FSMCEN 0 | 保留 | CRCEN 0 | 保留 | FLITFEN 1 | 保留 | SRAMEN 1 | DMA2EN 0 | DMA1EN 0 |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 018h | RCC APB2ENR _ | 保留 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | ADC3EN 0 | USART1EN 0 | TIM8RST 0 | SPI1EN 0 | TIM1EN 0 | ADC2EN 0 | ADC1EN 0 | IOPGEN 0 | IOPFEN 0 | IOPEEN 0 | IOPDEN 0 | IOPCEN 0 | IOPBEN 0 | IOPAEN 0 | 保留 | AFIOEN 0 |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 01Ch | RCC APB1ENR _ | 保留 |  | DACRST 0 | PWREN 0 | BKPEN 0 | 保留 | CANEN 0 | 保留 | USBEN 0 | I2C2EN 0 | I2C1EN 0 | UART5EN 0 | UART4EN 0 | USART3EN 0 | USART2EN 0 | 保留 | SPI3EN 0 | SPI2EN 0 | 保留 |  | WWDGEN 0 | 保留 |  |  |  |  | TIM7EN 0 | TIM6EN 0 | TIM5EN 0 | TIM4EN 0 | TIM3EN 0 | TIM2EN 0 |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 020h | RCC BDCR _ | 保留 |  |  |  |  |  |  |  |  |  |  |  |  |  |  | BDRST 0 | RTCEN 0 | 保留 |  |  |  |  | RTC SEL [1:0] 0 0 |  | 保留 |  |  |  |  | LSEBYP 0 | LSERDYF 0 | LSEON 0 |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 024h | RCC CSR _ | LPWRRSTF 0 | WWDGRSTF 0 | IWDGRSTF 0 | SFTRSTF 0 | PORRSTF 1 | PINRSTF 1 | 保留 | RMVF 0 | 保留 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | LSIRDY 0 | LSION 0 |
|  | 复位值 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |