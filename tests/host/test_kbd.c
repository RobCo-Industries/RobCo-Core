/* TCA8418 driver against a model of the chip. */
#include <stdint.h>

#include <robco/i2c.h>
#include <robco/kbd.h>

#include "rc_test.h"
#include "tca8418_model.h"

#include "../../src/drv/kbd_tca8418.c"

#define ROWS 8u
#define COLS 9u
#define LAMP 9u

static void reset(void)
{
    model_power_on();
    kbd_attached = 0;
    kbd_lamp_col = KBD_NO_LAMP;
}

static int attach(void)
{
    return kbd_attach(ROWS, COLS, LAMP);
}

/* Checks that the writes of the log are the plan, then one INT_STAT clear. */
static void check_plan_written(void)
{
    kbd_plan_t plan;
    unsigned i;
    unsigned n = 0;

    CHECK_EQ(kbd_plan_attach(ROWS, COLS, LAMP, &plan), 0);
    for (i = 0; i < model.nlog; i++) {
        if (!model.log[i].write) {
            continue;
        }
        if (n < plan.count) {
            CHECK_EQ(model.log[i].reg, plan.reg[n]);
            CHECK_EQ(model.log[i].val, plan.val[n]);
        } else if (n == plan.count) {
            CHECK_EQ(model.log[i].reg, KBD_REG_INT_STAT);
            CHECK_EQ(model.log[i].val, 0x1f);
        }
        n++;
    }
    CHECK_EQ(n, plan.count + 1);
}

static void check_next(unsigned key, int down)
{
    unsigned k = 0;
    int d = -1;

    CHECK_EQ(kbd_next(&k, &d), 1);
    CHECK_EQ(k, key);
    CHECK_EQ(d, down);
}

static void check_empty(void)
{
    unsigned k = 0;
    int d = -1;

    CHECK_EQ(kbd_next(&k, &d), 0);
}

static uint8_t status(void)
{
    uint8_t f = 0xee;

    CHECK_EQ(kbd_status(&f), 0);
    return f;
}

TEST(attach_absent_costs_one_transfer)
{
    reset();
    model.absent = 1;
    CHECK_EQ(attach(), KBD_ERR_ABSENT);
    CHECK_EQ(model.xfers, 1);
    CHECK(!kbd_present());
}

TEST(attach_writes_the_plan_and_nothing_else)
{
    kbd_plan_t plan;
    unsigned i;

    reset();
    CHECK_EQ(attach(), 0);
    check_plan_written();
    CHECK_EQ(kbd_plan_attach(ROWS, COLS, LAMP, &plan), 0);
    for (i = 0; i < plan.count; i++) {
        if (!(i + 1 < plan.count && plan.reg[plan.count - 1] == plan.reg[i])) {
            CHECK_EQ(model.regs[plan.reg[i]], plan.val[i]);
        }
    }
    CHECK_EQ(model.regs[0x01], 0x29);
    CHECK_EQ(model.regs[0x1d], 0xff);
    CHECK_EQ(model.regs[0x1e], 0xff);
    CHECK_EQ(model.regs[0x1f], 0x01);
    CHECK_EQ(model.regs[0x20], 0);
    CHECK_EQ(model.regs[0x21], 0);
    CHECK_EQ(model.regs[0x22], 0);
    CHECK_EQ(model.regs[0x29], 0);
    CHECK_EQ(model.regs[0x2a], 0);
    CHECK_EQ(model.regs[0x2b], 0);
    CHECK_EQ(model.regs[0x2c], 0);
    CHECK_EQ(model.regs[0x2d], 0);
    CHECK_EQ(model.regs[0x2e], 0);
    CHECK_EQ(model.regs[0x19], 0x02);
    CHECK_EQ(model.regs[0x23], 0);
    CHECK_EQ(model.regs[0x24], 0);
    CHECK_EQ(model.regs[0x25], 0x02);
    CHECK(kbd_present());
}

TEST(attach_survives_a_bus_error_at_every_transfer)
{
    unsigned n;
    unsigned i;

    reset();
    CHECK_EQ(attach(), 0);
    n = model.xfers;
    CHECK_EQ(n, 38);
    for (i = 1; i <= n; i++) {
        reset();
        model.fail_at = i;
        if (attach() != KBD_ERR_BUS) {
            RC_FAIL("transfer %u: not KBD_ERR_BUS", i);
        }
        CHECK(!kbd_present());
    }
    reset();
    CHECK_EQ(attach(), 0);
    CHECK(kbd_present());
}

TEST(attach_lets_go_of_another_chip)
{
    reset();
    model.stuck_reg = KBD_REG_KP_GPIO2;
    model.stuck_val = 0x00;
    CHECK_EQ(attach(), KBD_ERR_ID);
    CHECK(!kbd_present());
}

