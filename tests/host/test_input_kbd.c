/* Keyboard input backend on the TCA8418 model, a fake clock and a queue. */
#include <stdint.h>
#include <string.h>

#include <robco/i2c.h>
#include <robco/input.h>
#include <robco/kbd.h>
#include <robco/timer.h>

#include "rc_test.h"
#include "tca8418_model.h"

#include "../../src/drv/kbd_tca8418.c"
#include "../../src/drv/input_kbd.c"

#define DELAY       500u
#define RATE        150u
#define LOG_MAX     128u
#define KEY_A       22u
#define KEY_SHIFT   31u
#define KEY_LOCK    21u
#define KEY_BACK    45u
#define KEY_SELECT  64u
#define LAMP_COL    9u

static uint32_t now_ms;
static void (*poller)(void);
static int poller_full;
static int no_room;
static unsigned refuse_pushes;  /* pushes an interrupt beats after the room check */
static input_core_t qcore;
static input_event_t ev_log[LOG_MAX];
static int ev_status[LOG_MAX];
static unsigned nlog;
static int (*script_fn)(unsigned key, int down);
static unsigned tap_key[LOG_MAX];
static int tap_down[LOG_MAX];
static unsigned ntap;

uint32_t timer_now_ms(void)
{
    return now_ms;
}

int input_add_poller(void (*fn)(void))
{
    if (poller_full) {
        return INPUT_ERR_SPACE;
    }
    poller = fn;
    return 0;
}

int input_push(const input_event_t *ev)
{
    if (refuse_pushes) {
        refuse_pushes--;
        return INPUT_ERR_FULL;
    }
    if (nlog < LOG_MAX) {
        ev_log[nlog] = *ev;
        ev_status[nlog] = input_kbd_status();
        nlog++;
    }
    return input_core_push(&qcore, ev, 0);
}

int input_room(unsigned n)
{
    if (no_room) {
        return 0;
    }
    return input_core_room(&qcore, n);
}

void input_script_set_kbd(int (*fn)(unsigned key, int down))
{
    script_fn = fn;
}

static void tap(unsigned key, int down)
{
    if (ntap < LOG_MAX) {
        tap_key[ntap] = key;
        tap_down[ntap] = down;
        ntap++;
    }
}

/* Clears the driver's, the backend's and the fakes' state. The model stays. */
static void restart(void)
{
    kbd_attached = 0;
    kbd_lamp_col = KBD_NO_LAMP;
    memset(&ikbd_map, 0, sizeof(ikbd_map));
    ikbd_board = (kbd_board_t){0};
    ikbd_status = INPUT_KBD_OFF;
    ikbd_started = 0;
    ikbd_attach_result = 0;
    ikbd_last_ms = 0;
    ikbd_guard_end = 0;
    ikbd_fails = 0;
    ikbd_lamp_level = 0;
    ikbd_guarding = 0;
    ikbd_pend_head = 0;
    ikbd_pend_n = 0;
    ikbd_tap = 0;
    now_ms = 1000;
    poller = 0;
    poller_full = 0;
    no_room = 0;
    refuse_pushes = 0;
    nlog = 0;
    ntap = 0;
    script_fn = 0;
    input_core_init(&qcore);
}

static void reset(void)
{
    model_power_on();
    restart();
}

/* Moves the clock by ms and runs the poller once. */
static void step(uint32_t ms)
{
    now_ms += ms;
    if (poller) {
        poller();
    }
}

static void steps(unsigned n)
{
    while (n--) {
        step(10);
    }
}

/* Steps past the guard. */
static void settle(void)
{
    steps(KBD_GUARD_MS / 10 + 1);
}

static int start(unsigned flags)
{
    return input_kbd_start(&kbd_terminal, DELAY, RATE, flags);
}

static void check_ev(unsigned i, unsigned type, unsigned code, int32_t value)
{
    CHECK(i < nlog);
    if (i >= nlog) {
        return;
    }
    CHECK_EQ(ev_log[i].type, type);
    CHECK_EQ(ev_log[i].source, INPUT_SRC_KEYBOARD);
    CHECK_EQ(ev_log[i].code, code);
    CHECK_EQ(ev_log[i].value, value);
}

/* Five failed rounds: the backend goes lost. The chip stays silent. */
static void go_lost(void)
{
    model.absent = 1;
    steps(KBD_LOST_POLLS);
    CHECK_EQ(input_kbd_status(), INPUT_KBD_LOST);
}

