/* Expander input backend on a fake port, clock and queue. */
#include <stdint.h>

#include <robco/gpiox.h>
#include <robco/input.h>
#include <robco/timer.h>

#include "rc_test.h"

#include "../../src/drv/input_gpiox.c"

#define PERIOD      20
#define DEBOUNCE    40
#define LIGHT_PIN   5
#define POWER_PIN   6
#define LOG_MAX     64

static uint8_t port = 0xff;
static int port_rc;
static unsigned reads;
static uint32_t now_ms;
static void (*poller)(void);
static int poller_full;
static input_core_t qcore;
static input_event_t ev_log[LOG_MAX];
static int ev_status[LOG_MAX];
static unsigned nlog;

int gpiox_read_port(unsigned chip, uint8_t *bits)
{
    (void)chip;
    reads++;
    if (port_rc < 0) {
        return port_rc;
    }
    *bits = port;
    return 0;
}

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
    if (nlog < LOG_MAX) {
        ev_log[nlog] = *ev;
        ev_status[nlog] = input_gpiox_status();
        nlog++;
    }
    return input_core_push(&qcore, ev, 0);
}

static void reset(void)
{
    nbuttons = 0;
    used = 0;
    has_switch = 0;
    sw_first = 0;
    sw_positions = 0;
    armed = 0;
    fails = 0;
    lost_count = 0;
    status = INPUT_GPIOX_OFF;
    started = 0;
    port = 0xff;
    port_rc = 0;
    reads = 0;
    now_ms = 1000;
    poller = 0;
    poller_full = 0;
    nlog = 0;
    input_core_init(&qcore);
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
        step(PERIOD);
    }
}

static void pin_low(unsigned pin)
{
    port &= (uint8_t)~(1u << pin);
}

static void pin_high(unsigned pin)
{
    port |= (uint8_t)(1u << pin);
}

/* Lines 0 to 4 high but `pos`, the buttons as they are. */
static void set_pos(int pos)
{
    port |= 0x1f;
    if (pos >= 0) {
        pin_low((unsigned)pos);
    }
}

static void setup(void)
{
    CHECK_EQ(input_gpiox_add_switch(0, 5), 0);
    CHECK_EQ(input_gpiox_add_button(LIGHT_PIN, INPUT_KEY_LIGHT), 0);
    CHECK_EQ(input_gpiox_add_button(POWER_PIN, INPUT_KEY_POWER), 0);
}

static void start_ok(void)
{
    setup();
    CHECK_EQ(input_gpiox_start(0, PERIOD, DEBOUNCE), 0);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_ACTIVE);
}

static void check_ev(unsigned i, unsigned type, unsigned code, int32_t value)
{
    CHECK(i < nlog);
    if (i >= nlog) {
        return;
    }
    CHECK_EQ(ev_log[i].type, type);
    CHECK_EQ(ev_log[i].source, INPUT_SRC_GPIOX);
    CHECK_EQ(ev_log[i].code, code);
    CHECK_EQ(ev_log[i].value, value);
}

TEST(add_button_errors)
{
    reset();
    CHECK_EQ(input_gpiox_add_button(GPIOX_PINS, INPUT_KEY_LIGHT), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_add_button(5, INPUT_KEY_NONE), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_add_button(5, INPUT_KEY_COUNT), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_add_button(5, INPUT_KEY_LIGHT), 0);
    CHECK_EQ(input_gpiox_add_button(5, INPUT_KEY_POWER), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_add_switch(0, 5), 0);
    CHECK_EQ(input_gpiox_add_button(4, INPUT_KEY_POWER), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_start(0, PERIOD, DEBOUNCE), 0);
    CHECK_EQ(input_gpiox_add_button(7, INPUT_KEY_POWER), INPUT_ERR_STATE);
}

TEST(add_switch_errors)
{
    reset();
    CHECK_EQ(input_gpiox_add_switch(0, 1), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_add_switch(4, 5), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_add_button(2, INPUT_KEY_LIGHT), 0);
    CHECK_EQ(input_gpiox_add_switch(0, 5), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_add_switch(3, 5), 0);
    CHECK_EQ(input_gpiox_add_switch(0, 2), INPUT_ERR_SPACE);
    reset();
    CHECK_EQ(input_gpiox_add_switch(0, 5), 0);
    CHECK_EQ(input_gpiox_start(0, PERIOD, DEBOUNCE), 0);
    CHECK_EQ(input_gpiox_add_switch(5, 2), INPUT_ERR_STATE);
}

