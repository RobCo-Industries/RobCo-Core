#include <stdint.h>

#include <robco/gpio.h>
#include <robco/gpiox.h>
#include <robco/i2c.h>
#include <robco/input.h>
#include <robco/irq.h>
#include <robco/klibc.h>
#include <robco/tick.h>
#include <robco/timer.h>
#include <robco/uart.h>
#include <robco/uart_mini.h>

#define TICK_HZ         100
#define DEBOUNCE_MS     20

static const char *type_name(unsigned type)
{
    switch (type) {
    case INPUT_EV_KEY:  return "key";
    case INPUT_EV_DIAL: return "dial";
    case INPUT_EV_CHAR: return "char";
    case INPUT_EV_SWITCH: return "switch";
    default:            return "unknown";
    }
}

static const char *source_name(unsigned src)
{
    switch (src) {
    case INPUT_SRC_GPIO:   return "gpio";
    case INPUT_SRC_SERIAL: return "serial";
    case INPUT_SRC_SCRIPT: return "script";
    case INPUT_SRC_GPIOX:  return "gpiox";
    default:               return "unknown";
    }
}

static void print_event(const input_event_t *ev)
{
    const char *name = ev->type == INPUT_EV_KEY ? input_key_name(ev->code) : 0;

    k_printf("@RC stage=controls ev=event type=%s src=%s code=",
             type_name(ev->type), source_name(ev->source));
    if (name) {
        k_printf("%s", name);
    } else {
        k_printf("%u", (unsigned)ev->code);
    }
    k_printf(" value=%d t_ms=%u", (int)ev->value, (unsigned)ev->t_ms);
    if (ev->type == INPUT_EV_KEY) {
        k_printf(" down=%d", input_key_down(ev->code) ? 1 : 0);
    }
    k_printf("\n");
}

/*
 * Tick timing since the last "ticks": the longest gap between two tick
 * callbacks, and the spread of their lateness against the tick's grid,
 * both in us. The guest samples the GPIO lines on these callbacks.
 */
static volatile uint32_t tick_last_lo, tick_gap_max, tick_ref;
static volatile int32_t tick_late_min, tick_late_max;
static volatile int tick_fresh = 1;

static void tick_timing(void)
{
    uint32_t now = timer_now_lo();
    /* A constant plus this callback's lateness: count * period is the grid. */
    uint32_t off = now - tick_count() * (1000000u / TICK_HZ);
    int32_t late;

    if (tick_fresh) {
        tick_ref = off;
        tick_late_min = 0;
        tick_late_max = 0;
        tick_gap_max = 0;
        tick_fresh = 0;
    } else if (now - tick_last_lo > tick_gap_max) {
        tick_gap_max = now - tick_last_lo;
    }
    tick_last_lo = now;
    late = (int32_t)(off - tick_ref);
    if (late < tick_late_min) {
        tick_late_min = late;
    }
    if (late > tick_late_max) {
        tick_late_max = late;
    }
}

/*
 * Project commands on the script channel. "totals" answers
 * "dial0=<n> dial1=<n> dial2=<n> dial3=<n> dropped=<n>". "ticks" answers
 * "count=<n> missed=<n> maxgap=<us> jitter=<us>": tick_count(),
 * tick_missed() and the tick timing above since the last "ticks".
 * "state" answers "switch0=<n> xpad=<status> lost=<n>": the switch
 * position, -1 while none is known, the expander backend's status and
 * its lost count. "xdetach" and "xattach" detach and attach the
 * expander, so a test can make every read fail; each answers "rc=<n>".
 * Unknown commands answer err.
 */
