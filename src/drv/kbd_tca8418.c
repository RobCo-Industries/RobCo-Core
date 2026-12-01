/* TCA8418 keypad scanner. The register plans are in src/lib/kbd_regs.c. */
#include <stddef.h>

#include <robco/i2c.h>
#include <robco/kbd.h>

static uint8_t kbd_attached;
static uint8_t kbd_lamp_col = KBD_NO_LAMP;

/* Every register read of the driver goes through here. */
static int kbd_reg_read(uint8_t reg, uint8_t *val)
{
    return i2c_write_read(KBD_ADDR, &reg, 1, val, 1);
}

/* Every register write of the driver goes through here. */
static int kbd_reg_write(uint8_t reg, uint8_t val)
{
    uint8_t buf[2];

    buf[0] = reg;
    buf[1] = val;
    return i2c_write(KBD_ADDR, buf, sizeof(buf));
}

static int kbd_run(const kbd_plan_t *plan)
{
    unsigned i;

    for (i = 0; i < plan->count; i++) {
        if (kbd_reg_write(plan->reg[i], plan->val[i]) < 0) {
            return KBD_ERR_BUS;
        }
    }
    return 0;
}

int kbd_attach(unsigned rows, unsigned cols, unsigned lamp_col)
{
    kbd_plan_t plan;
    uint8_t val;
    unsigned i;
    int rc;

    kbd_attached = 0;
    kbd_lamp_col = KBD_NO_LAMP;
    if (kbd_plan_attach(rows, cols, lamp_col, &plan) < 0) {
        return KBD_ERR_ARG;
    }
    /* The probe: one read of CFG. */
    rc = kbd_reg_read(KBD_REG_CFG, &val);
    if (rc == I2C_ERR_NACK) {
        return KBD_ERR_ABSENT;
    }
    if (rc < 0) {
        return KBD_ERR_BUS;
    }
    rc = kbd_run(&plan);
    if (rc < 0) {
        return rc;
    }
    for (i = 0; i < plan.count; i++) {
        unsigned j;
        int later = 0;

        /* A register written again later keeps the later value. */
        for (j = i + 1; j < plan.count; j++) {
            if (plan.reg[j] == plan.reg[i]) {
                later = 1;
            }
        }
        if (later) {
            continue;
        }
        if (kbd_reg_read(plan.reg[i], &val) < 0) {
            return KBD_ERR_BUS;
        }
        if (val != plan.val[i]) {
            return KBD_ERR_ID;
        }
    }
    /* Empty the FIFO, then clear every flag. */
    for (i = 0; i < KBD_FIFO + 1; i++) {
        if (kbd_reg_read(KBD_REG_KEY_EVENT_A, &val) < 0) {
            return KBD_ERR_BUS;
        }
        if (val == KBD_EVENT_NONE) {
            break;
        }
    }
    if (kbd_reg_write(KBD_REG_INT_STAT, KBD_INT_ALL) < 0) {
        return KBD_ERR_BUS;
    }
    kbd_lamp_col = (uint8_t)lamp_col;
    kbd_attached = 1;
    return 0;
}

int kbd_detach(void)
{
    if (!kbd_attached) {
        return KBD_ERR_DETACHED;
    }
    kbd_attached = 0;
    kbd_lamp_col = KBD_NO_LAMP;
    return 0;
}

int kbd_present(void)
{
    return kbd_attached;
}

int kbd_status(uint8_t *flags)
{
    if (!kbd_attached) {
        return KBD_ERR_DETACHED;
    }
    if (flags == NULL) {
        return KBD_ERR_ARG;
    }
    return kbd_reg_read(KBD_REG_INT_STAT, flags) < 0 ? KBD_ERR_BUS : 0;
}

int kbd_next(unsigned *key, int *down)
{
    uint8_t byte;
    unsigned i;

    if (!kbd_attached) {
        return KBD_ERR_DETACHED;
    }
    if (key == NULL || down == NULL) {
        return KBD_ERR_ARG;
    }
    for (i = 0; i < KBD_FIFO; i++) {
        if (kbd_reg_read(KBD_REG_KEY_EVENT_A, &byte) < 0) {
            return KBD_ERR_BUS;
        }
        if (byte == KBD_EVENT_NONE) {
            return 0;
        }
        if (kbd_event_decode(byte, key, down)) {
            return 1;
        }
        /* Not a matrix key: drop it and read again. */
    }
    return 0;
}

int kbd_clear(uint8_t flags)
{
    if (!kbd_attached) {
        return KBD_ERR_DETACHED;
    }
    return kbd_reg_write(KBD_REG_INT_STAT, (uint8_t)(flags & KBD_INT_ALL)) < 0 ? KBD_ERR_BUS : 0;
}

int kbd_lamp(int on)
{
    kbd_plan_t plan;

    if (!kbd_attached) {
        return KBD_ERR_DETACHED;
    }
    if (kbd_plan_lamp(kbd_lamp_col, on, &plan) < 0) {
        return KBD_ERR_ARG;
    }
    return kbd_run(&plan);
}

const char *kbd_strerror(int code)
{
    switch (code) {
    case 0:                     return "ok";
    case KBD_ERR_ARG:           return "bad argument";
    case KBD_ERR_ABSENT:        return "no keypad scanner";
    case KBD_ERR_BUS:           return "I2C bus error";
    case KBD_ERR_ID:            return "register did not read back";
    case KBD_ERR_DETACHED:      return "not attached";
    default:                    return "unknown error";
    }
}