static unsigned count_events(unsigned type, int32_t value)
{
    unsigned i, n = 0;

    for (i = 0; i < nlog; i++) {
        if (ev_log[i].type == type && ev_log[i].value == value) {
            n++;
        }
    }
    return n;
}

static void check_refused(void)
{
    CHECK_EQ(model.xfers, 0u);
    CHECK_EQ(input_kbd_status(), INPUT_KBD_OFF);
    CHECK(script_fn == 0);
    CHECK(poller == 0);
}

TEST(start_refuses_bad_arguments)
{
    kbd_board_t b;

    reset();
    CHECK_EQ(input_kbd_start(NULL, DELAY, RATE, 0), INPUT_ERR_ARG);
    check_refused();
    b = kbd_terminal;
    b.layout = NULL;
    CHECK_EQ(input_kbd_start(&b, DELAY, RATE, 0), INPUT_ERR_ARG);
    check_refused();
    b = kbd_terminal;
    b.rows = KBD_ROWS + 1;
    CHECK_EQ(input_kbd_start(&b, DELAY, RATE, 0), INPUT_ERR_ARG);
    check_refused();
    b = kbd_terminal;
    b.lamp_col = 3;
    CHECK_EQ(input_kbd_start(&b, DELAY, RATE, 0), INPUT_ERR_ARG);
    check_refused();
    poller_full = 1;
    CHECK_EQ(start(0), INPUT_ERR_SPACE);
    check_refused();
    poller_full = 0;
    CHECK_EQ(start(0), 0);
    CHECK_EQ(input_kbd_status(), INPUT_KBD_ACTIVE);
    CHECK(script_fn == input_kbd_feed);
    CHECK_EQ(start(0), INPUT_ERR_STATE);
}

TEST(no_chip_costs_one_transfer)
{
    reset();
    model.absent = 1;
    CHECK_EQ(start(0), INPUT_ERR_NO_CHIP);
    CHECK_EQ(input_kbd_status(), INPUT_KBD_ABSENT);
    CHECK_EQ(input_kbd_attach_rc(), KBD_ERR_ABSENT);
    CHECK_EQ(model.xfers, 1u);
    CHECK(script_fn == input_kbd_feed);
    steps(200);
    CHECK_EQ(model.xfers, 1u);
    CHECK_EQ(start(0), INPUT_ERR_STATE);
    CHECK_EQ(model.xfers, 1u);
}

TEST(no_chip_still_types_by_feed)
{
    reset();
    model.absent = 1;
    CHECK_EQ(start(0), INPUT_ERR_NO_CHIP);
    CHECK_EQ(input_kbd_feed(KEY_A, 1), 0);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_CHAR, 'a', 0);
    CHECK_EQ(input_kbd_feed(KEY_A, 0), 0);
    CHECK_EQ(input_kbd_feed(KEY_BACK, 1), 0);
    CHECK_EQ(nlog, 2u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
    steps(DELAY / 10);
    CHECK_EQ(nlog, 3u);
    check_ev(2, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_REPEAT);
}

TEST(a_key_becomes_an_event)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_A, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_CHAR, 'a', 0);
    model_key(KEY_A, 0);
    step(10);
    CHECK_EQ(nlog, 1u);
}

TEST(one_round_per_period)
{
    unsigned i;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_clear_log();
    for (i = 1; i <= 100; i++) {
        step(1);
        CHECK_EQ(model.xfers, i / KBD_POLL_MS);
    }
}

TEST(the_guard_drops_what_it_finds)
{
    reset();
    CHECK_EQ(start(0), 0);
    steps(2);
    model_key(KEY_A, 1);
    settle();
    CHECK_EQ(nlog, 0u);
    model_key(KEY_A, 0);
    step(10);
    CHECK_EQ(nlog, 0u);
    model_key(KEY_A, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_CHAR, 'a', 0);
}

TEST(a_key_held_into_a_later_image_types_nothing)
{
    int rereport;

    for (rereport = 0; rereport <= 1; rereport++) {
        reset();
        model.rereport = rereport;
        CHECK_EQ(start(0), 0);
        settle();
        model_key(KEY_SELECT, 1);
        step(10);
        CHECK_EQ(nlog, 1u);
        check_ev(0, INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_PRESS);

        restart();
        CHECK_EQ(start(0), 0);
        model_settle();
        steps(KBD_GUARD_MS / 10 + 100);
        CHECK_EQ(nlog, 0u);
        model_key(KEY_SELECT, 0);
        step(10);
        CHECK_EQ(nlog, 0u);
        model_key(KEY_SELECT, 1);
        step(10);
        CHECK_EQ(nlog, 1u);
        check_ev(0, INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_PRESS);
    }
}

