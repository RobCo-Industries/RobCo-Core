/*
 * Test-only model of a TCA8418 keypad scanner, written from data sheet
 * SCPS215G and not from the driver. Include it once: it defines
 * i2c_write() and i2c_write_read(), so the test that includes it has its
 * bus.
 *
 * What it models: the registers 0x01 to 0x2E, all 0 at power-on; no
 * acknowledge for another address and for the reserved registers 0x00 and
 * 0x2F; the matrix pins of KP_GPIO1 to 3; a 10-event FIFO read through
 * KEY_EVENT_A, with its count in KEY_LCK_EC; K_INT, which a write of 1
 * clears only while the FIFO is empty; the overflow, which pushes out the
 * oldest event and sets OVR_FLOW_INT only with both CFG bits 3 and 5 set;
 * the false CAD_INT when keys 1 and 11, or 1 and 21, go down together; the
 * level of a column pin that is a GPIO output. After every register
 * write it records, for each pin, whether the pin was ever driven low as
 * an output, and whether it stayed an output across a write and changed
 * level. model_clear_log() clears that record.
 *
 * Test hooks: `model.absent` makes every transfer fail with no
 * acknowledge, `fail_at` fails one transfer by number with `fail_rc`, a
 * stuck register reads back one value whatever was written, and
 * `rereport` makes a write to KP_GPIO1 to 3 queue a press again for each
 * key that is down and in the matrix. The press enters the FIFO when the
 * test calls model_settle(), as a key scan does after its debounce time.
 * The data sheet does not say whether the chip does that, so the model
 * has both forms. `on_read`, when set, runs after every read of
 * KEY_EVENT_A with the count of those reads in `reads`, so a test can add
 * events, or overflow the FIFO again, in the middle of a drain.
 */
#ifndef TCA8418_MODEL_H
#define TCA8418_MODEL_H

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include <robco/i2c.h>

#include "rc_test.h"

#define MODEL_ADDR      0x34u
#define MODEL_REGS      0x30u   /* 0x00 to 0x2F */
#define MODEL_REG_LAST  0x2fu
#define MODEL_FIFO      10u
#define MODEL_KEYS      80u
#define MODEL_LOG       256u

/* The data sheet's register addresses and bits, kept apart from kbd.h. */
#define M_CFG           0x01u
#define M_INT_STAT      0x02u
#define M_KEY_LCK_EC    0x03u
#define M_KEY_EVENT_A   0x04u
#define M_DAT_OUT1      0x17u
#define M_DAT_OUT2      0x18u
#define M_DAT_OUT3      0x19u
#define M_KP_GPIO1      0x1du
#define M_KP_GPIO2      0x1eu
#define M_KP_GPIO3      0x1fu
#define M_DIR1          0x23u
#define M_DIR2          0x24u
#define M_DIR3          0x25u
#define M_CFG_OVR_IEN   0x08u
#define M_CFG_OVR_M     0x20u
#define M_INT_K         0x01u
#define M_INT_OVR       0x08u
#define M_INT_CAD       0x10u

typedef struct {
    int write;          /* 1 for a register write, 0 for a read */
    uint8_t reg;
    uint8_t val;        /* written, or read back */
} model_xfer_t;

typedef struct {
    uint8_t regs[MODEL_REGS];
    uint8_t fifo[MODEL_FIFO];
    unsigned fifo_n;
    uint8_t down[MODEL_KEYS + 1];
    int absent;
    uint8_t stuck_reg;  /* 0 for none */
    uint8_t stuck_val;
    int rereport;
    uint8_t pending[MODEL_KEYS + 1];   /* re-reported presses not yet scanned */
    unsigned xfers;     /* transfers seen, failed ones included */
    unsigned fail_at;   /* 1-based transfer number to fail, 0 for none */
    int fail_rc;
    unsigned reads;     /* reads of KEY_EVENT_A */
    void (*on_read)(unsigned reads);
    model_xfer_t log[MODEL_LOG];
    unsigned nlog;
    /* Per pin group, ROW, COL0 to 7, COL8 and 9: pins ever driven low
     * as an output, and pins that stayed an output across one write and
     * changed level. */
    uint8_t drove_low[3];
    uint8_t flipped[3];
} tca8418_model_t;

