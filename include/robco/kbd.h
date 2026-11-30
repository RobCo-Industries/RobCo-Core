#ifndef ROBCO_KBD_H
#define ROBCO_KBD_H

#include <stdint.h>

/*
 * TI TCA8418 keypad scanner, through i2c.h. Needs i2c_init(). The chip
 * scans a key matrix of up to 8 rows and 10 columns, debounces it and
 * keeps up to 10 key events in a FIFO. One chip, at the fixed address
 * KBD_ADDR. The driver runs in main context only and polls the chip.
 *
 * One column pin outside the matrix can drive a lamp: an output that
 * rests high and lights the lamp when low.
 *
 * Not done: the chip's interrupt output, the key lock, GPIO events.
 */

#define KBD_ADDR            0x34u
#define KBD_ROWS            8u
#define KBD_COLS            10u
#define KBD_KEYS            80u     /* key n = row * 10 + col + 1 */
#define KBD_FIFO            10u
#define KBD_NO_LAMP         0xffu

/* Registers, from data sheet SCPS215G. */
#define KBD_REG_CFG         0x01u
#define KBD_REG_INT_STAT    0x02u
#define KBD_REG_KEY_LCK_EC  0x03u
#define KBD_REG_KEY_EVENT_A 0x04u
#define KBD_REG_GPIO_DAT_OUT1 0x17u
#define KBD_REG_GPIO_DAT_OUT2 0x18u
#define KBD_REG_GPIO_DAT_OUT3 0x19u
#define KBD_REG_KP_GPIO1    0x1du
#define KBD_REG_KP_GPIO2    0x1eu
#define KBD_REG_KP_GPIO3    0x1fu
#define KBD_REG_GPI_EM1     0x20u
#define KBD_REG_GPI_EM2     0x21u
#define KBD_REG_GPI_EM3     0x22u
#define KBD_REG_GPIO_DIR1   0x23u
#define KBD_REG_GPIO_DIR2   0x24u
#define KBD_REG_GPIO_DIR3   0x25u
#define KBD_REG_DEBOUNCE_DIS1 0x29u
#define KBD_REG_DEBOUNCE_DIS2 0x2au
#define KBD_REG_DEBOUNCE_DIS3 0x2bu
#define KBD_REG_GPIO_PULL1  0x2cu
#define KBD_REG_GPIO_PULL2  0x2du
#define KBD_REG_GPIO_PULL3  0x2eu

/* Bits of CFG. Bit 7, auto-increment, stays 0. */
#define KBD_CFG_KE_IEN       0x01u
#define KBD_CFG_OVR_FLOW_IEN 0x08u
#define KBD_CFG_OVR_FLOW_M   0x20u

/* Bits of INT_STAT. Writing a 1 clears a bit. */
#define KBD_INT_K           0x01u
#define KBD_INT_GPI         0x02u
#define KBD_INT_K_LCK       0x04u
#define KBD_INT_OVR_FLOW    0x08u
#define KBD_INT_CAD         0x10u
#define KBD_INT_ALL         0x1fu

/* A FIFO byte: bit 7 is 1 for a press, bits 6 to 0 the key number.
 * KBD_EVENT_NONE means the FIFO is empty. */
#define KBD_EVENT_PRESS     0x80u
#define KBD_EVENT_KEY       0x7fu
#define KBD_EVENT_NONE      0x00u

/* Bits 3 to 0 of KEY_LCK_EC: the count of events in the FIFO. */
#define KBD_LCK_EC_COUNT    0x0fu

/* Pins per register of each group: register 1 holds ROW0 to ROW7,
 * register 2 COL0 to COL7, register 3 COL8 and COL9. */
#define KBD_PINS_PER_REG    8u

#define KBD_ERR_ARG         (-40)
#define KBD_ERR_ABSENT      (-41)   /* nothing acknowledged the probe */
#define KBD_ERR_BUS         (-42)   /* any other I2C failure, including no i2c_init() */
#define KBD_ERR_ID          (-43)   /* a register did not read back as written */
#define KBD_ERR_DETACHED    (-44)   /* kbd_attach() has not succeeded */

/* Register writes to do, in order. A register can appear twice: the
 * later write is the value it keeps. */
#define KBD_PLAN_MAX        18u
typedef struct {
    unsigned count;
    uint8_t reg[KBD_PLAN_MAX];
    uint8_t val[KBD_PLAN_MAX];
} kbd_plan_t;

/* ---- Pure helpers, src/lib/kbd_regs.c ---- */

/*
 * Plan for kbd_attach(): ROW0 to ROW<rows-1> and COL0 to COL<cols-1> in
 * the matrix, and `lamp_col`, a column from `cols` to 9, as an output that
 * rests high, or KBD_NO_LAMP. Turns debounce and pull-ups on for every pin
 * and writes 0 to all three GPIO_DIR registers, so every pin is an input,
 * whatever the registers held before. With a lamp, it then writes the
 * lamp's GPIO_DAT_OUT with the lamp off and last the lamp's GPIO_DIR. No
 * pin is ever driven to a level it was not already driven to. 0 or
 * KBD_ERR_ARG.
 */
int kbd_plan_attach(unsigned rows, unsigned cols, unsigned lamp_col, kbd_plan_t *plan);

/* Plan for kbd_lamp(): one write. A lit lamp is a low pin. 0 or KBD_ERR_ARG. */
int kbd_plan_lamp(unsigned lamp_col, int on, kbd_plan_t *plan);

/* Key number 1 to 80, or 0 for a row above 7 or a column above 9. */
unsigned kbd_key_number(unsigned row, unsigned col);

/* Row and column of a key 1 to 80. Either pointer may be NULL. 0 or KBD_ERR_ARG. */
int kbd_key_pos(unsigned key, unsigned *row, unsigned *col);

/* 1 with the key and `down` for a matrix key event, else 0 with the
 * outputs left alone. */
int kbd_event_decode(uint8_t byte, unsigned *key, int *down);

/* ---- The driver, src/drv/kbd_tca8418.c ---- */

/*
 * Probes the chip with a read of CFG, writes the whole plan, reads each
 * planned register back once, against its last planned value, empties the FIFO and clears INT_STAT. A call
 * while attached starts over. On an error the chip is not attached.
 */
int kbd_attach(unsigned rows, unsigned cols, unsigned lamp_col);

/* Forgets the chip and writes nothing. 0 or KBD_ERR_DETACHED. */
int kbd_detach(void);

/* 1 while attached, else 0. */
int kbd_present(void);

/* Reads INT_STAT into `flags`. */
int kbd_status(uint8_t *flags);

/* 1 with the next matrix key event, 0 when the FIFO is empty. */
int kbd_next(unsigned *key, int *down);

/* Writes `flags & KBD_INT_ALL` to INT_STAT. */
int kbd_clear(uint8_t flags);

/* Lights the lamp (on 1) or puts it out (on 0). KBD_ERR_ARG without a lamp. */
int kbd_lamp(int on);

/* Short text for a KBD_ERR_* code. */
const char *kbd_strerror(int code);

#endif
