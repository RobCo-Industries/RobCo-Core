/* GPIO input backend on fake pins: the stuck-line guard and four dials. */
#include <stdint.h>

#include <robco/gpio.h>
#include <robco/input.h>
#include <robco/irq.h>
#include <robco/tick.h>

#include "rc_test.h"

#include "../../src/drv/input_gpio.c"

#define HZ          100
#define DEBOUNCE_MS 20
#define GUARD       10      /* samples of the guard at HZ */
#define PUSH_PIN    16

static const unsigned dial_pins[4][2] = { { 23, 24 }, { 17, 27 }, { 5, 6 }, { 22, 26 } };

static int level[GPIO_PIN_COUNT];
static void (*sampler)(void);
static input_core_t qcore;

int gpio_read(unsigned pin)
{
    return pin < GPIO_PIN_COUNT ? level[pin] : -1;
}

int gpio_set_function(unsigned pin, unsigned fn)
{
    (void)pin;
    (void)fn;
    return 0;
}

int gpio_set_pull(unsigned pin, unsigned pull)
{
    (void)pin;
    (void)pull;
    return 0;
}

int irq_ready(void)
{
    return 1;
}

int tick_init(uint32_t hz)
{
    (void)hz;
    return 0;
}

int tick_register(void (*fn)(void))
{
    sampler = fn;
    return 0;
}

int input_push(const input_event_t *ev)
{
    return input_core_push(&qcore, ev, 0);
}

static void reset(void)
{
    unsigned i;

    nbuttons = 0;
    ndials = 0;
    active_low = 0;
    started = 0;
    status = INPUT_GPIO_OFF;
    sampler = 0;
    for (i = 0; i < GPIO_PIN_COUNT; i++) {
        level[i] = 0;
    }
    input_core_init(&qcore);
}

static void run(unsigned n)
{
    while (n--) {
        sampler();
    }
}

static void set_dial(unsigned d, int a, int b)
{
    level[dial_pins[d][0]] = a;
    level[dial_pins[d][1]] = b;
}

/* Four dials with their lines high, started and past the guard. */
static void four_dials_active(void)
{
    unsigned d;

    reset();
    for (d = 0; d < 4; d++) {
        CHECK_EQ(input_gpio_add_dial(dial_pins[d][0], dial_pins[d][1], INPUT_GPIO_NO_PIN, 4), 0);
        set_dial(d, 1, 1);
    }
    CHECK_EQ(input_gpio_start(HZ, DEBOUNCE_MS), 0);
    run(GUARD);
    CHECK_EQ(input_gpio_status(), INPUT_GPIO_ACTIVE);
    CHECK_EQ(input_queue_count(&qcore.queue), 0);
}

/* One state per sample, from rest (1, 1). */
static void turn(unsigned d, int cw)
{
    static const int seq[4][2] = { { 1, 0 }, { 0, 0 }, { 0, 1 }, { 1, 1 } };
    unsigned i;

    for (i = 0; i < 4; i++) {
        const int *s = seq[cw ? i : (2 - i + 4) % 4];

        set_dial(d, s[0], s[1]);
        run(1);
    }
}

TEST(guard_push_held_dial_high)
{
    input_event_t e;

    reset();
    CHECK_EQ(input_gpio_add_dial(23, 24, PUSH_PIN, 4), 0);
    set_dial(0, 1, 1);
    CHECK_EQ(input_gpio_start(HZ, DEBOUNCE_MS), 0);
    run(GUARD);
    CHECK_EQ(input_gpio_status(), INPUT_GPIO_ACTIVE);
    CHECK_EQ(input_queue_count(&qcore.queue), 1);
    CHECK_EQ(input_queue_pop(&qcore.queue, &e), 1);
    CHECK_EQ(e.type, INPUT_EV_KEY);
    CHECK_EQ(e.code, INPUT_KEY_DIAL_PUSH);
    CHECK_EQ(e.value, INPUT_PRESS);
}

TEST(guard_push_and_dial_low)
{
    reset();
    CHECK_EQ(input_gpio_add_dial(23, 24, PUSH_PIN, 4), 0);
    CHECK_EQ(input_gpio_start(HZ, DEBOUNCE_MS), 0);
    run(GUARD);
    CHECK_EQ(input_gpio_status(), INPUT_GPIO_DISABLED_STUCK);
    run(5);
    CHECK_EQ(input_queue_count(&qcore.queue), 0);
}

