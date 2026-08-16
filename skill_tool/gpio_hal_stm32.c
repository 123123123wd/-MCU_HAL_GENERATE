/**
 * @file    gpio_hal_stm32.c
 * @brief   GPIO HAL — STM32F10x 平台实现
 *
 * 实现 gpio_hal.h 定义的抽象接口，底层调用 ST 标准库。
 * 函数指针赋给 gpio_hal_ops_t 实例后供上层调用。
 */

#include "gpio_hal.h"
#include "stm32f10x.h"
#include "stdio.h"
/*===================================================================*
 *  辅助函数：抽象枚举 -> STM32 硬件值  (私有，不对外暴露)            *
 *===================================================================*/

/**
 * @brief   使能指定 GPIO 端口的时钟
 * @param   port  抽象端口号
 */
static void enable_port_clock(gpio_port port)
{
    switch (port) {
        case HAL_GPIOA:
            RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);
            break;
        case HAL_GPIOB:
            RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOB, ENABLE);
            break;
        case HAL_GPIOC:
            RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOC, ENABLE);
            break;
        default:
            break;
    }
}

/**
 * @brief   将抽象 gpio_pin 转为 STM32 16 位引脚掩码 (GPIO_Pin_0 ~ _15)
 */
static uint16_t hal_pin_to_mask(gpio_pin pin)
{
    return 1u << (uint16_t)pin;
}

/**
 * @brief   将抽象 gpio_mode 转为 ST 库 GPIOMode_TypeDef
 */
static GPIOMode_TypeDef hal_mode_to_stm32(gpio_mode mode)
{
    switch (mode) {
        case MODE_AIN:         return GPIO_Mode_AIN;
        case MODE_IN_FLOATING: return GPIO_Mode_IN_FLOATING;
        case MODE_IPD:         return GPIO_Mode_IPD;
        case MODE_IPU:         return GPIO_Mode_IPU;
        case MODE_OUT_OD:      return GPIO_Mode_Out_OD;
        case MODE_OUT_PP:      return GPIO_Mode_Out_PP;
        case MODE_AF_OD:       return GPIO_Mode_AF_OD;
        case MODE_AF_PP:       return GPIO_Mode_AF_PP;
        default:               return GPIO_Mode_Out_PP;
    }
}

/**
 * @brief   将抽象 gpio_speed 转为 ST 库 GPIOSpeed_TypeDef
 */
static GPIOSpeed_TypeDef hal_speed_to_stm32(gpio_speed speed)
{
    switch (speed) {
        case SPEED_LOW:       return GPIO_Speed_2MHz;
        case SPEED_MEDIUM:    return GPIO_Speed_10MHz;
        case SPEED_HIGH:      return GPIO_Speed_50MHz;
        case SPEED_VERY_HIGH: return GPIO_Speed_50MHz;   /* F1 最高仅 50 MHz */
        default:              return GPIO_Speed_10MHz;
    }
}

/**
 * @brief   抽象端口号 -> STM32 GPIO_TypeDef 指针
 */
static GPIO_TypeDef *port_to_reg(gpio_port port)
{
    switch (port) {
        case HAL_GPIOA: return GPIOA;
        case HAL_GPIOB: return GPIOB;
        case HAL_GPIOC: return GPIOC;
        default:        return NULL;    /* 无效端口返回 NULL，上层调用将触发硬 fault，便于调试 */
    }
}

/*===================================================================*
 *  HAL 接口实现（static，通过 ops 结构体暴露）                      *
 *===================================================================*/

/**
 * @brief   初始化 GPIO 引脚
 */
static void gpio_init_stm32(gpio_port port, gpio_pin pin, gpio_mode mode,
                            gpio_speed speed, int8_t af)
{
    GPIO_InitTypeDef gi;

    (void)af;           /* F1 的标准库初始化不需要 AF 号 */

    enable_port_clock(port);

    gi.GPIO_Pin   = hal_pin_to_mask(pin);
    gi.GPIO_Mode  = hal_mode_to_stm32(mode);
    gi.GPIO_Speed = hal_speed_to_stm32(speed);

    GPIO_Init(port_to_reg(port), &gi);
}

/**
 * @brief   输出高电平
 */
static void set_pin_stm32(gpio_port port, gpio_pin pin)
{
    GPIO_SetBits(port_to_reg(port), hal_pin_to_mask(pin));
}

/**
 * @brief   输出低电平
 */
static void clear_pin_stm32(gpio_port port, gpio_pin pin)
{
    GPIO_ResetBits(port_to_reg(port), hal_pin_to_mask(pin));
}

/**
 * @brief   翻转电平
 */
static void toggle_stm32(gpio_port port, gpio_pin pin)
{
    uint16_t mask = hal_pin_to_mask(pin);
    GPIO_TypeDef *reg = port_to_reg(port);

    if (GPIO_ReadOutputDataBit(reg, mask))
        GPIO_ResetBits(reg, mask);
    else
        GPIO_SetBits(reg, mask);
}

/**
 * @brief   读取输入电平
 * @return  LEVEL_SET 或 LEVEL_RESET
 */
static gpio_level read_stm32(gpio_port port, gpio_pin pin)
{
    return (GPIO_ReadInputDataBit(port_to_reg(port), hal_pin_to_mask(pin))
            ? LEVEL_SET : LEVEL_RESET);
}

/*===================================================================*
 *  导出操作实例 — 上层代码通过此结构体调用 HAL                      *
 *===================================================================*/

/**
 * @brief   STM32F10x 平台 GPIO HAL 操作实例
 *
 * 将所有 GPIO 操作函数指针封装为一个常量结构体，由 gpio_hal_GetOps()
 * 返回给上层使用。static 限定使其仅在该编译单元内可见，避免符号冲突。
 */
static const gpio_hal_ops_t gpio_hal_stm32 = {
    .init       = gpio_init_stm32,
    .set_pin    = set_pin_stm32,
    .clear_pin  = clear_pin_stm32,
    .toggle     = toggle_stm32,
    .read       = read_stm32,
};

gpio_hal_ops_t* gpio_hal_GetOps(void)
{
    return &gpio_hal_stm32;
}