TEST(start_errors)
{
    reset();
    setup();
    CHECK_EQ(input_gpiox_start(GPIOX_MAX_CHIPS, PERIOD, DEBOUNCE), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_start(0, 0, DEBOUNCE), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_start(0, INPUT_GPIOX_PERIOD_MAX_MS + 1, DEBOUNCE), INPUT_ERR_ARG);
    CHECK_EQ(reads, 0u);
    CHECK_EQ(input_gpiox_start(0, INPUT_GPIOX_PERIOD_MAX_MS, DEBOUNCE), 0);
    CHECK_EQ(input_gpiox_start(0, PERIOD, DEBOUNCE), INPUT_ERR_STATE);
}

TEST(start_failed_read)
{
    reset();
    setup();
    port_rc = GPIOX_ERR_DETACHED;
    CHECK_EQ(input_gpiox_start(0, PERIOD, DEBOUNCE), INPUT_ERR_NO_CHIP);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_ABSENT);
    CHECK(poller == 0);
    CHECK_EQ(reads, 1u);
    steps(10);
    CHECK_EQ(reads, 1u);
    port_rc = 0;
    CHECK_EQ(input_gpiox_start(0, PERIOD, DEBOUNCE), 0);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_ACTIVE);
    CHECK(poller != 0);
}

TEST(start_no_poller_slot)
{
    reset();
    setup();
    poller_full = 1;
    CHECK_EQ(input_gpiox_start(0, PERIOD, DEBOUNCE), INPUT_ERR_SPACE);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_OFF);
    CHECK_EQ(nlog, 0u);
}

TEST(start_reads_at_once)
{
    reset();
    set_pos(2);
    start_ok();
    CHECK_EQ(input_core_switch_pos(&qcore, 0), 2);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_SWITCH, 0, 2);
    CHECK_EQ(reads, 1u);
}

TEST(start_no_switch_line)
{
    reset();
    start_ok();
    CHECK_EQ(nlog, 0u);
    CHECK_EQ(input_core_switch_pos(&qcore, 0), INPUT_SWITCH_NONE);
    set_pos(1);
    steps(2);
    CHECK_EQ(nlog, 0u);
    steps(1);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_SWITCH, 0, 1);
}

TEST(period)
{
    reset();
    start_ok();
    step(PERIOD - 1);
    CHECK_EQ(reads, 1u);
    step(1);
    CHECK_EQ(reads, 2u);
    step(10);
    step(9);
    CHECK_EQ(reads, 2u);
    step(1);
    CHECK_EQ(reads, 3u);
    step(500);
    CHECK_EQ(reads, 4u);
    step(0);
    CHECK_EQ(reads, 4u);
}

TEST(button_debounce)
{
    reset();
    start_ok();
    pin_low(LIGHT_PIN);
    steps(1);
    pin_high(LIGHT_PIN);
    steps(3);
    CHECK_EQ(nlog, 0u);
    pin_low(LIGHT_PIN);
    steps(1);
    CHECK_EQ(nlog, 0u);
    steps(1);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_LIGHT, INPUT_PRESS);
    CHECK(input_hold_down(&qcore.hold, INPUT_KEY_LIGHT));
    pin_high(LIGHT_PIN);
    steps(1);
    CHECK_EQ(nlog, 1u);
    steps(1);
    CHECK_EQ(nlog, 2u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_LIGHT, INPUT_RELEASE);
}

TEST(button_low_at_start)
{
    reset();
    pin_low(POWER_PIN);
    start_ok();
    steps(10);
    CHECK_EQ(nlog, 0u);
    CHECK_EQ(input_hold_down(&qcore.hold, INPUT_KEY_POWER), 0);
    pin_high(POWER_PIN);
    steps(1);
    pin_low(POWER_PIN);
    steps(2);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_POWER, INPUT_PRESS);
    pin_high(POWER_PIN);
    steps(2);
    CHECK_EQ(nlog, 2u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_POWER, INPUT_RELEASE);
}