static tca8418_model_t model;

static inline void model_clear_log(void)
{
    model.nlog = 0;
    model.xfers = 0;
    memset(model.drove_low, 0, sizeof(model.drove_low));
    memset(model.flipped, 0, sizeof(model.flipped));
}

static inline void model_power_on(void)
{
    memset(&model, 0, sizeof(model));
    model.fail_rc = I2C_ERR_TIMEOUT;
}

static inline int model_in_matrix(unsigned key)
{
    unsigned row = (key - 1) / 10u;
    unsigned col = (key - 1) % 10u;
    int col_on = col < 8 ? (model.regs[M_KP_GPIO2] >> col) & 1
                         : (model.regs[M_KP_GPIO3] >> (col - 8)) & 1;

    return ((model.regs[M_KP_GPIO1] >> row) & 1) && col_on;
}

static inline void model_push(uint8_t byte)
{
    uint8_t cfg = model.regs[M_CFG];

    if (model.fifo_n == MODEL_FIFO) {
        if ((cfg & (M_CFG_OVR_IEN | M_CFG_OVR_M)) != (M_CFG_OVR_IEN | M_CFG_OVR_M)) {
            return;     /* the new event is lost */
        }
        memmove(&model.fifo[0], &model.fifo[1], MODEL_FIFO - 1);
        model.fifo_n--;
        model.regs[M_INT_STAT] |= M_INT_OVR;
    }
    model.fifo[model.fifo_n++] = byte;
    model.regs[M_INT_STAT] |= M_INT_K;
}

/* Puts any byte into the FIFO, such as a GPIO event. */
static inline void model_raw(uint8_t byte)
{
    model_push(byte);
}

static inline int model_cad_pair(unsigned a, unsigned b)
{
    return (a == 1 && (b == 11 || b == 21)) || (b == 1 && (a == 11 || a == 21));
}

/* Key 1 to 80 goes down (1) or up (0). */
static inline void model_key(unsigned key, int down)
{
    unsigned k;

    if (key < 1 || key > MODEL_KEYS) {
        RC_FAIL("model_key: bad key %u", key);
        return;
    }
    if (model.down[key] == (down ? 1 : 0)) {
        return;
    }
    model.down[key] = (uint8_t)(down ? 1 : 0);
    if (!model_in_matrix(key)) {
        return;
    }
    if (down) {
        for (k = 1; k <= MODEL_KEYS; k++) {
            if (k != key && model.down[k] && model_in_matrix(k) && model_cad_pair(key, k)) {
                model.regs[M_INT_STAT] |= M_INT_CAD;
            }
        }
    }
    model_push((uint8_t)(key | (down ? 0x80u : 0u)));
}

/* Level of column pin `col` when it is a GPIO output, else -1. */
static inline int model_lamp_pin(unsigned col)
{
    uint8_t dat = col < 8 ? model.regs[M_DAT_OUT2] : model.regs[M_DAT_OUT3];
    uint8_t dir = col < 8 ? model.regs[M_DIR2] : model.regs[M_DIR3];
    unsigned bit = col < 8 ? col : col - 8;

    if (col >= 10 || !((dir >> bit) & 1)) {
        return -1;
    }
    return (dat >> bit) & 1;
}

static inline int model_fail_now(void)
{
    model.xfers++;
    if (model.fail_at != 0 && model.xfers == model.fail_at) {
        return 1;
    }
    return 0;
}

static inline void model_log(int write, uint8_t reg, uint8_t val)
{
    if (model.nlog < MODEL_LOG) {
        model.log[model.nlog].write = write;
        model.log[model.nlog].reg = reg;
        model.log[model.nlog].val = val;
        model.nlog++;
    }
}

