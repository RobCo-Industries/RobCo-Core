#include <stdint.h>

#include <robco/input.h>

#include "rc_test.h"

static input_event_t ch(uint32_t n)
{
    input_event_t e = { INPUT_EV_CHAR, INPUT_SRC_SCRIPT, (uint16_t)n, (int32_t)n, 0 };

    return e;
}

static input_event_t dial(unsigned idx, int32_t steps)
{
    input_event_t e = { INPUT_EV_DIAL, INPUT_SRC_GPIO, (uint16_t)idx, steps, 0 };

    return e;
}

static input_event_t key(unsigned src, unsigned code, int32_t value)
{
    input_event_t e = { INPUT_EV_KEY, (uint8_t)src, (uint16_t)code, value, 0 };

    return e;
}

/* Pushes CHAR from..to, each expected to return `expect`. */
static void fill(input_core_t *c, uint32_t from, uint32_t to, int expect)
{
    uint32_t i;

    for (i = from; i <= to; i++) {
        input_event_t e = ch(i);
        CHECK_EQ(input_core_push(c, &e, 0), expect);
    }
}

TEST(core_init_defaults)
{
    input_core_t c;

    input_core_init(&c);
    CHECK_EQ(c.policy, INPUT_DROP_NEWEST);
    CHECK_EQ(input_queue_count(&c.queue), 0);
    CHECK_EQ(c.queue.dropped, 0);
    CHECK_EQ(input_core_dial_total(&c, 0), 0);
    CHECK_EQ(input_core_dial_total(&c, INPUT_DIAL_COUNT - 1), 0);
}

TEST(core_dial_totals)
{
    input_core_t c;
    input_event_t e;
    int pressed = 7;

    input_core_init(&c);
    e = dial(0, 3);
    CHECK_EQ(input_core_push(&c, &e, &pressed), 0);
    CHECK_EQ(pressed, 0);
    e = dial(0, -5);
    input_core_push(&c, &e, 0);
    e = dial(1, 7);
    input_core_push(&c, &e, 0);
    e = dial(1, 1);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_dial_total(&c, 0), -2);
    CHECK_EQ(input_core_dial_total(&c, 1), 8);
    /* Out of range: no total, no crash, and no effect on the others. */
    e = dial(INPUT_DIAL_COUNT, 100);
    input_core_push(&c, &e, 0);
    e = dial(0xffff, 100);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_dial_total(&c, INPUT_DIAL_COUNT), 0);
    CHECK_EQ(input_core_dial_total(&c, 0xffffffffu), 0);
    CHECK_EQ(input_core_dial_total(&c, 0), -2);
    CHECK_EQ(input_core_dial_total(&c, 1), 8);
    /* Other events do not touch the totals. */
    e = ch(0);
    input_core_push(&c, &e, 0);
    e = key(0, 0, 50);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_dial_total(&c, 0), -2);
}

TEST(core_dial_wraps)
{
    input_core_t c;
    input_event_t e;

    input_core_init(&c);
    e = dial(0, INT32_MAX);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_dial_total(&c, 0), INT32_MAX);
    e = dial(0, 1);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_dial_total(&c, 0), INT32_MIN);
    /* A difference across the wrap is still right. */
    CHECK_EQ((int32_t)((uint32_t)input_core_dial_total(&c, 0) - (uint32_t)INT32_MAX), 1);
    e = dial(0, -1);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_dial_total(&c, 0), INT32_MAX);

    e = dial(1, INT32_MIN);
    input_core_push(&c, &e, 0);
    e = dial(1, -1);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_dial_total(&c, 1), INT32_MAX);
}

static void dial_when_full(int policy, int expect)
{
    input_core_t c;
    input_event_t e;
    int32_t i;

    input_core_init(&c);
    c.policy = policy;
    fill(&c, 1, INPUT_QUEUE_LEN, 0);
    for (i = 1; i <= 10; i++) {
        e = dial(i & 1, -i);
        CHECK_EQ(input_core_push(&c, &e, 0), expect);
    }
    CHECK_EQ(input_core_dial_total(&c, 1), -(1 + 3 + 5 + 7 + 9));
    CHECK_EQ(input_core_dial_total(&c, 0), -(2 + 4 + 6 + 8 + 10));
    CHECK_EQ(c.queue.dropped, 10);
}

