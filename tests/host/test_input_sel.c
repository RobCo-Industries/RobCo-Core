#include <stdint.h>

#include <robco/input.h>

#include "rc_test.h"

#define BIT(n) ((uint32_t)1 << (n))

/* Feeds `mask` n times, each expected to return INPUT_SWITCH_NONE. */
static void feed_none(input_sel_t *s, uint32_t mask, unsigned n)
{
    unsigned i;

    for (i = 0; i < n; i++) {
        CHECK_EQ(input_sel_feed(s, mask), INPUT_SWITCH_NONE);
    }
}

TEST(sel_first_sample_one_line)
{
    input_sel_t s;

    input_sel_init(&s, 5, 3);
    CHECK_EQ(s.pos, INPUT_SWITCH_NONE);
    CHECK_EQ(input_sel_feed(&s, BIT(3)), 3);
    CHECK_EQ(s.pos, 3);
    feed_none(&s, BIT(3), 5);
    CHECK_EQ(s.pos, 3);
}

TEST(sel_first_sample_no_line)
{
    input_sel_t s;

    input_sel_init(&s, 5, 3);
    CHECK_EQ(input_sel_feed(&s, 0), INPUT_SWITCH_NONE);
    CHECK_EQ(s.pos, INPUT_SWITCH_NONE);
    feed_none(&s, BIT(1), 2);
    CHECK_EQ(s.pos, INPUT_SWITCH_NONE);
    CHECK_EQ(input_sel_feed(&s, BIT(1)), 1);
    CHECK_EQ(s.pos, 1);
}

TEST(sel_first_sample_two_lines)
{
    input_sel_t s;

    input_sel_init(&s, 5, 2);
    CHECK_EQ(input_sel_feed(&s, BIT(0) | BIT(4)), INPUT_SWITCH_NONE);
    CHECK_EQ(s.pos, INPUT_SWITCH_NONE);
    feed_none(&s, BIT(4), 1);
    CHECK_EQ(input_sel_feed(&s, BIT(4)), 4);
}

TEST(sel_new_position_needs_stable)
{
    input_sel_t s;

    input_sel_init(&s, 5, 4);
    CHECK_EQ(input_sel_feed(&s, BIT(0)), 0);
    feed_none(&s, BIT(2), 3);
    CHECK_EQ(s.pos, 0);
    CHECK_EQ(input_sel_feed(&s, BIT(2)), 2);
    CHECK_EQ(s.pos, 2);
    feed_none(&s, BIT(2), 4);
}

TEST(sel_no_line_keeps_position)
{
    input_sel_t s;

    input_sel_init(&s, 5, 2);
    CHECK_EQ(input_sel_feed(&s, BIT(1)), 1);
    feed_none(&s, 0, 1000);
    CHECK_EQ(s.pos, 1);
}

TEST(sel_two_lines_keep_position)
{
    input_sel_t s;

    input_sel_init(&s, 5, 2);
    CHECK_EQ(input_sel_feed(&s, BIT(3)), 3);
    feed_none(&s, BIT(1) | BIT(2), 1000);
    CHECK_EQ(s.pos, 3);
    feed_none(&s, BIT(0) | BIT(4), 1000);
    CHECK_EQ(s.pos, 3);
}

/* Kept position 0, stable 3: P, P, `mid`, P, P takes nothing, one more P takes P. */
static void broken_run(uint32_t mid)
{
    input_sel_t s;

    input_sel_init(&s, 5, 3);
    CHECK_EQ(input_sel_feed(&s, BIT(0)), 0);
    feed_none(&s, BIT(2), 2);
    feed_none(&s, mid, 1);
    feed_none(&s, BIT(2), 2);
    CHECK_EQ(s.pos, 0);
    CHECK_EQ(input_sel_feed(&s, BIT(2)), 2);
}

TEST(sel_broken_run_starts_again)
{
    broken_run(0);
    broken_run(BIT(0));
    broken_run(BIT(4));
}

TEST(sel_return_to_kept_reports_nothing)
{
    input_sel_t s;

    input_sel_init(&s, 5, 3);
    CHECK_EQ(input_sel_feed(&s, BIT(1)), 1);
    feed_none(&s, BIT(2), 2);
    feed_none(&s, BIT(1), 5);
    CHECK_EQ(s.pos, 1);
}

TEST(sel_bits_above_positions_ignored)
{
    input_sel_t s;

    input_sel_init(&s, 5, 2);
    CHECK_EQ(input_sel_feed(&s, BIT(2) | BIT(5) | BIT(31)), 2);
    CHECK_EQ(s.pos, 2);
    feed_none(&s, BIT(4) | BIT(5) | BIT(31), 1);
    CHECK_EQ(input_sel_feed(&s, BIT(4) | BIT(5) | BIT(31)), 4);
    feed_none(&s, BIT(7), 3);
    CHECK_EQ(s.pos, 4);
}

TEST(sel_stable_one)
{
    input_sel_t s;

    input_sel_init(&s, 5, 1);
    CHECK_EQ(input_sel_feed(&s, BIT(0)), 0);
    CHECK_EQ(input_sel_feed(&s, BIT(1)), 1);
    CHECK_EQ(input_sel_feed(&s, BIT(4)), 4);
    CHECK_EQ(input_sel_feed(&s, 0), INPUT_SWITCH_NONE);
    CHECK_EQ(input_sel_feed(&s, BIT(2)), 2);
}

TEST(sel_clamps)
{
    input_sel_t s;

    input_sel_init(&s, 0, 0);
    CHECK_EQ(s.positions, 2);
    CHECK_EQ(s.stable, 1);
    input_sel_init(&s, 1, 1000);
    CHECK_EQ(s.positions, 2);
    CHECK_EQ(s.stable, 255);
    input_sel_init(&s, 99, 3);
    CHECK_EQ(s.positions, INPUT_SWITCH_POSITIONS);
    CHECK_EQ(s.stable, 3);
    CHECK_EQ(s.count, 0);
    CHECK_EQ(s.first, 1);
    CHECK_EQ(s.pos, INPUT_SWITCH_NONE);
    CHECK_EQ(s.cand, INPUT_SWITCH_NONE);
}

TEST(sel_32_positions)
{
    input_sel_t s;

    input_sel_init(&s, 32, 2);
    CHECK_EQ(input_sel_feed(&s, BIT(31)), 31);
    feed_none(&s, BIT(0), 1);
    CHECK_EQ(input_sel_feed(&s, BIT(0)), 0);
    feed_none(&s, BIT(31), 1);
    CHECK_EQ(input_sel_feed(&s, BIT(31)), 31);
}