static inline uint8_t model_read_reg(uint8_t reg)
{
    uint8_t v;

    if (model.stuck_reg != 0 && reg == model.stuck_reg) {
        return model.stuck_val;
    }
    if (reg == M_KEY_EVENT_A) {
        v = 0;
        if (model.fifo_n != 0) {
            v = model.fifo[0];
            memmove(&model.fifo[0], &model.fifo[1], MODEL_FIFO - 1);
            model.fifo_n--;
        }
        model.reads++;
        if (model.on_read) {
            model.on_read(model.reads);
        }
        return v;
    }
    if (reg == M_KEY_LCK_EC) {
        return (uint8_t)((model.regs[reg] & 0xf0u) | model.fifo_n);
    }
    return model.regs[reg];
}

static inline void model_write_reg(uint8_t reg, uint8_t val)
{
    unsigned k;

    if (reg == M_INT_STAT) {
        uint8_t clr = val;

        if (model.fifo_n != 0) {
            clr = (uint8_t)(clr & ~M_INT_K);
        }
        model.regs[reg] = (uint8_t)(model.regs[reg] & ~clr);
        return;
    }
    {
        unsigned g;
        uint8_t dir0[3];
        uint8_t dat0[3];

        for (g = 0; g < 3; g++) {
            dir0[g] = model.regs[M_DIR1 + g];
            dat0[g] = model.regs[M_DAT_OUT1 + g];
        }
        model.regs[reg] = val;
        for (g = 0; g < 3; g++) {
            uint8_t dir = model.regs[M_DIR1 + g];
            uint8_t dat = model.regs[M_DAT_OUT1 + g];

            model.drove_low[g] |= (uint8_t)(dir & ~dat);
            model.flipped[g] |= (uint8_t)(dir0[g] & dir & (dat0[g] ^ dat));
        }
    }
    if (model.rereport && reg >= M_KP_GPIO1 && reg <= M_KP_GPIO3) {
        for (k = 1; k <= MODEL_KEYS; k++) {
            if (model.down[k] && model_in_matrix(k)) {
                model.pending[k] = 1;
            }
        }
    }
}

/*
 * The debounce time passes: re-reported presses enter the FIFO, in key
 * order, for keys still down and in the matrix.
 */
static inline void model_settle(void)
{
    unsigned k;

    for (k = 1; k <= MODEL_KEYS; k++) {
        if (model.pending[k] && model.down[k] && model_in_matrix(k)) {
            model_push((uint8_t)(k | 0x80u));
        }
        model.pending[k] = 0;
    }
}

int i2c_write(uint8_t addr, const void *buf, size_t len)
{
    const uint8_t *b = buf;

    if (model_fail_now()) {
        return model.fail_rc;
    }
    if (model.absent || addr != MODEL_ADDR) {
        return I2C_ERR_NACK;
    }
    if (len != 2) {
        RC_FAIL("model: write of %zu bytes", len);
        return I2C_ERR_ARG;
    }
    if (b[0] > MODEL_REG_LAST) {
        RC_FAIL("model: write to register 0x%02x", b[0]);
        return I2C_ERR_ARG;
    }
    if (b[0] == 0 || b[0] == MODEL_REG_LAST) {
        return I2C_ERR_NACK;
    }
    model_log(1, b[0], b[1]);
    model_write_reg(b[0], b[1]);
    return 0;
}

int i2c_write_read(uint8_t addr, const void *wbuf, size_t wlen, void *rbuf, size_t rlen)
{
    const uint8_t *w = wbuf;
    uint8_t *r = rbuf;

    if (model_fail_now()) {
        return model.fail_rc;
    }
    if (model.absent || addr != MODEL_ADDR) {
        return I2C_ERR_NACK;
    }
    if (wlen != 1 || rlen != 1) {
        RC_FAIL("model: read of %zu in, %zu out", wlen, rlen);
        return I2C_ERR_ARG;
    }
    if (w[0] > MODEL_REG_LAST) {
        RC_FAIL("model: read of register 0x%02x", w[0]);
        return I2C_ERR_ARG;
    }
    if (w[0] == 0 || w[0] == MODEL_REG_LAST) {
        return I2C_ERR_NACK;
    }
    r[0] = model_read_reg(w[0]);
    model_log(0, w[0], r[0]);
    return 0;
}

#endif