TEST(switch_moves)
{
    reset();
    set_pos(0);
    start_ok();
    CHECK_EQ(nlog, 1u);
    set_pos(3);
    steps(2);
    CHECK_EQ(nlog, 1u);
    steps(1);
    CHECK_EQ(nlog, 2u);
    check_ev(1, INPUT_EV_SWITCH, 0, 3);
    steps(5);
    CHECK_EQ(nlog, 2u);
    set_pos(-1);
    steps(5);
    pin_low(1);
    pin_low(2);
    steps(5);
    set_pos(3);
    steps(5);
    CHECK_EQ(nlog, 2u);
    CHECK_EQ(input_core_switch_pos(&qcore, 0), 3);
}

TEST(failed_read_breaks_run)
{
    reset();
    set_pos(0);
    start_ok();
    set_pos(4);
    steps(2);
    port_rc = GPIOX_ERR_BUS;
    steps(1);
    port_rc = 0;
    steps(2);
    CHECK_EQ(nlog, 1u);
    steps(1);
    CHECK_EQ(nlog, 2u);
    check_ev(1, INPUT_EV_SWITCH, 0, 4);
}

TEST(four_failed_reads)
{
    reset();
    start_ok();
    port_rc = GPIOX_ERR_BUS;
    steps(INPUT_GPIOX_LOST_READS - 1);
    port_rc = 0;
    steps(1);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_ACTIVE);
    CHECK_EQ(nlog, 0u);
    CHECK_EQ(input_gpiox_lost_count(), 0u);
    port_rc = GPIOX_ERR_BUS;
    steps(INPUT_GPIOX_LOST_READS - 1);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_ACTIVE);
}

/* Started at position 1 with light held and its press seen. */
static void held_light(void)
{
    reset();
    set_pos(1);
    start_ok();
    pin_low(LIGHT_PIN);
    steps(2);
    CHECK_EQ(nlog, 2u);
    check_ev(1, INPUT_EV_KEY, INPUT_KEY_LIGHT, INPUT_PRESS);
}

TEST(five_failed_reads)
{
    held_light();
    port_rc = GPIOX_ERR_BUS;
    steps(INPUT_GPIOX_LOST_READS - 1);
    CHECK_EQ(nlog, 2u);
    steps(1);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_LOST);
    CHECK_EQ(input_gpiox_lost_count(), 1u);
    CHECK_EQ(nlog, 3u);
    check_ev(2, INPUT_EV_KEY, INPUT_KEY_LIGHT, INPUT_LOST);
    CHECK_EQ(ev_status[2], INPUT_GPIOX_LOST);
    CHECK_EQ(input_hold_down(&qcore.hold, INPUT_KEY_LIGHT), 0);
    CHECK_EQ(input_core_switch_pos(&qcore, 0), 1);
}

/* Events wait ahead of the press when the backend goes lost. The
 * consumer still reads the press, then INPUT_LOST, not a release. */
TEST(lost_behind_queued_events)
{
    input_event_t e, old;
    unsigned i;
    int got_press = 0, got_lost = 0;

    reset();
    set_pos(1);
    start_ok();
    nlog = 0;
    input_core_init(&qcore);
    old.type = INPUT_EV_CHAR;
    old.source = INPUT_SRC_SERIAL;
    old.value = 0;
    old.t_ms = 0;
    for (i = 0; i < 5; i++) {
        old.code = (uint16_t)('a' + i);
        input_core_push(&qcore, &old, 0);
    }
    pin_low(POWER_PIN);
    steps(2);
    port_rc = GPIOX_ERR_BUS;
    steps(INPUT_GPIOX_LOST_READS);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_LOST);
    CHECK_EQ(input_queue_count(&qcore.queue), 7u);
    for (i = 0; i < 5; i++) {
        CHECK_EQ(input_queue_pop(&qcore.queue, &e), 1);
        CHECK_EQ(e.type, INPUT_EV_CHAR);
    }
    CHECK_EQ(input_queue_pop(&qcore.queue, &e), 1);
    got_press = e.type == INPUT_EV_KEY && e.code == INPUT_KEY_POWER && e.value == INPUT_PRESS;
    CHECK(got_press);
    CHECK_EQ(input_queue_pop(&qcore.queue, &e), 1);
    got_lost = e.type == INPUT_EV_KEY && e.code == INPUT_KEY_POWER && e.value == INPUT_LOST;
    CHECK(got_lost);
    CHECK_EQ(input_queue_pop(&qcore.queue, &e), 0);
    CHECK_EQ(input_hold_down(&qcore.hold, INPUT_KEY_POWER), 0);
}

