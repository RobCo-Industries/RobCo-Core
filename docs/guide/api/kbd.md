# Keypad scanner

This page covers the TI TCA8418 keypad scanner. The chip scans a key matrix of up to 8 rows and 10 columns on the I2C bus that [`i2c.h`](./buses.md#i2c-master-i2ch) drives. Return codes and context rules follow the [Conventions](../API.md#conventions).

## TCA8418 keypad scanner (`kbd.h`)

`kbd.h` drives one chip at the fixed address `0x34`. It needs `i2c_init()` first and runs in main context only. It polls the chip and allocates no memory.

The chip has 18 pins: ROW0 to ROW7 and COL0 to COL9. Each pin is part of the key matrix or a plain GPIO. Every register is 0 after power-on, so every pin starts as a GPIO input with its pull-up on. The key of row r and column c has the number `r * 10 + c + 1`, from 1 to 80. The chip debounces the matrix itself and keeps up to 10 key events in a FIFO. A FIFO byte has bit 7 set for a press and the key number in bits 6 to 0. The data sheet is SCPS215G.

One column pin outside the matrix can drive a lamp. The pin is a GPIO output that rests high. A low pin lights the lamp.

| Constant | Value | Meaning |
|---|---|---|
| `KBD_ADDR` | `0x34` | I2C address |
| `KBD_ROWS`, `KBD_COLS` | `8`, `10` | Largest matrix |
| `KBD_KEYS` | `80` | Key numbers 1 to 80 |
| `KBD_FIFO` | `10` | Events the FIFO holds |
| `KBD_NO_LAMP` | `0xff` | No lamp pin |
| `KBD_REG_*` | | Register addresses: `CFG` `0x01`, `INT_STAT` `0x02`, `KEY_LCK_EC` `0x03`, `KEY_EVENT_A` `0x04`, `GPIO_DAT_OUT1` to `3` `0x17` to `0x19`, `KP_GPIO1` to `3` `0x1d` to `0x1f`, `GPI_EM1` to `3` `0x20` to `0x22`, `GPIO_DIR1` to `3` `0x23` to `0x25` |
| `KBD_CFG_KE_IEN`, `KBD_CFG_OVR_FLOW_IEN`, `KBD_CFG_OVR_FLOW_M` | `0x01`, `0x08`, `0x20` | Bits of `CFG` |
| `KBD_INT_K`, `KBD_INT_GPI`, `KBD_INT_K_LCK`, `KBD_INT_OVR_FLOW`, `KBD_INT_CAD` | `0x01` to `0x10` | Bits of `INT_STAT` |
| `KBD_INT_ALL` | `0x1f` | Every bit of `INT_STAT` |
| `KBD_EVENT_PRESS`, `KBD_EVENT_KEY`, `KBD_EVENT_NONE` | `0x80`, `0x7f`, `0` | Parts of a FIFO byte, and the byte of an empty FIFO |
| `KBD_LCK_EC_COUNT` | `0x0f` | Event count in `KEY_LCK_EC` |
| `KBD_PINS_PER_REG` | `8` | Pins per register of a group |
| `KBD_PLAN_MAX` | `9` | Writes a plan holds |
| `KBD_ERR_ARG` | `-40` | Bad size, lamp column, NULL, or no lamp |
| `KBD_ERR_ABSENT` | `-41` | Nothing acknowledged the probe |
| `KBD_ERR_BUS` | `-42` | Any other I2C failure, including a missing `i2c_init()` |
| `KBD_ERR_ID` | `-43` | A register did not read back as written |
| `KBD_ERR_DETACHED` | `-44` | `kbd_attach()` has not succeeded |

### Pure helpers

```c
int kbd_plan_attach(unsigned rows, unsigned cols, unsigned lamp_col, kbd_plan_t *plan);
int kbd_plan_lamp(unsigned lamp_col, int on, kbd_plan_t *plan);
```

These run on the host, in `src/lib/kbd_regs.c`. A `kbd_plan_t` lists up to `KBD_PLAN_MAX` register writes in order.

`kbd_plan_attach()` puts ROW0 to ROW`rows-1` and COL0 to COL`cols-1` in the matrix. `rows` is 1 to 8 and `cols` 1 to 10. `lamp_col` is a column from `cols` to 9, or `KBD_NO_LAMP`. Anything else gives `KBD_ERR_ARG`. The plan writes `CFG` to `0x29`, which turns on key events and the overflow flag and makes a full FIFO push out its oldest event. It then writes `KP_GPIO1` to `3` with the matrix pins and `GPI_EM1` to `3` with 0, so no GPIO pin makes an event. With a lamp it adds two writes: the lamp's bit to its `GPIO_DAT_OUT` register, then to its `GPIO_DIR` register. The level comes first, so the pin never drives low by accident. For 8 rows, 9 columns and lamp column 9, the values are `0x29`, `0xff`, `0xff`, `0x01`, 0, 0, 0, then `0x02` to `0x19` and `0x02` to `0x25`.

`kbd_plan_lamp()` gives one write to the lamp's `GPIO_DAT_OUT` register: 0 when `on`, the lamp's bit when off. `KBD_ERR_ARG` for `KBD_NO_LAMP`, a column above 9 or NULL.

```c
unsigned kbd_key_number(unsigned row, unsigned col);
int kbd_key_pos(unsigned key, unsigned *row, unsigned *col);
int kbd_event_decode(uint8_t byte, unsigned *key, int *down);
```

`kbd_key_number()` returns the key number, or 0 for a row above 7 or a column above 9. `kbd_key_pos()` is the way back. It returns `KBD_ERR_ARG` for a key outside 1 to 80, and either pointer may be NULL.

`kbd_event_decode()` returns 1 for a FIFO byte with a key number from 1 to 80, with the key and `down` 1 for a press or 0 for a release. It returns 0 for byte 0 and for every other key number, such as the GPIO events 97 to 114, and leaves the outputs alone.