TEST(events_typed_before_a_later_image_are_gone)
{
    unsigned k;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    for (k = KEY_A; k < KEY_A + 3; k++) {
        model_key(k, 1);
        model_key(k, 0);
    }
    restart();
    CHECK_EQ(start(0), 0);
    steps(100);
    CHECK_EQ(nlog, 0u);
}

TEST(a_full_queue_leaves_events_in_the_chip)
{
    unsigned k;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    no_room = 1;
    for (k = KEY_A; k < KEY_A + 3; k++) {
        model_key(k, 1);
    }
    steps(10);
    CHECK_EQ(nlog, 0u);
    CHECK_EQ(model_read_reg(M_KEY_LCK_EC) & 0x0fu, 3u);
    no_room = 0;
    step(10);
    CHECK_EQ(nlog, 3u);
    check_ev(0, INPUT_EV_CHAR, 'a', 0);
    check_ev(1, INPUT_EV_CHAR, 's', 0);
    check_ev(2, INPUT_EV_CHAR, 'd', 0);
}

TEST(overflow_releases_what_was_held)
{
    unsigned k;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
    /* Eleven events: the release of BACK is pushed out of the FIFO. */
    model_key(KEY_BACK, 0);
    for (k = KEY_A; k < KEY_A + 5; k++) {
        model_key(k, 1);
        model_key(k, 0);
    }
    CHECK(model.regs[M_INT_STAT] & M_INT_OVR);
    step(10);
    CHECK_EQ(nlog, 7u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_LOST);
    check_ev(2, INPUT_EV_CHAR, 'a', 0);
    check_ev(3, INPUT_EV_CHAR, 's', 0);
    check_ev(4, INPUT_EV_CHAR, 'd', 0);
    check_ev(5, INPUT_EV_CHAR, 'f', 0);
    check_ev(6, INPUT_EV_CHAR, 'g', 0);
    CHECK_EQ(model.regs[M_INT_STAT] & M_INT_OVR, 0u);
}

/* Eleven events with BACK held: the release of BACK is pushed out. */
static void overflow_once(void)
{
    unsigned k;

    model_key(KEY_BACK, 0);
    for (k = KEY_A; k < KEY_A + 5; k++) {
        model_key(k, 1);
        model_key(k, 0);
    }
    CHECK(model.regs[M_INT_STAT] & M_INT_OVR);
}

/* The FIFO is empty after ten reads. SELECT goes down, the round reads
 * the press, then its release and ten more events overflow the FIFO. */
static void overflow_again(unsigned reads)
{
    unsigned k;

    if (reads == 10) {
        model_key(KEY_SELECT, 1);
    } else if (reads == 11) {
        model_key(KEY_SELECT, 0);
        for (k = KEY_A; k < KEY_A + 5; k++) {
            model_key(k, 1);
            model_key(k, 0);
        }
    }
}

TEST(a_second_overflow_in_a_round_is_seen_next_round)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    overflow_once();
    model.reads = 0;
    model.on_read = overflow_again;
    step(10);
    model.on_read = NULL;
    CHECK_EQ(nlog, 8u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_LOST);
    check_ev(7, INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_PRESS);
    /* The second overflow is still flagged after the round. */
    CHECK(model.regs[M_INT_STAT] & M_INT_OVR);
    step(10);
    check_ev(8, INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_LOST);
    CHECK_EQ(model.regs[M_INT_STAT] & M_INT_OVR, 0u);
    CHECK_EQ(count_events(INPUT_EV_KEY, INPUT_LOST), 2u);
    /* No key stays held: both press again and type. */
    model_key(KEY_BACK, 1);
    model_key(KEY_SELECT, 1);
    nlog = 0;
    step(10);
    CHECK_EQ(nlog, 2u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_PRESS);
}

