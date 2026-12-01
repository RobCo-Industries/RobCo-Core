#include <stdint.h>

#include <robco/i2c.h>
#include <robco/input.h>
#include <robco/irq.h>
#include <robco/kbd.h>
#include <robco/klibc.h>
#include <robco/tick.h>
#include <robco/timer.h>
#include <robco/uart.h>
#include <robco/uart_mini.h>

#define TICK_HZ         100
#define DELAY_MS        500
#define RATE_MS         150

#if defined(KBD_DEMO_REPEAT_CHARS) && KBD_DEMO_REPEAT_CHARS
#define KBD_FLAGS       KBD_REPEAT_CHARS
#else
#define KBD_FLAGS       0
#endif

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
    case INPUT_SRC_GPIO:     return "gpio";
    case INPUT_SRC_SERIAL:   return "serial";
    case INPUT_SRC_SCRIPT:   return "script";
    case INPUT_SRC_GPIOX:    return "gpiox";
    case INPUT_SRC_KEYBOARD: return "kbd";
    default:                 return "unknown";
    }
}

static void print_event(const input_event_t *ev)
{
    const char *name = ev->type == INPUT_EV_KEY ? input_key_name(ev->code) : 0;

    k_printf("@RC stage=kbd ev=event type=%s src=%s code=",
             type_name(ev->type), source_name(ev->source));
    if (name) {
        k_printf("%s", name);
    } else {
        k_printf("%u", (unsigned)ev->code);
    }
    k_printf(" value=%d t_ms=%u\n", (int)ev->value, (unsigned)ev->t_ms);
}

/*
 * Project commands on the script channel. "state" answers
 * "kbd=<status> lock=<0|1>": the keyboard backend's status and its lock.
 * Unknown commands answer err.
 */
static int script_command(int argc, char *argv[], input_script_reply_t *reply, void *ctx)
{
    char line[48];

    (void)argc;
    (void)ctx;
    if (k_strcmp(argv[0], "state") == 0) {
        k_snprintf(line, sizeof(line), "kbd=%s lock=%d",
                   input_kbd_status_name(input_kbd_status()), input_kbd_lock());
        reply->write(line);
        return 0;
    }
    reply->reason = "unknown command";
    return -1;
}

void robco_main(void)
{
    input_event_t ev;
    int i2c, start;
    uint32_t t0, t1;

    uart_init(115200);
    k_printf("\n@RC stage=kbd ev=boot\n");

    uart_mini_init(115200);
    irq_init();
    tick_init(TICK_HZ);
    irq_cpu_enable();

    input_init();
    i2c = i2c_init(100000);
    t0 = timer_now_ms();
    start = input_kbd_start(&kbd_terminal, DELAY_MS, RATE_MS, KBD_FLAGS);
    t1 = timer_now_ms();
    input_script_start();
    input_script_set_handler(script_command, 0);

    k_printf("@RC stage=kbd ev=kbd i2c=%d attach=%d start=%d status=%s ms=%u\n",
             i2c, input_kbd_attach_rc(), start, input_kbd_status_name(input_kbd_status()),
             (unsigned)(t1 - t0));
    k_printf("@RC stage=kbd ev=ready\n");
    uart_mini_puts("ready\n");

    for (;;) {
        if (input_wait(&ev, 1000)) {
            print_event(&ev);
        }
    }
}