TEST(core_dial_totals_when_full)
{
    dial_when_full(INPUT_DROP_NEWEST, INPUT_ERR_FULL);
    dial_when_full(INPUT_DROP_OLDEST, INPUT_DROPPED_OLDEST);
}

TEST(core_drop_oldest_order)
{
    input_core_t c;
    input_event_t e;
    uint32_t i;

    input_core_init(&c);
    c.policy = INPUT_DROP_OLDEST;
    fill(&c, 1, 32, 0);
    fill(&c, 33, 40, INPUT_DROPPED_OLDEST);
    CHECK_EQ(input_queue_count(&c.queue), INPUT_QUEUE_LEN);
    CHECK_EQ(c.queue.dropped, 8);
    CHECK_EQ(c.queue.pushed, 40);
    for (i = 9; i <= 40; i++) {
        CHECK_EQ(input_queue_pop(&c.queue, &e), 1);
        CHECK_EQ(e.value, (int32_t)i);
    }
    CHECK_EQ(input_queue_pop(&c.queue, &e), 0);
}

TEST(core_drop_newest_order)
{
    input_core_t c;
    input_event_t e;
    uint32_t i;

    input_core_init(&c);
    fill(&c, 1, 32, 0);
    fill(&c, 33, 40, INPUT_ERR_FULL);
    CHECK_EQ(c.queue.dropped, 8);
    CHECK_EQ(c.queue.pushed, 32);
    for (i = 1; i <= 32; i++) {
        CHECK_EQ(input_queue_pop(&c.queue, &e), 1);
        CHECK_EQ(e.value, (int32_t)i);
    }
    CHECK_EQ(input_queue_pop(&c.queue, &e), 0);
}

static void keys_when_full(int policy)
{
    input_core_t c;
    input_event_t e;
    int pressed = 0;

    input_core_init(&c);
    c.policy = policy;
    fill(&c, 1, INPUT_QUEUE_LEN, 0);
    e = key(INPUT_SRC_GPIO, INPUT_KEY_UP, INPUT_PRESS);
    input_core_push(&c, &e, &pressed);
    CHECK_EQ(pressed, 1);
    e = key(INPUT_SRC_SCRIPT, INPUT_KEY_DOWN, INPUT_PRESS);
    input_core_push(&c, &e, 0);
    e = key(INPUT_SRC_SCRIPT, INPUT_KEY_DOWN, INPUT_RELEASE);
    input_core_push(&c, &e, &pressed);
    CHECK_EQ(pressed, 0);
    CHECK(input_hold_down(&c.hold, INPUT_KEY_UP));
    CHECK(!input_hold_down(&c.hold, INPUT_KEY_DOWN));
    CHECK_EQ(c.queue.dropped, 3);
}

TEST(core_keys_when_full)
{
    keys_when_full(INPUT_DROP_NEWEST);
    keys_when_full(INPUT_DROP_OLDEST);
}

TEST(core_init_resets)
{
    input_core_t c;
    input_event_t e;

    input_core_init(&c);
    c.policy = INPUT_DROP_OLDEST;
    fill(&c, 1, 32, 0);
    fill(&c, 33, 40, INPUT_DROPPED_OLDEST);
    e = dial(1, 9);
    input_core_push(&c, &e, 0);
    CHECK(c.queue.dropped > 0);
    input_core_init(&c);
    CHECK_EQ(c.policy, INPUT_DROP_NEWEST);
    CHECK_EQ(c.queue.dropped, 0);
    CHECK_EQ(input_queue_count(&c.queue), 0);
    CHECK_EQ(input_core_dial_total(&c, 1), 0);
    /* The default policy is back: a full queue refuses again. */
    fill(&c, 1, 32, 0);
    fill(&c, 33, 33, INPUT_ERR_FULL);
}

TEST(core_room_drop_newest)
{
    input_core_t c;

    input_core_init(&c);
    CHECK(input_core_room(&c, INPUT_QUEUE_LEN));
    CHECK(!input_core_room(&c, INPUT_QUEUE_LEN + 1));
    fill(&c, 1, INPUT_QUEUE_LEN - 4, 0);
    CHECK(input_core_room(&c, 4));
    CHECK(!input_core_room(&c, 5));
    fill(&c, INPUT_QUEUE_LEN - 3, INPUT_QUEUE_LEN, 0);
    CHECK(input_core_room(&c, 0));
    CHECK(!input_core_room(&c, 1));
    CHECK_EQ(c.queue.dropped, 0);
}