TEST(one_overflow_clears_before_the_drain)
{
    unsigned i, ovr_clear = 0, first_key = 0;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    step(10);
    overflow_once();
    model_clear_log();
    step(10);
    CHECK_EQ(nlog, 7u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_LOST);
    CHECK_EQ(model.regs[M_INT_STAT], 0u);
    for (i = 0; i < model.nlog; i++) {
        if (model.log[i].write && model.log[i].reg == M_INT_STAT &&
            (model.log[i].val & M_INT_OVR) && ovr_clear == 0) {
            ovr_clear = i + 1;
        }
        if (!model.log[i].write && model.log[i].reg == M_KEY_EVENT_A && first_key == 0) {
            first_key = i + 1;
        }
    }
    CHECK(ovr_clear != 0 && first_key != 0 && ovr_clear < first_key);
    /* BACK was released by the loss: a new press types. */
    model_key(KEY_BACK, 1);
    step(10);
    CHECK_EQ(nlog, 8u);
    check_ev(7, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
}

TEST(the_false_flag_is_cleared)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(1, 1);
    model_key(11, 1);
    CHECK(model.regs[M_INT_STAT] & M_INT_CAD);
    step(10);
    CHECK_EQ(nlog, 2u);
    check_ev(0, INPUT_EV_CHAR, '`', 0);
    check_ev(1, INPUT_EV_CHAR, 9, 0);
    CHECK_EQ(model.regs[M_INT_STAT], 0u);
}

TEST(four_failed_polls_change_nothing)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    model.absent = 1;
    steps(KBD_LOST_POLLS - 1);
    model.absent = 0;
    step(10);
    model.absent = 1;
    steps(KBD_LOST_POLLS - 1);
    model.absent = 0;
    CHECK_EQ(input_kbd_status(), INPUT_KBD_ACTIVE);
    CHECK_EQ(nlog, 1u);
}

TEST(five_failed_polls_lose_the_keyboard)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    go_lost();
    CHECK_EQ(nlog, 2u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_LOST);
    CHECK_EQ(ev_status[1], INPUT_KBD_LOST);
}

TEST(while_lost_one_try_per_second)
{
    unsigned i;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    go_lost();
    model_clear_log();
    for (i = 1; i <= KBD_RETRY_MS / 10; i++) {
        step(10);
        CHECK_EQ(model.xfers, i < KBD_RETRY_MS / 10 ? 0u : 1u);
    }
    CHECK_EQ(input_kbd_status(), INPUT_KBD_LOST);
}

/* Steps until the backend is active again. */
static void find_again(void)
{
    unsigned i;

    model_power_on();
    for (i = 0; i < KBD_RETRY_MS / 10 && input_kbd_status() != INPUT_KBD_ACTIVE; i++) {
        step(10);
    }
    CHECK_EQ(input_kbd_status(), INPUT_KBD_ACTIVE);
}

TEST(found_again_starts_over)
{
    kbd_plan_t plan;
    uint8_t want[MODEL_REGS];
    unsigned i;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    go_lost();
    find_again();
    CHECK_EQ(input_kbd_attach_rc(), 0);
    CHECK_EQ(kbd_plan_attach(kbd_terminal.rows, kbd_terminal.cols, kbd_terminal.lamp_col, &plan),
             0);
    memset(want, 0, sizeof(want));
    for (i = 0; i < plan.count; i++) {
        want[plan.reg[i]] = plan.val[i];
    }
    for (i = 0; i < plan.count; i++) {
        CHECK_EQ(model.regs[plan.reg[i]], want[plan.reg[i]]);
    }
    model_key(KEY_A, 1);
    steps(5);
    model_key(KEY_A, 0);
    steps(KBD_GUARD_MS / 10);
    CHECK_EQ(nlog, 0u);
    model_key(KEY_A + 1, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_CHAR, 's', 0);
}

static void tap_lock(void)
{
    model_key(KEY_LOCK, 1);
    model_key(KEY_LOCK, 0);
    step(10);
}

TEST(the_lamp_follows_the_lock)
{
    unsigned i;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    CHECK_EQ(model_lamp_pin(LAMP_COL), 1);
    tap_lock();
    CHECK_EQ(input_kbd_lock(), 1);
    CHECK_EQ(model_lamp_pin(LAMP_COL), 0);
    tap_lock();
    CHECK_EQ(input_kbd_lock(), 0);
    CHECK_EQ(model_lamp_pin(LAMP_COL), 1);
    model_clear_log();
    steps(10);
    for (i = 0; i < model.nlog; i++) {
        CHECK_EQ(model.log[i].write, 0);
    }
    tap_lock();
    CHECK_EQ(model_lamp_pin(LAMP_COL), 0);
    go_lost();
    find_again();
    CHECK_EQ(model_lamp_pin(LAMP_COL), 1);
    step(10);
    CHECK_EQ(input_kbd_lock(), 1);
    CHECK_EQ(model_lamp_pin(LAMP_COL), 0);
}