TEST(attach_empties_the_fifo)
{
    reset();
    CHECK_EQ(attach(), 0);
    model_key(1, 1);
    model_key(11, 1);
    model_key(1, 0);
    model_key(11, 0);
    CHECK_EQ(model_read_reg(KBD_REG_KEY_LCK_EC) & KBD_LCK_EC_COUNT, 4);
    CHECK(model.regs[KBD_REG_INT_STAT] & KBD_INT_CAD);
    CHECK_EQ(attach(), 0);
    CHECK_EQ(model_read_reg(KBD_REG_KEY_LCK_EC) & KBD_LCK_EC_COUNT, 0);
    CHECK_EQ(model.regs[KBD_REG_INT_STAT], 0);
    check_empty();
}

TEST(events_come_out_in_order)
{
    reset();
    CHECK_EQ(attach(), 0);
    model_key(1, 1);
    model_key(32, 1);
    model_key(1, 0);
    model_key(32, 0);
    model_key(23, 1);
    model_key(45, 1);
    model_key(23, 0);
    model_key(41, 1);
    model_key(45, 0);
    model_key(41, 0);
    CHECK_EQ(model.fifo_n, 10);
    check_next(1, 1);
    check_next(32, 1);
    check_next(1, 0);
    check_next(32, 0);
    check_next(23, 1);
    check_next(45, 1);
    check_next(23, 0);
    check_next(41, 1);
    check_next(45, 0);
    check_next(41, 0);
    check_empty();
}

TEST(overflow_sets_its_flag)
{
    unsigned k;

    reset();
    CHECK_EQ(attach(), 0);
    for (k = 2; k <= 6; k++) {
        model_key(k, 1);
        model_key(k, 0);
    }
    CHECK(!(status() & KBD_INT_OVR_FLOW));
    model_key(7, 1);
    CHECK(status() & KBD_INT_OVR_FLOW);
    check_next(2, 0);
    for (k = 3; k <= 6; k++) {
        check_next(k, 1);
        check_next(k, 0);
    }
    check_next(7, 1);
    check_empty();
}

TEST(the_false_cad_flag_changes_nothing)
{
    reset();
    CHECK_EQ(attach(), 0);
    model_key(1, 1);
    model_key(11, 1);
    CHECK(status() & KBD_INT_CAD);
    check_next(1, 1);
    check_next(11, 1);
    CHECK_EQ(kbd_clear(KBD_INT_CAD), 0);
    CHECK(!(status() & KBD_INT_CAD));
}

TEST(clear_keeps_k_int_while_events_wait)
{
    reset();
    CHECK_EQ(attach(), 0);
    model_key(5, 1);
    CHECK_EQ(kbd_clear(KBD_INT_K), 0);
    CHECK(status() & KBD_INT_K);
    check_next(5, 1);
    CHECK_EQ(kbd_clear(KBD_INT_K), 0);
    CHECK(!(status() & KBD_INT_K));
}

TEST(a_gpio_event_byte_is_dropped)
{
    reset();
    CHECK_EQ(attach(), 0);
    model_raw(0xe1);
    model_key(5, 1);
    check_next(5, 1);
    check_empty();
}

TEST(lamp_writes_one_register)
{
    reset();
    CHECK_EQ(attach(), 0);
    CHECK_EQ(model_lamp_pin(LAMP), 1);
    model_clear_log();
    CHECK_EQ(kbd_lamp(1), 0);
    CHECK_EQ(model.xfers, 1);
    CHECK_EQ(model_lamp_pin(LAMP), 0);
    CHECK_EQ(kbd_lamp(0), 0);
    CHECK_EQ(model_lamp_pin(LAMP), 1);
    CHECK_EQ(kbd_attach(ROWS, COLS, KBD_NO_LAMP), 0);
    model_clear_log();
    CHECK_EQ(kbd_lamp(1), KBD_ERR_ARG);
    CHECK_EQ(model.xfers, 0);
}

TEST(calls_while_detached_touch_no_bus)
{
    uint8_t f;
    unsigned k;
    int d;

    reset();
    CHECK_EQ(kbd_status(&f), KBD_ERR_DETACHED);
    CHECK_EQ(kbd_next(&k, &d), KBD_ERR_DETACHED);
    CHECK_EQ(kbd_clear(KBD_INT_ALL), KBD_ERR_DETACHED);
    CHECK_EQ(kbd_lamp(1), KBD_ERR_DETACHED);
    CHECK_EQ(kbd_detach(), KBD_ERR_DETACHED);
    CHECK_EQ(model.xfers, 0);
    CHECK(!kbd_present());
    CHECK_EQ(attach(), 0);
    CHECK_EQ(kbd_detach(), 0);
    model_clear_log();
    CHECK_EQ(kbd_status(&f), KBD_ERR_DETACHED);
    CHECK_EQ(model.xfers, 0);
}

/* Checks that `lamp` is the only driven pin, high, or that none is. */
static void check_only_output(unsigned lamp)
{
    unsigned c;

    CHECK_EQ(model.regs[0x23], 0);
    for (c = 0; c < 10; c++) {
        if (c == lamp) {
            CHECK_EQ(model_lamp_pin(c), 1);
        } else if (model_lamp_pin(c) != -1) {
            RC_FAIL("column %u is still an output", c);
        }
    }
}