TEST(core_room_drop_oldest)
{
    input_core_t c;

    input_core_init(&c);
    c.policy = INPUT_DROP_OLDEST;
    fill(&c, 1, INPUT_QUEUE_LEN, 0);
    /* The caller asked for losses: a full queue still takes bytes. */
    CHECK(input_core_room(&c, INPUT_SERIAL_BYTE_EVENTS));
}

static input_event_t sw(unsigned idx, int32_t pos)
{
    input_event_t e = { INPUT_EV_SWITCH, INPUT_SRC_GPIO, (uint16_t)idx, pos, 0 };

    return e;
}

TEST(core_switch_none_after_init)
{
    input_core_t c;

    input_core_init(&c);
    CHECK_EQ(input_core_switch_pos(&c, 0), INPUT_SWITCH_NONE);
}

TEST(core_switch_event_sets_position)
{
    input_core_t c;
    input_event_t e;
    int pressed = 7;

    input_core_init(&c);
    e = sw(0, 3);
    CHECK_EQ(input_core_push(&c, &e, &pressed), 0);
    CHECK_EQ(pressed, 0);
    CHECK_EQ(input_core_switch_pos(&c, 0), 3);
    CHECK_EQ(input_queue_pop(&c.queue, &e), 1);
    CHECK_EQ(e.type, INPUT_EV_SWITCH);
    CHECK_EQ(e.code, 0);
    CHECK_EQ(e.value, 3);
}

static void switch_when_full(int policy, int expect)
{
    input_core_t c;
    input_event_t e;

    input_core_init(&c);
    c.policy = policy;
    fill(&c, 1, INPUT_QUEUE_LEN, 0);
    e = sw(0, 2);
    CHECK_EQ(input_core_push(&c, &e, 0), expect);
    CHECK_EQ(input_core_switch_pos(&c, 0), 2);
    e = sw(0, 4);
    CHECK_EQ(input_core_push(&c, &e, 0), expect);
    CHECK_EQ(input_core_switch_pos(&c, 0), 4);
    CHECK_EQ(c.queue.dropped, 2);
}

TEST(core_switch_kept_when_full)
{
    switch_when_full(INPUT_DROP_NEWEST, INPUT_ERR_FULL);
    switch_when_full(INPUT_DROP_OLDEST, INPUT_DROPPED_OLDEST);
}

TEST(core_switch_bad_events_queued_only)
{
    input_core_t c;
    input_event_t e;

    input_core_init(&c);
    e = sw(0, 1);
    input_core_push(&c, &e, 0);
    e = sw(1, 2);
    CHECK_EQ(input_core_push(&c, &e, 0), 0);
    e = sw(0, -1);
    CHECK_EQ(input_core_push(&c, &e, 0), 0);
    e = sw(0, INPUT_SWITCH_POSITIONS);
    CHECK_EQ(input_core_push(&c, &e, 0), 0);
    CHECK_EQ(input_core_switch_pos(&c, 0), 1);
    CHECK_EQ(input_queue_count(&c.queue), 4);
    input_queue_pop(&c.queue, &e);
    CHECK_EQ(input_queue_pop(&c.queue, &e), 1);
    CHECK_EQ(e.code, 1);
    CHECK_EQ(e.value, 2);
    CHECK_EQ(input_queue_pop(&c.queue, &e), 1);
    CHECK_EQ(e.value, -1);
    CHECK_EQ(input_queue_pop(&c.queue, &e), 1);
    CHECK_EQ(e.value, INPUT_SWITCH_POSITIONS);
}