TEST(the_board_is_copied_at_the_start)
{
    kbd_board_t b = kbd_terminal;

    reset();
    CHECK_EQ(input_kbd_start(&b, DELAY, RATE, 0), 0);
    /* The caller's board goes away: only the layout must stay alive. */
    b.rows = 0;
    b.cols = 0;
    b.lamp_col = KBD_NO_LAMP;
    settle();
    tap_lock();
    CHECK_EQ(model_lamp_pin(LAMP_COL), 0);
    go_lost();
    find_again();
    CHECK_EQ(model_lamp_pin(LAMP_COL), 1);
    step(10);
    CHECK_EQ(model_lamp_pin(LAMP_COL), 0);
}

TEST(repeats_follow_the_flag)
{
    unsigned i;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    steps(60);
    CHECK(count_events(INPUT_EV_KEY, INPUT_REPEAT) >= 1u);
    for (i = 0; i < nlog; i++) {
        CHECK_EQ(ev_log[i].source, INPUT_SRC_KEYBOARD);
    }
    model_key(KEY_BACK, 0);
    step(10);
    nlog = 0;
    model_key(KEY_A, 1);
    steps(60);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_CHAR, 'a', 0);

    reset();
    CHECK_EQ(start(KBD_REPEAT_CHARS), 0);
    settle();
    model_key(KEY_A, 1);
    steps(60);
    check_ev(0, INPUT_EV_CHAR, 'a', 0);
    CHECK(count_events(INPUT_EV_CHAR, INPUT_REPEAT) >= 1u);
    for (i = 0; i < nlog; i++) {
        CHECK_EQ(ev_log[i].source, INPUT_SRC_KEYBOARD);
    }
}

TEST(the_tap_sees_every_key)
{
    reset();
    CHECK_EQ(start(0), 0);
    input_kbd_set_tap(tap);
    model_key(KEY_A, 1);
    step(10);
    CHECK_EQ(ntap, 1u);
    CHECK_EQ(nlog, 0u);
    model_key(KEY_A, 0);
    settle();
    CHECK_EQ(ntap, 2u);
    CHECK_EQ(nlog, 0u);
    model_key(KEY_SHIFT, 1);
    step(10);
    model_key(KEY_SHIFT, 0);
    step(10);
    CHECK_EQ(ntap, 4u);
    CHECK_EQ(tap_key[2], KEY_SHIFT);
    CHECK_EQ(tap_down[2], 1);
    CHECK_EQ(tap_key[3], KEY_SHIFT);
    CHECK_EQ(tap_down[3], 0);
    CHECK_EQ(nlog, 0u);
    CHECK_EQ(input_kbd_feed(KEY_A, 1), 0);
    CHECK_EQ(ntap, 5u);
    CHECK_EQ(tap_key[4], KEY_A);
    CHECK_EQ(nlog, 1u);
    input_kbd_set_tap(NULL);
    CHECK_EQ(input_kbd_feed(KEY_A, 0), 0);
    CHECK_EQ(ntap, 5u);
}

TEST(feed_rules)
{
    reset();
    CHECK_EQ(input_kbd_feed(KEY_A, 1), INPUT_ERR_STATE);
    CHECK_EQ(start(0), 0);
    CHECK_EQ(input_kbd_feed(0, 1), INPUT_ERR_ARG);
    CHECK_EQ(input_kbd_feed(KBD_KEYS + 1, 1), INPUT_ERR_ARG);
    no_room = 1;
    CHECK_EQ(input_kbd_feed(KEY_A, 1), INPUT_ERR_FULL);
    CHECK_EQ(nlog, 0u);
    no_room = 0;
    CHECK_EQ(input_kbd_feed(KEY_A, 1), 0);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_CHAR, 'a', 0);
}

/* Fills the queue with DIAL events the backend never sends. */
static void fill_queue(void)
{
    input_event_t e;

    memset(&e, 0, sizeof(e));
    e.type = INPUT_EV_DIAL;
    e.value = 1;
    while (input_core_room(&qcore, 1)) {
        input_core_push(&qcore, &e, 0);
    }
}

