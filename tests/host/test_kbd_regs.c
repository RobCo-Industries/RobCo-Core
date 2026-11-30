/* TCA8418 register plans, key numbers and event bytes. */
#include <stdint.h>

#include <robco/kbd.h>

#include "rc_test.h"

/* The thirteen writes every attach plan starts with. */
static void check_head(const kbd_plan_t *p, uint8_t rows, uint8_t cols2, uint8_t cols3)
{
    static const uint8_t regs[13] = {
        0x01, 0x1d, 0x1e, 0x1f, 0x20, 0x21, 0x22,
        0x29, 0x2a, 0x2b, 0x2c, 0x2d, 0x2e,
    };
    unsigned i;

    for (i = 0; i < 13; i++) {
        CHECK_EQ(p->reg[i], regs[i]);
    }
    CHECK_EQ(p->val[0], 0x29);
    CHECK_EQ(p->val[1], rows);
    CHECK_EQ(p->val[2], cols2);
    CHECK_EQ(p->val[3], cols3);
    for (i = 4; i < 13; i++) {
        CHECK_EQ(p->val[i], 0);
    }
}

/* The three direction writes after the head: every pin an input. */
static void check_dirs(const kbd_plan_t *p)
{
    CHECK_EQ(p->reg[13], 0x23);
    CHECK_EQ(p->val[13], 0);
    CHECK_EQ(p->reg[14], 0x24);
    CHECK_EQ(p->val[14], 0);
    CHECK_EQ(p->reg[15], 0x25);
    CHECK_EQ(p->val[15], 0);
}

TEST(plan_for_the_full_matrix_with_a_lamp)
{
    kbd_plan_t p;

    CHECK_EQ(kbd_plan_attach(8, 9, 9, &p), 0);
    CHECK_EQ(p.count, 18);
    check_head(&p, 0xff, 0xff, 0x01);
    check_dirs(&p);
    CHECK_EQ(p.reg[16], 0x19);
    CHECK_EQ(p.val[16], 0x02);
    CHECK_EQ(p.reg[17], 0x25);
    CHECK_EQ(p.val[17], 0x02);
}

TEST(plan_for_every_legal_size)
{
    kbd_plan_t p;
    unsigned r;
    unsigned c;
    unsigned c2;
    unsigned c3;

    for (r = 1; r <= 8; r++) {
        for (c = 1; c <= 10; c++) {
            c2 = c >= 8 ? 0xffu : (1u << c) - 1u;
            c3 = c <= 8 ? 0u : (1u << (c - 8)) - 1u;
            CHECK_EQ(kbd_plan_attach(r, c, KBD_NO_LAMP, &p), 0);
            CHECK_EQ(p.count, 16);
            check_head(&p, (uint8_t)((1u << r) - 1u), (uint8_t)c2, (uint8_t)c3);
            check_dirs(&p);
        }
    }
}

TEST(plan_with_a_lamp_below_column_8)
{
    kbd_plan_t p;

    CHECK_EQ(kbd_plan_attach(8, 5, 6, &p), 0);
    CHECK_EQ(p.count, 18);
    check_head(&p, 0xff, 0x1f, 0x00);
    check_dirs(&p);
    CHECK_EQ(p.reg[16], 0x18);
    CHECK_EQ(p.val[16], 0x40);
    CHECK_EQ(p.reg[17], 0x24);
    CHECK_EQ(p.val[17], 0x40);
}

TEST(plan_refuses_bad_arguments)
{
    kbd_plan_t p;

    CHECK_EQ(kbd_plan_attach(0, 5, KBD_NO_LAMP, &p), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_attach(9, 5, KBD_NO_LAMP, &p), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_attach(8, 0, KBD_NO_LAMP, &p), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_attach(8, 11, KBD_NO_LAMP, &p), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_attach(8, 5, KBD_NO_LAMP, rc_launder(NULL)), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_attach(8, 5, 4, &p), KBD_ERR_ARG);   /* inside the matrix */
    CHECK_EQ(kbd_plan_attach(8, 5, 0, &p), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_attach(8, 5, 10, &p), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_attach(8, 10, 9, &p), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_attach(8, 5, 5, &p), 0);
    CHECK_EQ(kbd_plan_attach(8, 10, KBD_NO_LAMP, &p), 0);
}