TEST(guard_one_button_no_dial)
{
    reset();
    CHECK_EQ(input_gpio_add_button(5, INPUT_KEY_UP, 0, GPIO_PULL_UP), 0);
    CHECK_EQ(input_gpio_start(HZ, DEBOUNCE_MS), 0);
    run(GUARD);
    CHECK_EQ(input_gpio_status(), INPUT_GPIO_DISABLED_STUCK);
}

TEST(guard_four_dials_no_button)
{
    unsigned d;

    reset();
    for (d = 0; d < 4; d++) {
        CHECK_EQ(input_gpio_add_dial(dial_pins[d][0], dial_pins[d][1], INPUT_GPIO_NO_PIN, 4), 0);
    }
    CHECK_EQ(input_gpio_start(HZ, DEBOUNCE_MS), 0);
    run(GUARD);
    CHECK_EQ(input_gpio_status(), INPUT_GPIO_ACTIVE);
}

TEST(guard_one_dial_line_high_once)
{
    reset();
    CHECK_EQ(input_gpio_add_dial(23, 24, PUSH_PIN, 4), 0);
    CHECK_EQ(input_gpio_start(HZ, DEBOUNCE_MS), 0);
    run(4);
    level[24] = 1;
    run(1);
    level[24] = 0;
    run(GUARD - 5);
    CHECK_EQ(input_gpio_status(), INPUT_GPIO_ACTIVE);
}

TEST(guard_one_button_released)
{
    reset();
    CHECK_EQ(input_gpio_add_button(5, INPUT_KEY_UP, 0, GPIO_PULL_UP), 0);
    CHECK_EQ(input_gpio_add_button(6, INPUT_KEY_DOWN, 0, GPIO_PULL_UP), 0);
    CHECK_EQ(input_gpio_add_dial(23, 24, INPUT_GPIO_NO_PIN, 4), 0);
    level[6] = 1;
    CHECK_EQ(input_gpio_start(HZ, DEBOUNCE_MS), 0);
    run(GUARD);
    CHECK_EQ(input_gpio_status(), INPUT_GPIO_ACTIVE);
}

TEST(four_dials_register)
{
    unsigned d;

    reset();
    for (d = 0; d < 4; d++) {
        CHECK_EQ(input_gpio_add_dial(dial_pins[d][0], dial_pins[d][1], INPUT_GPIO_NO_PIN, 4), 0);
    }
    CHECK_EQ(input_gpio_add_dial(2, 3, INPUT_GPIO_NO_PIN, 4), INPUT_ERR_SPACE);
}

TEST(detent_on_dial_3)
{
    input_event_t e;

    four_dials_active();
    turn(3, 1);
    CHECK_EQ(input_queue_count(&qcore.queue), 1);
    CHECK_EQ(input_queue_pop(&qcore.queue, &e), 1);
    CHECK_EQ(e.type, INPUT_EV_DIAL);
    CHECK_EQ(e.code, 3);
    CHECK_EQ(e.value, 1);
    CHECK_EQ(input_core_dial_total(&qcore, 0), 0);
    CHECK_EQ(input_core_dial_total(&qcore, 1), 0);
    CHECK_EQ(input_core_dial_total(&qcore, 2), 0);
    CHECK_EQ(input_core_dial_total(&qcore, 3), 1);
}

TEST(detent_back_on_dial_2)
{
    input_event_t e;

    four_dials_active();
    turn(2, 0);
    CHECK_EQ(input_queue_count(&qcore.queue), 1);
    CHECK_EQ(input_queue_pop(&qcore.queue, &e), 1);
    CHECK_EQ(e.type, INPUT_EV_DIAL);
    CHECK_EQ(e.code, 2);
    CHECK_EQ(e.value, -1);
    CHECK_EQ(input_core_dial_total(&qcore, 0), 0);
    CHECK_EQ(input_core_dial_total(&qcore, 1), 0);
    CHECK_EQ(input_core_dial_total(&qcore, 2), -1);
    CHECK_EQ(input_core_dial_total(&qcore, 3), 0);
}
