#include <stdint.h>

#include <robco/gpiox.h>
#include <robco/input.h>
#include <robco/timer.h>

/*
 * Buttons and a one-of-N switch on the input port of one PCA9554, read
 * from input_poll() once every period. The backend never writes to the
 * chip. A line reads 0 while its contact is closed.
 *
 * The read at the start is the first sample: the switch takes its
 * position at once, and a button that reads pressed there is not armed.
 * A button that is not armed counts as released until one read of 1 on
 * its line, so a line shorted to ground gives no press.
 *
 * A failed read feeds the switch decoder a sample with no line and leaves
 * the buttons alone. INPUT_GPIOX_LOST_READS failed reads in a row make the
 * backend lost: the status changes, the lost count goes up, then each
 * pressed button gets a release. While lost it reads every
 * INPUT_GPIOX_RETRY_MS. The first good read makes it active again with
 * every button released and not armed, and the switch needs its full run
 * of equal reads.
 */

typedef struct {
    uint8_t pin;
    uint8_t code;
} xbutton_t;

static xbutton_t buttons[GPIOX_PINS];
static unsigned nbuttons;
static uint32_t used;           /* pins taken, bit per pin */
static int has_switch;
static unsigned sw_first;
static unsigned sw_positions;

static input_debounce_t deb;
static input_sel_t sel;
static uint32_t armed;          /* bit per button index */
static unsigned chip_index;
static uint32_t period;
static uint32_t last_ms;
static unsigned fails;
static unsigned lost_count;
static int status = INPUT_GPIOX_OFF;
static int started;

static void push(uint8_t type, uint16_t code, int32_t value)
{
    input_event_t e;

    e.type = type;
    e.source = INPUT_SRC_GPIOX;
    e.code = code;
    e.value = value;
    e.t_ms = 0;
    input_push(&e);
}

static void push_edges(uint32_t mask, int32_t value)
{
    unsigned i;

    for (i = 0; i < nbuttons; i++) {
        if (mask & ((uint32_t)1 << i)) {
            push(INPUT_EV_KEY, buttons[i].code, value);
        }
    }
}

int input_gpiox_add_button(unsigned pin, unsigned code)
{
    if (started) {
        return INPUT_ERR_STATE;
    }
    if (pin >= GPIOX_PINS || code == INPUT_KEY_NONE || code >= INPUT_KEY_COUNT ||
        (used & ((uint32_t)1 << pin))) {
        return INPUT_ERR_ARG;
    }
    for (unsigned i = 0; i < nbuttons; i++) {
        if (buttons[i].code == code) {
            return INPUT_ERR_ARG;
        }
    }
    buttons[nbuttons].pin = (uint8_t)pin;
    buttons[nbuttons].code = (uint8_t)code;
    nbuttons++;
    used |= (uint32_t)1 << pin;
    return 0;
}

int input_gpiox_add_switch(unsigned first_pin, unsigned positions)
{
    uint32_t lines;

    if (started) {
        return INPUT_ERR_STATE;
    }
    if (positions < 2 || positions > GPIOX_PINS || first_pin >= GPIOX_PINS ||
        first_pin + positions - 1 >= GPIOX_PINS) {
        return INPUT_ERR_ARG;
    }
    if (has_switch) {
        return INPUT_ERR_SPACE;
    }
    lines = (((uint32_t)1 << positions) - 1) << first_pin;
    if (used & lines) {
        return INPUT_ERR_ARG;
    }
    used |= lines;
    sw_first = first_pin;
    sw_positions = positions;
    has_switch = 1;
    return 0;
}

static void feed_switch(uint32_t active)
{
    int p;

    if (!has_switch) {
        return;
    }
    p = input_sel_feed(&sel, active);
    if (p != INPUT_SWITCH_NONE) {
        push(INPUT_EV_SWITCH, 0, p);
    }
}

/* One good read. */
static void sample(uint8_t bits)
{
    uint32_t levels = 0, pressed, released;
    unsigned i;

    for (i = 0; i < nbuttons; i++) {
        uint32_t bit = (uint32_t)1 << i;
        int high = (bits >> buttons[i].pin) & 1;

        if (!(armed & bit)) {
            if (high) {
                armed |= bit;
            }
            levels |= bit;      /* released */
        } else if (high) {
            levels |= bit;
        }
    }
    input_debounce_feed(&deb, levels, &pressed, &released);
    push_edges(pressed, INPUT_PRESS);
    push_edges(released, INPUT_RELEASE);
    feed_switch(((uint32_t)~bits >> sw_first) & (((uint32_t)1 << sw_positions) - 1));
}

static void go_lost(void)
{
    uint32_t held = deb.state;

    status = INPUT_GPIOX_LOST;
    lost_count++;
    push_edges(held, INPUT_RELEASE);
    input_debounce_init(&deb, deb.stable, deb.active_low);
    armed = 0;
}

static void gpiox_poll(void)
{
    uint32_t now = timer_now_ms();
    uint32_t wait = status == INPUT_GPIOX_LOST ? INPUT_GPIOX_RETRY_MS : period;
    uint8_t bits;

    if (status != INPUT_GPIOX_ACTIVE && status != INPUT_GPIOX_LOST) {
        return;
    }
    if (now - last_ms < wait) {
        return;
    }
    last_ms = now;
    if (gpiox_read_port(chip_index, &bits) < 0) {
        feed_switch(0);
        if (status == INPUT_GPIOX_ACTIVE && ++fails >= INPUT_GPIOX_LOST_READS) {
            go_lost();
        }
        return;
    }
    fails = 0;
    status = INPUT_GPIOX_ACTIVE;
    sample(bits);
}

int input_gpiox_start(unsigned chip, uint32_t period_ms, unsigned debounce_ms)
{
    uint8_t bits;
    unsigned samples;

    if (started) {
        return INPUT_ERR_STATE;
    }
    if (chip >= GPIOX_MAX_CHIPS || period_ms == 0 || period_ms > INPUT_GPIOX_PERIOD_MAX_MS) {
        return INPUT_ERR_ARG;
    }
    if (gpiox_read_port(chip, &bits) < 0) {
        status = INPUT_GPIOX_ABSENT;
        return INPUT_ERR_NO_CHIP;
    }
    if (input_add_poller(gpiox_poll) != 0) {
        status = INPUT_GPIOX_OFF;
        return INPUT_ERR_SPACE;
    }
    /* Rounded up without a sum that could wrap. */
    samples = debounce_ms / period_ms + (debounce_ms % period_ms != 0);
    if (samples < 1) {
        samples = 1;
    }
    if (samples > 255) {
        samples = 255;
    }
    input_debounce_init(&deb, samples, nbuttons ? ((uint32_t)1 << nbuttons) - 1 : 0);
    input_sel_init(&sel, sw_positions, INPUT_GPIOX_SWITCH_SAMPLES);
    chip_index = chip;
    period = period_ms;
    armed = 0;
    fails = 0;
    lost_count = 0;
    started = 1;
    status = INPUT_GPIOX_ACTIVE;
    last_ms = timer_now_ms();
    sample(bits);
    return 0;
}

int input_gpiox_status(void)
{
    return status;
}

const char *input_gpiox_status_name(int st)
{
    switch (st) {
    case INPUT_GPIOX_OFF:    return "off";
    case INPUT_GPIOX_ACTIVE: return "active";
    case INPUT_GPIOX_LOST:   return "lost";
    case INPUT_GPIOX_ABSENT: return "absent";
    default:                 return "unknown";
    }
}

unsigned input_gpiox_lost_count(void)
{
    return lost_count;
}