TEST(a_new_attach_without_a_lamp_lets_go_of_the_old_one)
{
    reset();
    CHECK_EQ(kbd_attach(8, 5, 6), 0);
    CHECK_EQ(kbd_lamp(1), 0);
    CHECK_EQ(model_lamp_pin(6), 0);
    CHECK_EQ(kbd_attach(8, 5, KBD_NO_LAMP), 0);
    check_only_output(KBD_NO_LAMP);
}

TEST(a_new_attach_moves_the_lamp_to_another_register)
{
    reset();
    CHECK_EQ(kbd_attach(8, 5, 6), 0);
    CHECK_EQ(kbd_lamp(1), 0);
    CHECK_EQ(kbd_attach(8, 5, 9), 0);
    check_only_output(9);
    CHECK_EQ(kbd_lamp(1), 0);
    CHECK_EQ(kbd_attach(8, 5, 6), 0);
    check_only_output(6);
}

TEST(attach_overwrites_what_an_earlier_stage_left)
{
    uint8_t r;

    reset();
    for (r = 0x17; r <= 0x19; r++) {
        model.regs[r] = 0x00;           /* every output low */
    }
    for (r = 0x23; r <= 0x25; r++) {
        model.regs[r] = 0xff;           /* every pin an output */
    }
    for (r = 0x29; r <= 0x2e; r++) {
        model.regs[r] = 0xff;           /* no debounce, no pull-up */
    }
    CHECK_EQ(attach(), 0);
    check_only_output(LAMP);
    for (r = 0x29; r <= 0x2e; r++) {
        CHECK_EQ(model.regs[r], 0);
    }
}

/* Checks that no pin was driven low, or changed level as an output,
 * since model_clear_log(). */
static void check_no_pulse(void)
{
    unsigned g;

    for (g = 0; g < 3; g++) {
        CHECK_EQ(model.drove_low[g], 0);
        CHECK_EQ(model.flipped[g], 0);
    }
}

TEST(attach_never_pulses_a_high_output_low)
{
    reset();
    model.regs[0x19] = 0x01;            /* COL8 a high output */
    model.regs[0x25] = 0x01;
    model_clear_log();
    CHECK_EQ(kbd_attach(8, 8, 9), 0);
    check_no_pulse();
    check_only_output(9);
}

TEST(attach_never_pulses_a_high_output_in_any_register)
{
    static const unsigned lamps[2] = { 6, 9 };
    uint8_t r;
    unsigned g;
    unsigned l;

    for (l = 0; l < 2; l++) {
        for (g = 0; g < 3; g++) {
            reset();
            r = (uint8_t)g;
            model.regs[0x17 + r] = 0xff;    /* every pin of one register a high output */
            model.regs[0x23 + r] = 0xff;
            model_clear_log();
            CHECK_EQ(kbd_attach(8, 5, lamps[l]), 0);
            check_no_pulse();
            check_only_output(lamps[l]);
        }
    }
}

TEST(attach_puts_a_lit_lamp_out_through_an_input)
{
    reset();
    CHECK_EQ(kbd_attach(8, 5, 6), 0);
    CHECK_EQ(kbd_lamp(1), 0);
    CHECK_EQ(model_lamp_pin(6), 0);
    model_clear_log();
    CHECK_EQ(kbd_attach(8, 5, 6), 0);
    CHECK_EQ(model.flipped[1], 0);
    check_only_output(6);
}

static void second_attach(int rereport)
{
    reset();
    model.rereport = rereport;
    CHECK_EQ(attach(), 0);
    model_key(22, 1);
    check_next(22, 1);
    model_clear_log();
    CHECK_EQ(attach(), 0);
    check_plan_written();
    model_settle();
    if (rereport) {
        check_next(22, 1);
    }
    check_empty();
    model_key(22, 0);
    check_next(22, 0);
    check_empty();
}

TEST(a_second_attach_starts_over)
{
    second_attach(0);
    second_attach(1);
}

TEST(null_pointers_and_texts)
{
    unsigned k;
    int d;

    reset();
    CHECK_EQ(attach(), 0);
    model_clear_log();
    CHECK_EQ(kbd_status(rc_launder(NULL)), KBD_ERR_ARG);
    CHECK_EQ(kbd_next(rc_launder(NULL), &d), KBD_ERR_ARG);
    CHECK_EQ(kbd_next(&k, rc_launder(NULL)), KBD_ERR_ARG);
    CHECK_EQ(model.xfers, 0);
    CHECK_EQ(kbd_attach(0, 5, KBD_NO_LAMP), KBD_ERR_ARG);
    CHECK_EQ(model.xfers, 0);
    CHECK(!kbd_present());
    CHECK_STR(kbd_strerror(KBD_ERR_ABSENT), "no keypad scanner");
    CHECK_STR(kbd_strerror(-49), "unknown error");
}