/* Pops the queue: the DIAL events go, the first keyboard events land in out. */
static unsigned drain_queue(input_event_t *out, unsigned max)
{
    input_event_t e;
    unsigned n = 0;

    while (input_queue_pop(&qcore.queue, &e)) {
        if (e.type != INPUT_EV_DIAL && n < max) {
            out[n++] = e;
        }
    }
    return n;
}

/* BACK and SELECT held, both sent. Loss events come in code order: SELECT, BACK. */
static void hold_two_named_keys(void)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    model_key(KEY_SELECT, 1);
    step(10);
    CHECK_EQ(nlog, 2u);
    drain_queue(0, 0);
}

TEST(a_full_queue_at_an_overflow_keeps_the_loss)
{
    unsigned k;

    hold_two_named_keys();
    model_key(KEY_BACK, 0);
    for (k = KEY_A; k < KEY_A + 5; k++) {
        model_key(k, 1);
        model_key(k, 0);
    }
    CHECK(model.regs[M_INT_STAT] & M_INT_OVR);
    fill_queue();
    step(10);
    step(10);
    /* The FIFO stays in the chip while a loss is pending. */
    CHECK(model_read_reg(M_KEY_LCK_EC) & 0x0fu);
    /* Drains in two parts: one slot, then the rest. */
    {
        input_event_t e;

        CHECK(input_queue_pop(&qcore.queue, &e));
        step(10);
        CHECK_EQ(input_core_room(&qcore, 1), 0);
    }
    {
        input_event_t got[16];
        unsigned n, i, a = 16, lost = 0;

        n = drain_queue(got, 16);
        steps(3);
        n += drain_queue(got + n, 16 - n);
        for (i = 0; i < n; i++) {
            if (got[i].type == INPUT_EV_KEY && got[i].value == INPUT_LOST) {
                CHECK(a == 16);
                CHECK_EQ(got[i].code, lost == 0 ? INPUT_KEY_SELECT : INPUT_KEY_BACK);
                lost++;
            } else if (a == 16) {
                a = i;
            }
        }
        CHECK_EQ(lost, 2u);
        CHECK(a < n);
    }
}

TEST(a_full_queue_at_the_fifth_failed_poll_keeps_the_loss)
{
    hold_two_named_keys();
    fill_queue();
    go_lost();
    model.absent = 0;
    model_power_on();
    /* The status stays lost while a loss event waits. */
    steps(2 * KBD_RETRY_MS / 10);
    CHECK_EQ(input_kbd_status(), INPUT_KBD_LOST);
    CHECK_EQ(input_kbd_feed(KEY_A, 1), INPUT_ERR_FULL);
    {
        input_event_t got[8];
        unsigned n = drain_queue(got, 8);

        CHECK_EQ(n, 0u);
        step(10);
        n = drain_queue(got, 8);
        CHECK_EQ(n, 2u);
        if (n == 2) {
            CHECK_EQ(got[0].code, INPUT_KEY_SELECT);
            CHECK_EQ(got[0].value, INPUT_LOST);
            CHECK_EQ(got[1].code, INPUT_KEY_BACK);
            CHECK_EQ(got[1].value, INPUT_LOST);
        }
        CHECK_EQ(ev_status[nlog - 1], INPUT_KBD_LOST);
    }
    find_again();
}

TEST(loss_events_come_before_a_new_key)
{
    hold_two_named_keys();
    fill_queue();
    go_lost();
    model.absent = 0;
    model_power_on();
    {
        input_event_t e;

        /* One slot: one loss goes out, the feed must wait for the second. */
        CHECK(input_queue_pop(&qcore.queue, &e));
        step(10);
        CHECK_EQ(input_kbd_feed(KEY_A, 1), INPUT_ERR_FULL);
        CHECK(input_queue_pop(&qcore.queue, &e));
        CHECK(input_queue_pop(&qcore.queue, &e));
        CHECK_EQ(input_kbd_feed(KEY_A, 1), 0);
    }
    {
        input_event_t got[40];
        unsigned n = drain_queue(got, 40);

        CHECK_EQ(n, 3u);
        if (n == 3) {
            CHECK_EQ(got[0].code, INPUT_KEY_SELECT);
            CHECK_EQ(got[0].value, INPUT_LOST);
            CHECK_EQ(got[1].code, INPUT_KEY_BACK);
            CHECK_EQ(got[1].value, INPUT_LOST);
            CHECK_EQ(got[2].type, INPUT_EV_CHAR);
            CHECK_EQ(got[2].code, 'a');
        }
    }
}