TEST(while_lost)
{
    unsigned n, i;

    held_light();
    port_rc = GPIOX_ERR_BUS;
    steps(INPUT_GPIOX_LOST_READS);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_LOST);
    n = reads;
    for (i = 0; i < INPUT_GPIOX_RETRY_MS / PERIOD - 1; i++) {
        step(PERIOD);
    }
    CHECK_EQ(reads, n);
    step(PERIOD);
    CHECK_EQ(reads, n + 1);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_LOST);
}

TEST(back)
{
    held_light();
    port_rc = GPIOX_ERR_BUS;
    steps(INPUT_GPIOX_LOST_READS);
    CHECK_EQ(nlog, 3u);
    set_pos(3);
    port_rc = 0;
    step(INPUT_GPIOX_RETRY_MS);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_ACTIVE);
    steps(1);
    CHECK_EQ(nlog, 3u);
    steps(1);
    CHECK_EQ(nlog, 4u);
    check_ev(3, INPUT_EV_SWITCH, 0, 3);
    steps(5);
    CHECK_EQ(nlog, 4u);
    pin_high(LIGHT_PIN);
    steps(1);
    pin_low(LIGHT_PIN);
    steps(2);
    CHECK_EQ(nlog, 5u);
    check_ev(4, INPUT_EV_KEY, INPUT_KEY_LIGHT, INPUT_PRESS);
    CHECK_EQ(input_gpiox_lost_count(), 1u);
}

TEST(lost_nothing_held)
{
    reset();
    start_ok();
    port_rc = GPIOX_ERR_BUS;
    steps(INPUT_GPIOX_LOST_READS);
    CHECK_EQ(input_gpiox_status(), INPUT_GPIOX_LOST);
    CHECK_EQ(nlog, 0u);
}

TEST(status_names)
{
    CHECK_STR(input_gpiox_status_name(INPUT_GPIOX_OFF), "off");
    CHECK_STR(input_gpiox_status_name(INPUT_GPIOX_ACTIVE), "active");
    CHECK_STR(input_gpiox_status_name(INPUT_GPIOX_LOST), "lost");
    CHECK_STR(input_gpiox_status_name(INPUT_GPIOX_ABSENT), "absent");
    CHECK_STR(input_gpiox_status_name(99), "unknown");
}

/* Debounce count after a start with one button, for a period and a time. */
static unsigned samples_for(uint32_t period_ms, unsigned debounce_ms)
{
    reset();
    CHECK_EQ(input_gpiox_add_button(LIGHT_PIN, INPUT_KEY_LIGHT), 0);
    CHECK_EQ(input_gpiox_start(0, period_ms, debounce_ms), 0);
    return deb.stable;
}

TEST(debounce_samples)
{
    CHECK_EQ(samples_for(20, 0), 1u);
    CHECK_EQ(samples_for(20, 1), 1u);
    CHECK_EQ(samples_for(20, 40), 2u);
    CHECK_EQ(samples_for(20, 41), 3u);
    CHECK_EQ(samples_for(20, 5100), 255u);
    CHECK_EQ(samples_for(20, 5101), 255u);
    CHECK_EQ(samples_for(1, 255), 255u);
    CHECK_EQ(samples_for(1, 256), 255u);
    CHECK_EQ(samples_for(20, UINT32_MAX), 255u);
    CHECK_EQ(samples_for(INPUT_GPIOX_PERIOD_MAX_MS, UINT32_MAX), 255u);
}

TEST(add_button_duplicate_code)
{
    reset();
    CHECK_EQ(input_gpiox_add_button(LIGHT_PIN, INPUT_KEY_LIGHT), 0);
    CHECK_EQ(input_gpiox_add_button(POWER_PIN, INPUT_KEY_LIGHT), INPUT_ERR_ARG);
    CHECK_EQ(input_gpiox_add_button(7, INPUT_KEY_POWER), 0);
    CHECK_EQ(input_gpiox_start(0, PERIOD, DEBOUNCE), 0);
    pin_low(POWER_PIN);
    steps(3);
    CHECK_EQ(nlog, 0u);
    pin_low(LIGHT_PIN);
    steps(3);
    CHECK_EQ(nlog, 1u);
    check_ev(0, INPUT_EV_KEY, INPUT_KEY_LIGHT, INPUT_PRESS);
}