TEST(lamp_plan)
{
    kbd_plan_t p;

    CHECK_EQ(kbd_plan_lamp(9, 1, &p), 0);
    CHECK_EQ(p.count, 1);
    CHECK_EQ(p.reg[0], KBD_REG_GPIO_DAT_OUT3);
    CHECK_EQ(p.val[0], 0);
    CHECK_EQ(kbd_plan_lamp(9, 0, &p), 0);
    CHECK_EQ(p.count, 1);
    CHECK_EQ(p.reg[0], KBD_REG_GPIO_DAT_OUT3);
    CHECK_EQ(p.val[0], 0x02);
    CHECK_EQ(kbd_plan_lamp(6, 0, &p), 0);
    CHECK_EQ(p.reg[0], KBD_REG_GPIO_DAT_OUT2);
    CHECK_EQ(p.val[0], 0x40);
    CHECK_EQ(kbd_plan_lamp(KBD_NO_LAMP, 1, &p), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_lamp(10, 1, &p), KBD_ERR_ARG);
    CHECK_EQ(kbd_plan_lamp(9, 1, rc_launder(NULL)), KBD_ERR_ARG);
}

TEST(key_numbers_round_trip)
{
    unsigned r;
    unsigned c;
    unsigned rr;
    unsigned cc;
    unsigned k;

    CHECK_EQ(kbd_key_number(0, 0), 1);
    CHECK_EQ(kbd_key_number(4, 6), 47);
    CHECK_EQ(kbd_key_number(7, 9), 80);
    CHECK_EQ(kbd_key_number(8, 0), 0);
    CHECK_EQ(kbd_key_number(0, 10), 0);
    for (r = 0; r < 8; r++) {
        for (c = 0; c < 10; c++) {
            k = kbd_key_number(r, c);
            rr = cc = 99;
            CHECK_EQ(kbd_key_pos(k, &rr, &cc), 0);
            CHECK_EQ(rr, r);
            CHECK_EQ(cc, c);
        }
    }
    CHECK_EQ(kbd_key_pos(0, &rr, &cc), KBD_ERR_ARG);
    CHECK_EQ(kbd_key_pos(81, &rr, &cc), KBD_ERR_ARG);
    CHECK_EQ(kbd_key_pos(47, NULL, NULL), 0);
}

TEST(decode_every_byte)
{
    unsigned b;
    unsigned key;
    int down;
    unsigned n = 0;

    for (b = 0; b < 256; b++) {
        unsigned k = b & 0x7fu;
        int ok;

        key = 999;
        down = 7;
        ok = kbd_event_decode((uint8_t)b, &key, &down);
        if (k >= 1 && k <= 80) {
            CHECK_EQ(ok, 1);
            CHECK_EQ(key, k);
            CHECK_EQ(down, (b & 0x80u) ? 1 : 0);
            n++;
        } else {
            CHECK_EQ(ok, 0);
            CHECK_EQ(key, 999);
            CHECK_EQ(down, 7);
        }
    }
    CHECK_EQ(n, 160);
    CHECK_EQ(kbd_event_decode(0x81, &key, &down), 1);
    CHECK_EQ(key, 1);
    CHECK_EQ(down, 1);
    CHECK_EQ(kbd_event_decode(0x01, &key, &down), 1);
    CHECK_EQ(key, 1);
    CHECK_EQ(down, 0);
    CHECK_EQ(kbd_event_decode(0xd0, &key, &down), 1);
    CHECK_EQ(key, 80);
    CHECK_EQ(down, 1);
    CHECK_EQ(kbd_event_decode(0, &key, &down), 0);
    CHECK_EQ(kbd_event_decode(81, &key, &down), 0);
    CHECK_EQ(kbd_event_decode(97, &key, &down), 0);
    CHECK_EQ(kbd_event_decode(127, &key, &down), 0);
}
