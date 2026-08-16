/**
 * @file    gpio_hal.h
 * @brief   GPIO 硬件抽象层（HAL）接口定义
 *
 * 本文件定义了 GPIO 外设的抽象接口，包括端口、引脚、模式/速度枚举，
 * 以及基于函数指针的操作结构体。底层实现可针对不同 MCU 平台进行替换，
 * 上层代码通过 gpio_hal_ops_t 统一调用，实现驱动与硬件解耦。
 */

#ifndef SPI_GPIO_HAL_H
#define SPI_GPIO_HAL_H

#include <stdint.h>

/*========================= 端口枚举 =========================*/

/**
 * @enum    gpio_port
 * @brief   GPIO 端口号枚举
 */
typedef enum
{
   HAL_GPIOA,      /**< GPIO 端口 A */
   HAL_GPIOB,      /**< GPIO 端口 B */
   HAL_GPIOC,      /**< GPIO 端口 C */
} gpio_port;

/*========================= 引脚枚举 =========================*/

/**
 * @enum    gpio_pin
 * @brief   引脚号枚举（0 ~ 15）
 */
typedef enum
{
    PIN_0  = 0,  /**< Pin 0  */
    PIN_1  = 1,  /**< Pin 1  */
    PIN_2  = 2,  /**< Pin 2  */
    PIN_3  = 3,  /**< Pin 3  */
    PIN_4  = 4,  /**< Pin 4  */
    PIN_5  = 5,  /**< Pin 5  */
    PIN_6  = 6,  /**< Pin 6  */
    PIN_7  = 7,  /**< Pin 7  */
    PIN_8  = 8,  /**< Pin 8  */
    PIN_9  = 9,  /**< Pin 9  */
    PIN_10 = 10, /**< Pin 10 */
    PIN_11 = 11, /**< Pin 11 */
    PIN_12 = 12, /**< Pin 12 */
    PIN_13 = 13, /**< Pin 13 */
    PIN_14 = 14, /**< Pin 14 */
    PIN_15 = 15, /**< Pin 15 */
} gpio_pin;

/*========================= 模式枚举 =========================*/

/**
 * @enum    gpio_mode
 * @brief   GPIO 工作模式，对应 STM32 标准配置
 */
typedef enum
{
    MODE_AIN,         /**< 模拟输入                          */
    MODE_IN_FLOATING, /**< 浮空输入                          */
    MODE_IPD,         /**< 下拉输入                          */
    MODE_IPU,         /**< 上拉输入                          */
    MODE_OUT_OD,      /**< 开漏输出                          */
    MODE_OUT_PP,      /**< 推挽输出                          */
    MODE_AF_OD,       /**< 复用开漏输出                      */
    MODE_AF_PP,       /**< 复用推挽输出                      */
} gpio_mode;

/*========================= 速度枚举 =========================*/

/**
 * @enum    gpio_speed
 * @brief   GPIO 输出速度等级
 */
typedef enum
{
    SPEED_LOW,       /**< 低速    （~10 MHz）  */
    SPEED_MEDIUM,    /**< 中速    （~50 MHz）  */
    SPEED_HIGH,      /**< 高速    （~100 MHz） */
    SPEED_VERY_HIGH, /**< 超高速  （~180 MHz） */
} gpio_speed;

/*========================= 电平状态枚举 ======================*/

/**
 * @enum    gpio_level
 * @brief   引脚电平状态
 */
typedef enum
{
    LEVEL_RESET = 0,  /**< 低电平 */
    LEVEL_SET   = 1,  /**< 高电平 */
} gpio_level;

/*========================= HAL 操作结构体 ====================*/

/**
 * @struct  gpio_hal_ops_t
 * @brief   GPIO 硬件抽象操作表
 *
 * 通过函数指针将 GPIO 的初始化、输出控制、输入读取等操作抽象出来，
 * 具体的 MCU 平台只需实现这些函数并赋值给该结构体实例即可接入上层逻辑。
 */
typedef struct
{
    /**
     * @brief   初始化指定引脚
     * @param   port     GPIO 端口
     * @param   pin      引脚号
     * @param   mode     工作模式
     * @param   speed    输出速度
     * @param   af       复用功能号（-1 表示不使用复用功能）
     */
    void (*init)(gpio_port port, gpio_pin pin, gpio_mode mode,
                 gpio_speed speed, int8_t af);

    /**
     * @brief   将指定引脚输出高电平
     * @param   port  GPIO 端口
     * @param   pin   引脚号
     */
    void (*set_pin)(gpio_port port, gpio_pin pin);

    /**
     * @brief   将指定引脚输出低电平
     * @param   port  GPIO 端口
     * @param   pin   引脚号
     */
    void (*clear_pin)(gpio_port port, gpio_pin pin);

    /**
     * @brief   翻转指定引脚的电平
     * @param   port  GPIO 端口
     * @param   pin   引脚号
     */
    void (*toggle)(gpio_port port, gpio_pin pin);

    /**
     * @brief   读取指定引脚的电平状态
     * @param   port  GPIO 端口
     * @param   pin   引脚号
     * @return  LEVEL_SET=高电平, LEVEL_RESET=低电平
     */
    gpio_level (*read)(gpio_port port, gpio_pin pin);

} gpio_hal_ops_t;


/*========================= 接口获取函数 ==========================*/

/**
 * @brief   获取当前平台的 GPIO HAL 操作实例
 *
 * 应用程序通过此函数获得 gpio_hal_ops_t 结构体，之后所有 GPIO
 * 操作均通过该结构体的函数指针完成，无需关心底层是哪个 MCU 平台。
 *
 * @return  gpio_hal_ops_t 结构体（内含各操作函数指针）
 *
 * @code
 *     // ========== 使用示例 ==========
 *     #include "gpio_hal.h"
 *
 *     // 1. 获取 HAL 操作实例（值拷贝，开销很小）
 *     gpio_hal_ops_t gpio = gpio_hal_GetOps();
 *
 *     // 2. 初始化 LED 引脚（PC13，推挽输出，低速）
 *     gpio.init(HAL_GPIOC, PIN_13, MODE_OUT_PP, SPEED_LOW, -1);
 *
 *     // 3. 输出控制
 *     gpio.set_pin(HAL_GPIOC, PIN_13);      // 高电平
 *     gpio.clear_pin(HAL_GPIOC, PIN_13);    // 低电平
 *     gpio.toggle(HAL_GPIOC, PIN_13);       // 翻转
 *
 *     // 4. 输入读取
 *     gpio_level level = gpio.read(HAL_GPIOB, PIN_0);
 *     if (level == LEVEL_SET) {
 *         // 高电平
 *     }
 * @endcode
 */
gpio_hal_ops_t* gpio_hal_GetOps(void);

#endif /* SPI_GPIO_HAL_H */