TEST(core_switch_independent_of_other_events)
{
    input_core_t c;
    input_event_t e;
    int pressed = 7;

    input_core_init(&c);
    e = dial(0, 0);
    input_core_push(&c, &e, 0);
    e = key(INPUT_SRC_GPIO, 2, INPUT_PRESS);
    input_core_push(&c, &e, 0);
    e = key(INPUT_SRC_GPIO, 2, INPUT_RELEASE);
    input_core_push(&c, &e, 0);
    e = ch(0);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_switch_pos(&c, 0), INPUT_SWITCH_NONE);
    e = sw(0, 2);
    input_core_push(&c, &e, 0);
    e = dial(0, 5);
    input_core_push(&c, &e, 0);
    e = key(INPUT_SRC_GPIO, INPUT_KEY_UP, INPUT_PRESS);
    input_core_push(&c, &e, 0);
    e = ch(1);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_switch_pos(&c, 0), 2);

    /* A SWITCH event leaves the dial totals and the held keys. */
    e = sw(0, 1);
    input_core_push(&c, &e, &pressed);
    CHECK_EQ(pressed, 0);
    CHECK_EQ(input_core_dial_total(&c, 0), 5);
    CHECK_EQ(input_core_dial_total(&c, 1), 0);
    CHECK(input_hold_down(&c.hold, INPUT_KEY_UP));
    /* A SWITCH event with a key's code and a press's value holds no key. */
    e = sw(INPUT_KEY_DOWN, INPUT_PRESS);
    input_core_push(&c, &e, &pressed);
    CHECK_EQ(pressed, 0);
    CHECK(!input_hold_down(&c.hold, INPUT_KEY_DOWN));
}

TEST(core_switch_init_forgets)
{
    input_core_t c;
    input_event_t e;

    input_core_init(&c);
    e = sw(0, 5);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_switch_pos(&c, 0), 5);
    input_core_init(&c);
    CHECK_EQ(input_core_switch_pos(&c, 0), INPUT_SWITCH_NONE);
}

TEST(core_switch_out_of_range)
{
    input_core_t c;
    input_event_t e;

    input_core_init(&c);
    e = sw(0, 3);
    input_core_push(&c, &e, 0);
    CHECK_EQ(input_core_switch_pos(&c, 1), INPUT_SWITCH_NONE);
    CHECK_EQ(input_core_switch_pos(&c, 0xffffffffu), INPUT_SWITCH_NONE);
}

TEST(core_lost_ends_hold_and_repeat)
{
    input_core_t c;
    input_event_t e;
    int pressed = 1;

    input_core_init(&c);
    e = key(INPUT_SRC_GPIOX, INPUT_KEY_POWER, INPUT_PRESS);
    input_core_push(&c, &e, 0);
    CHECK_EQ(c.hold.rep_code, INPUT_KEY_POWER);
    e = key(INPUT_SRC_GPIOX, INPUT_KEY_POWER, INPUT_LOST);
    CHECK_EQ(input_core_push(&c, &e, &pressed), 0);
    CHECK_EQ(pressed, 0);
    CHECK(!input_hold_down(&c.hold, INPUT_KEY_POWER));
    CHECK_EQ(c.hold.rep_code, 0);
    CHECK_EQ(input_queue_pop(&c.queue, &e), 1);
    CHECK_EQ(e.value, INPUT_PRESS);
    CHECK_EQ(input_queue_pop(&c.queue, &e), 1);
    CHECK_EQ(e.value, INPUT_LOST);
}

TEST(core_lost_not_held_changes_nothing)
{
    input_core_t c;
    input_event_t e;
    int pressed = 1;

    input_core_init(&c);
    e = key(INPUT_SRC_GPIO, INPUT_KEY_UP, INPUT_PRESS);
    input_core_push(&c, &e, 0);
    e = key(INPUT_SRC_GPIOX, INPUT_KEY_UP, INPUT_LOST);
    CHECK_EQ(input_core_push(&c, &e, &pressed), 0);
    CHECK_EQ(pressed, 0);
    CHECK(input_hold_down(&c.hold, INPUT_KEY_UP));
    CHECK_EQ(c.hold.rep_code, INPUT_KEY_UP);
    CHECK_EQ(c.hold.rep_source, INPUT_SRC_GPIO);
    e = key(INPUT_SRC_GPIOX, INPUT_KEY_DOWN, INPUT_LOST);
    input_core_push(&c, &e, 0);
    CHECK(!input_hold_down(&c.hold, INPUT_KEY_DOWN));
    CHECK_EQ(input_queue_count(&c.queue), 3u);
}