TEST(the_first_poll_after_the_guard_empties_the_fifo)
{
    reset();
    CHECK_EQ(start(0), 0);
    /* Every round until the last one inside the guard. */
    steps(KBD_GUARD_MS / 10 - 1);
    CHECK_EQ(nlog, 0u);
    model_key(KEY_SELECT, 1);
    model_key(KEY_A, 1);
    /* This round is at the guard's end. */
    step(10);
    CHECK_EQ(nlog, 0u);
    CHECK_EQ(model_read_reg(M_KEY_LCK_EC) & 0x0fu, 0u);
    model_key(KEY_SELECT, 0);
    model_key(KEY_A, 0);
    steps(60);
    CHECK_EQ(nlog, 0u);
    model_key(KEY_A + 1, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_CHAR, 's', 0);
}

/* A key fed in the guard is held, so an overflow leaves a loss pending. */
TEST(a_pending_loss_at_the_guard_end_keeps_the_guard)
{
    unsigned k;
    input_event_t got[16];
    unsigned n, i;

    reset();
    CHECK_EQ(start(0), 0);
    steps(2);
    CHECK_EQ(input_kbd_feed(KEY_BACK, 1), 0);
    CHECK_EQ(nlog, 1u);
    fill_queue();
    for (k = KEY_A; k < KEY_A + 6; k++) {
        model_key(k, 1);
        model_key(k, 0);
    }
    model_key(KEY_SELECT, 1);
    CHECK(model.regs[M_INT_STAT] & M_INT_OVR);
    /* The loss waits, so no round reads the FIFO, past the guard's end. */
    settle();
    steps(5);
    CHECK_EQ(nlog, 1u);
    CHECK(model_read_reg(M_KEY_LCK_EC) & 0x0fu);
    /* Room again: the loss goes out, the guarded events are dropped. */
    n = drain_queue(got, 16);
    CHECK_EQ(n, 1u);
    steps(5);
    CHECK_EQ(nlog, 2u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_LOST);
    CHECK_EQ(model_read_reg(M_KEY_LCK_EC) & 0x0fu, 0u);
    model_key(KEY_SELECT, 0);
    steps(5);
    CHECK_EQ(nlog, 2u);
    for (i = 0; i < nlog; i++) {
        CHECK(ev_log[i].type != INPUT_EV_CHAR);
    }
    model_key(KEY_BACK, 1);
    step(10);
    CHECK_EQ(nlog, 3u);
    check_ev(2, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
}

/* A bus error in the round at the guard's end does not end the guard. */
TEST(a_bus_error_at_the_guard_end_keeps_the_guard)
{
    unsigned x;

    reset();
    CHECK_EQ(start(0), 0);
    steps(KBD_GUARD_MS / 10 - 1);
    model_key(KEY_SELECT, 1);
    model_key(KEY_A, 1);
    /* The round at the guard's end: INT_STAT reads, the first FIFO read fails. */
    x = model.xfers;
    model.fail_at = x + 2;
    model.fail_rc = -1;
    step(10);
    model.fail_at = 0;
    CHECK_EQ(nlog, 0u);
    step(10);
    CHECK_EQ(nlog, 0u);
    CHECK_EQ(model_read_reg(M_KEY_LCK_EC) & 0x0fu, 0u);
    model_key(KEY_A + 1, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_CHAR, 's', 0);
}

TEST(a_release_after_the_guard_sends_nothing)
{
    reset();
    CHECK_EQ(start(0), 0);
    steps(2);
    model_key(KEY_BACK, 1);
    model_key(KEY_SELECT, 1);
    settle();
    CHECK_EQ(nlog, 0u);
    model_key(KEY_BACK, 0);
    model_key(KEY_SELECT, 0);
    steps(60);
    CHECK_EQ(nlog, 0u);
    model_key(KEY_BACK, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
}

TEST(feed_returns_the_push_result)
{
    reset();
    CHECK_EQ(start(0), 0);
    fill_queue();
    CHECK_EQ(input_kbd_feed(KEY_BACK, 1), INPUT_ERR_FULL);
    CHECK_EQ(nlog, 0u);
    qcore.policy = INPUT_DROP_OLDEST;
    CHECK_EQ(input_kbd_feed(KEY_BACK, 1), INPUT_DROPPED_OLDEST);
    CHECK_EQ(nlog, 1u);
    /* A modifier makes no event and drops nothing. */
    CHECK_EQ(input_kbd_feed(KEY_SHIFT, 1), 0);
    CHECK_EQ(nlog, 1u);
    input_queue_init(&qcore.queue);
    CHECK_EQ(input_kbd_feed(KEY_BACK, 0), 0);
    CHECK_EQ(nlog, 2u);
}

TEST(status_names)
{
    CHECK(strcmp(input_kbd_status_name(INPUT_KBD_OFF), "off") == 0);
    CHECK(strcmp(input_kbd_status_name(INPUT_KBD_ACTIVE), "active") == 0);
    CHECK(strcmp(input_kbd_status_name(INPUT_KBD_LOST), "lost") == 0);
    CHECK(strcmp(input_kbd_status_name(INPUT_KBD_ABSENT), "absent") == 0);
    CHECK(strcmp(input_kbd_status_name(99), "unknown") == 0);
}

TEST(a_refused_loss_push_stays_pending)
{
    hold_two_named_keys();
    refuse_pushes = 1;
    go_lost();
    CHECK_EQ(nlog, 2u);
    step(10);
    CHECK_EQ(nlog, 4u);
    check_ev(2, INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_LOST);
    check_ev(3, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_LOST);
}

TEST(a_refused_press_goes_out_before_the_next_key)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    model_key(KEY_A, 1);
    refuse_pushes = 1;
    step(10);
    CHECK_EQ(nlog, 0u);
    step(10);
    CHECK_EQ(nlog, 2u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
    check_ev(1, INPUT_EV_CHAR, 'a', 0);
}

TEST(a_refused_release_goes_out_before_the_next_key)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    step(10);
    CHECK_EQ(nlog, 1u);
    model_key(KEY_BACK, 0);
    model_key(KEY_SELECT, 1);
    refuse_pushes = 1;
    step(10);
    CHECK_EQ(nlog, 1u);
    step(10);
    CHECK_EQ(nlog, 3u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_RELEASE);
    check_ev(2, INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_PRESS);
}

TEST(order_holds_across_refusals)
{
    unsigned i;

    reset();
    CHECK_EQ(start(0), 0);
    settle();
    model_key(KEY_BACK, 1);
    model_key(KEY_SELECT, 1);
    model_key(KEY_BACK, 0);
    model_key(KEY_A, 1);
    for (i = 0; i < 3; i++) {
        refuse_pushes = 1;
        step(10);
    }
    steps(3);
    CHECK_EQ(nlog, 4u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_PRESS);
    check_ev(2, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_RELEASE);
    check_ev(3, INPUT_EV_CHAR, 'a', 0);
}

TEST(a_fed_press_refused_after_the_room_check_goes_out_once)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    refuse_pushes = 1;
    CHECK_EQ(input_kbd_feed(KEY_BACK, 1), 0);
    CHECK_EQ(nlog, 0u);
    /* A retry sends the kept press, and the held key makes no second one. */
    CHECK_EQ(input_kbd_feed(KEY_BACK, 1), 0);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
    steps(3);
    CHECK_EQ(nlog, 1u);
}

TEST(a_fed_release_follows_its_refused_press)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    refuse_pushes = 1;
    CHECK_EQ(input_kbd_feed(KEY_BACK, 1), 0);
    CHECK_EQ(nlog, 0u);
    CHECK_EQ(input_kbd_feed(KEY_BACK, 0), 0);
    CHECK_EQ(nlog, 2u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_RELEASE);
}

TEST(a_feed_refused_beforehand_changes_nothing)
{
    reset();
    CHECK_EQ(start(0), 0);
    settle();
    input_kbd_set_tap(tap);
    no_room = 1;
    CHECK_EQ(input_kbd_feed(KEY_BACK, 1), INPUT_ERR_FULL);
    CHECK_EQ(input_kbd_feed(KEY_BACK, 0), INPUT_ERR_FULL);
    CHECK_EQ(ntap, 0u);
    no_room = 0;
    CHECK_EQ(nlog, 0u);
    CHECK_EQ(input_kbd_feed(KEY_BACK, 1), 0);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS);
    input_kbd_set_tap(NULL);
}