static int script_command(int argc, char *argv[], input_script_reply_t *reply, void *ctx)
{
    char line[96];

    (void)argc;
    (void)ctx;
    if (k_strcmp(argv[0], "totals") == 0) {
        k_snprintf(line, sizeof(line), "dial0=%d dial1=%d dial2=%d dial3=%d dropped=%u",
                   (int)input_dial_total(0), (int)input_dial_total(1),
                   (int)input_dial_total(2), (int)input_dial_total(3), input_dropped());
        reply->write(line);
        return 0;
    }
    if (k_strcmp(argv[0], "state") == 0) {
        k_snprintf(line, sizeof(line), "switch0=%d xpad=%s lost=%u", input_switch_pos(0),
                   input_gpiox_status_name(input_gpiox_status()), input_gpiox_lost_count());
        reply->write(line);
        return 0;
    }
    if (k_strcmp(argv[0], "xdetach") == 0) {
        k_snprintf(line, sizeof(line), "rc=%d", gpiox_detach(0));
        reply->write(line);
        return 0;
    }
    if (k_strcmp(argv[0], "xattach") == 0) {
        k_snprintf(line, sizeof(line), "rc=%d", gpiox_attach(0, CONTROLS_XPAD_ADDR));
        reply->write(line);
        return 0;
    }
    if (k_strcmp(argv[0], "ticks") == 0) {
        k_snprintf(line, sizeof(line), "count=%u missed=%u maxgap=%u jitter=%u",
                   (unsigned)tick_count(), (unsigned)tick_missed(), (unsigned)tick_gap_max,
                   (unsigned)(tick_late_max - tick_late_min));
        reply->write(line);
        tick_fresh = 1;
        return 0;
    }
    reply->reason = "unknown command";
    return -1;
}

void robco_main(void)
{
    input_event_t ev;
    int mini, gpio, script, i2c, attach, xstart;
    int dial[4];

    uart_init(115200);
    k_printf("\n@RC stage=controls ev=boot\n");

    mini = uart_mini_init(115200);
    irq_init();
    tick_init(TICK_HZ);
    tick_register(tick_timing);
    irq_cpu_enable();

    input_init();
    dial[0] = input_gpio_add_dial(CONTROLS_PIN_LIST_A, CONTROLS_PIN_LIST_B,
                                  CONTROLS_PIN_LIST_PUSH, 4);
    dial[1] = input_gpio_add_dial(CONTROLS_PIN_SUB_A, CONTROLS_PIN_SUB_B, INPUT_GPIO_NO_PIN, 4);
    dial[2] = input_gpio_add_dial(CONTROLS_PIN_TUNE_A, CONTROLS_PIN_TUNE_B, INPUT_GPIO_NO_PIN, 4);
    dial[3] = input_gpio_add_dial(CONTROLS_PIN_VOL_A, CONTROLS_PIN_VOL_B, INPUT_GPIO_NO_PIN, 4);
    gpio = input_gpio_start(TICK_HZ, DEBOUNCE_MS);
    /* The expander: every call is made, also when the attach failed. */
    i2c = i2c_init(100000);
    attach = gpiox_attach(0, CONTROLS_XPAD_ADDR);
    input_gpiox_add_switch(CONTROLS_XPIN_MODE, CONTROLS_MODE_POSITIONS);
    input_gpiox_add_button(CONTROLS_XPIN_LIGHT, INPUT_KEY_LIGHT);
    input_gpiox_add_button(CONTROLS_XPIN_POWER, INPUT_KEY_POWER);
    xstart = input_gpiox_start(0, 20, 40);
    script = input_script_start();
    input_script_set_handler(script_command, 0);
    k_printf("@RC stage=controls ev=init mini=%d dial0=%d dial1=%d dial2=%d dial3=%d gpio=%d "
             "script=%d\n", mini, dial[0], dial[1], dial[2], dial[3], gpio, script);

    /* The guard decides within about 100 ms of tick time. */
    while (input_gpio_status() == INPUT_GPIO_CHECKING) {
        timer_delay_ms(1);
    }
    k_printf("@RC stage=controls ev=gpio status=%s\n",
             input_gpio_status_name(input_gpio_status()));
    k_printf("@RC stage=controls ev=xpad i2c=%d attach=%d start=%d status=%s switch=%d\n",
             i2c, attach, xstart, input_gpiox_status_name(input_gpiox_status()),
             input_switch_pos(0));
    k_printf("@RC stage=controls ev=ready\n");
    uart_mini_puts("ready\n");

    for (;;) {
        if (input_wait(&ev, 1000)) {
            print_event(&ev);
        }
    }
}
