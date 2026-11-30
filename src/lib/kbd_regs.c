/* TCA8418 register plans and key numbers. Pure. */
#include <stddef.h>

#include <robco/kbd.h>

static void plan_add(kbd_plan_t *plan, uint8_t reg, uint8_t val)
{
    plan->reg[plan->count] = reg;
    plan->val[plan->count] = val;
    plan->count++;
}

/* Mask of the first `n` pins, starting at pin `first`, inside one register
 * of eight pins that starts at pin `base`. */
static uint8_t span(unsigned first, unsigned n, unsigned base)
{
    unsigned i;
    unsigned m = 0;

    for (i = first; i < first + n; i++) {
        if (i >= base && i < base + KBD_PINS_PER_REG) {
            m |= 1u << (i - base);
        }
    }
    return (uint8_t)m;
}

/* The GPIO_DAT_OUT and GPIO_DIR registers and bit of a column pin, or 0
 * for each when `col` is above 9. */
static void lamp_reg(unsigned col, uint8_t *dat, uint8_t *dir, uint8_t *bit)
{
    if (col >= KBD_COLS) {
        /* No lamp: no register and no bit. */
        *dat = 0;
        *dir = 0;
        *bit = 0;
    } else if (col < KBD_PINS_PER_REG) {
        *dat = KBD_REG_GPIO_DAT_OUT2;
        *dir = KBD_REG_GPIO_DIR2;
        *bit = (uint8_t)(1u << col);
    } else {
        *dat = KBD_REG_GPIO_DAT_OUT3;
        *dir = KBD_REG_GPIO_DIR3;
        *bit = (uint8_t)(1u << (col - KBD_PINS_PER_REG));
    }
}

int kbd_plan_attach(unsigned rows, unsigned cols, unsigned lamp_col, kbd_plan_t *plan)
{
    uint8_t dat;
    uint8_t dir;
    uint8_t bit;

    if (plan == NULL || rows < 1 || rows > KBD_ROWS || cols < 1 || cols > KBD_COLS) {
        return KBD_ERR_ARG;
    }
    if (lamp_col != KBD_NO_LAMP && (lamp_col < cols || lamp_col >= KBD_COLS)) {
        return KBD_ERR_ARG;
    }
    plan->count = 0;
    plan_add(plan, KBD_REG_CFG,
             (uint8_t)(KBD_CFG_KE_IEN | KBD_CFG_OVR_FLOW_IEN | KBD_CFG_OVR_FLOW_M));
    plan_add(plan, KBD_REG_KP_GPIO1, span(0, rows, 0));
    plan_add(plan, KBD_REG_KP_GPIO2, span(0, cols, 0));
    plan_add(plan, KBD_REG_KP_GPIO3, span(0, cols, KBD_PINS_PER_REG));
    plan_add(plan, KBD_REG_GPI_EM1, 0);
    plan_add(plan, KBD_REG_GPI_EM2, 0);
    plan_add(plan, KBD_REG_GPI_EM3, 0);
    /* Debounce on and pull-ups on for every pin, whatever was there. */
    plan_add(plan, KBD_REG_DEBOUNCE_DIS1, 0);
    plan_add(plan, KBD_REG_DEBOUNCE_DIS2, 0);
    plan_add(plan, KBD_REG_DEBOUNCE_DIS3, 0);
    plan_add(plan, KBD_REG_GPIO_PULL1, 0);
    plan_add(plan, KBD_REG_GPIO_PULL2, 0);
    plan_add(plan, KBD_REG_GPIO_PULL3, 0);
    /* Full values: every pin but this lamp is an input, whatever an
     * earlier attach or boot stage left. Level before direction, so the
     * lamp never drives low by accident. */
    lamp_reg(lamp_col, &dat, &dir, &bit);
    if (lamp_col != KBD_NO_LAMP) {
        plan_add(plan, dat, bit);
    }
    plan_add(plan, KBD_REG_GPIO_DIR1, 0);
    plan_add(plan, KBD_REG_GPIO_DIR2, dir == KBD_REG_GPIO_DIR2 ? bit : 0);
    plan_add(plan, KBD_REG_GPIO_DIR3, dir == KBD_REG_GPIO_DIR3 ? bit : 0);
    return 0;
}

int kbd_plan_lamp(unsigned lamp_col, int on, kbd_plan_t *plan)
{
    uint8_t dat;
    uint8_t dir;
    uint8_t bit;

    if (plan == NULL || lamp_col >= KBD_COLS) {
        return KBD_ERR_ARG;
    }
    lamp_reg(lamp_col, &dat, &dir, &bit);
    plan->count = 0;
    /* The lamp is lit by a low pin. */
    plan_add(plan, dat, on ? 0 : bit);
    return 0;
}

unsigned kbd_key_number(unsigned row, unsigned col)
{
    if (row >= KBD_ROWS || col >= KBD_COLS) {
        return 0;
    }
    return row * KBD_COLS + col + 1;
}

int kbd_key_pos(unsigned key, unsigned *row, unsigned *col)
{
    if (key < 1 || key > KBD_KEYS) {
        return KBD_ERR_ARG;
    }
    if (row != NULL) {
        *row = (key - 1) / KBD_COLS;
    }
    if (col != NULL) {
        *col = (key - 1) % KBD_COLS;
    }
    return 0;
}

int kbd_event_decode(uint8_t byte, unsigned *key, int *down)
{
    unsigned k = byte & KBD_EVENT_KEY;

    if (k < 1 || k > KBD_KEYS) {
        return 0;
    }
    if (key != NULL) {
        *key = k;
    }
    if (down != NULL) {
        *down = (byte & KBD_EVENT_PRESS) ? 1 : 0;
    }
    return 1;
}
