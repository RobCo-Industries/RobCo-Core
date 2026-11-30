#include <stddef.h>
#include <stdint.h>

#include <robco/input.h>
#include <robco/kbd.h>
#include <robco/timer.h>

/*
 * A key matrix keyboard on a TCA8418, read from input_poll() once every
 * KBD_POLL_MS, through the keymap engine. Events carry INPUT_SRC_KEYBOARD.
 *
 * A round reads INT_STAT and clears every flag it read but K_INT. So an
 * overflow during the drain sets the flag again and the next round sees
 * it. On an overflow every held named key gets INPUT_LOST first. On a key or overflow flag it reads up to KBD_FIFO
 * events, asking input_room(1) before each one, so a full queue leaves
 * events in the chip. The room check is only a hint: an interrupt can take
 * the last slot before the push. A key event the push refuses waits with
 * the loss events and goes out first, in order, and the round stops there. Then it clears K_INT, which the chip
 * keeps while the FIFO holds an event. After a round the
 * lamp follows the lock. The repeat runs on every call, in every status
 * but off, and a repeat the queue refuses is dropped: it changes no state.
 *
 * The guard: for KBD_GUARD_MS after each attach, every chip event is
 * read and dropped before the keymap sees it. The guard ends only in a
 * round at or after its end time that sees the FIFO empty. A round that a
 * pending loss event, a full queue or a bus error stops keeps it. A key
 * held across the start of a later image never types, and its release
 * matches no press.
 *
 * A loss event is never dropped: an INPUT_LOST event leaves the waiting
 * list only once its push succeeded, and the list goes out in order before
 * any other keyboard event. While one waits no event leaves the FIFO and
 * the feed refuses.
 *
 * The keymap is never ahead of the queue. A feed that sees no room or a
 * waiting event refuses before the tap and the keymap. A fed key event
 * the push refuses after that waits like a chip event, and the feed
 * returns 0.
 *
 * KBD_LOST_POLLS failed rounds in a row make the backend lost: the status
 * changes, then every held named key gets INPUT_LOST. While lost, with no
 * loss event waiting, it tries an attach every KBD_RETRY_MS. While absent it never touches the bus.
 * input_kbd_feed() types through the same path in every started status.
 */

static kbd_map_t ikbd_map;
static kbd_board_t ikbd_board;      /* a copy: the caller's board may go away */
static int ikbd_status = INPUT_KBD_OFF;
static int ikbd_started;
static int ikbd_attach_result;
static uint32_t ikbd_last_ms;       /* the last round, or the last attach try */
static uint32_t ikbd_guard_end;     /* chip events before this time are dropped */
static unsigned ikbd_fails;
static int ikbd_lamp_level;         /* the lock level the lamp shows */
static int ikbd_guarding;           /* 1 from an attach to the round that empties the FIFO */
/* One refused key event at most: a round stops at it and reads no more
 * while one waits, and a feed keeps one only with the list empty. */
#define IKBD_PEND_REFUSED_KEYS  1u
#define IKBD_PEND_MAX   (KBD_MAP_LOST_MAX + IKBD_PEND_REFUSED_KEYS)
static input_event_t ikbd_pend[IKBD_PEND_MAX];  /* events the queue refused, in order */
static unsigned ikbd_pend_head, ikbd_pend_n;
static void (*ikbd_tap)(unsigned key, int down);

static int ikbd_push(input_event_t *e)
{
    e->source = INPUT_SRC_KEYBOARD;
    return input_push(e);
}

/* Moves the waiting events to the front of the buffer. */
static void ikbd_compact(void)
{
    unsigned i, left = ikbd_pend_n - ikbd_pend_head;

    for (i = 0; i < left; i++) {
        ikbd_pend[i] = ikbd_pend[ikbd_pend_head + i];
    }
    ikbd_pend_head = 0;
    ikbd_pend_n = left;
}

/* Adds an event to the end of the waiting list. */
static void ikbd_keep(const input_event_t *e)
{
    ikbd_compact();
    if (ikbd_pend_n < IKBD_PEND_MAX) {
        ikbd_pend[ikbd_pend_n++] = *e;
    }
}

/* The keymap, the push. Returns the push's result, or 0 for no event.
 * With keep set, an event the push refuses joins the waiting list. */
static int ikbd_deliver(unsigned key, int down, int keep)
{
    input_event_t e;
    int r;

    if (kbd_map_key(&ikbd_map, key, down, timer_now_ms(), &e)) {
        r = ikbd_push(&e);
        if (r < 0 && keep) {
            ikbd_keep(&e);
        }
        return r;
    }
    return 0;
}

/* Pushes the waiting events in order. One leaves only once its push
 * succeeded. Returns 1 while any is left. */
static int ikbd_flush(void)
{
    while (ikbd_pend_head < ikbd_pend_n && input_room(1) &&
           ikbd_push(&ikbd_pend[ikbd_pend_head]) >= 0) {
        ikbd_pend_head++;
    }
    if (ikbd_pend_head < ikbd_pend_n) {
        return 1;
    }
    ikbd_pend_head = ikbd_pend_n = 0;
    return 0;
}

/* Every held named key gets INPUT_LOST, kept until the queue takes it. */
static void ikbd_release_all(void)
{
    input_event_t lost[KBD_MAP_LOST_MAX];
    unsigned n = kbd_map_release_all(&ikbd_map, lost);
    unsigned i;

    for (i = 0; i < n; i++) {
        ikbd_keep(&lost[i]);
    }
    ikbd_flush();
}

static int ikbd_attach(void)
{
    ikbd_attach_result = kbd_attach(ikbd_board.rows, ikbd_board.cols, ikbd_board.lamp_col);
    if (ikbd_attach_result < 0) {
        return ikbd_attach_result;
    }
    ikbd_guard_end = timer_now_ms() + KBD_GUARD_MS;
    ikbd_guarding = 1;
    ikbd_fails = 0;
    ikbd_lamp_level = 0;    /* the attach leaves the lamp off */
    return 0;
}

/* One round of reads. Returns 0, or a negative value when a transfer failed. */
static int ikbd_round(uint32_t now)
{
    uint8_t flags;
    unsigned i, key;
    int down, r;
    int emptied = 0;    /* 1 once this round has seen the FIFO empty */

    if (kbd_status(&flags) < 0) {
        return -1;
    }
    /* Every flag but K_INT is cleared before its work, so a flag that comes
     * back during the drain stays set for the next round. */
    if ((flags & ~KBD_INT_K) != 0 && kbd_clear((uint8_t)(flags & ~KBD_INT_K)) < 0) {
        return -1;
    }
    if (flags & KBD_INT_OVR_FLOW) {
        ikbd_release_all();
    }
    if (!(flags & (KBD_INT_K | KBD_INT_OVR_FLOW))) {
        emptied = 1;    /* K_INT stays set while the FIFO holds an event */
    } else if (!ikbd_flush()) {
        /* In the guard, one read more than the FIFO holds sees it empty. */
        for (i = 0; i <= KBD_FIFO; i++) {
            int guard = ikbd_guarding;

            if (!guard && !input_room(1)) {
                break;
            }
            r = kbd_next(&key, &down);
            if (r < 0) {
                return -1;
            }
            if (r == 0) {
                emptied = 1;
                break;
            }
            if (ikbd_tap) {
                ikbd_tap(key, down);
            }
            if (!guard && ikbd_deliver(key, down, 1) < 0) {
                break;
            }
        }
    }
    /* The chip keeps K_INT while the FIFO holds an event, so this clear
     * hides nothing. */
    if ((flags & KBD_INT_K) && kbd_clear(KBD_INT_K) < 0) {
        return -1;
    }
    if (emptied && (int32_t)(now - ikbd_guard_end) >= 0) {
        ikbd_guarding = 0;  /* the FIFO was emptied at or after the guard's end */
    }
    if (ikbd_board.lamp_col != KBD_NO_LAMP && kbd_map_lock(&ikbd_map) != ikbd_lamp_level) {
        if (kbd_lamp(kbd_map_lock(&ikbd_map)) < 0) {
            return -1;
        }
        ikbd_lamp_level = kbd_map_lock(&ikbd_map);
    }
    return 0;
}

static void ikbd_poll(void)
{
    uint32_t now = timer_now_ms();
    input_event_t e;

    if (!ikbd_started) {
        return;
    }
    ikbd_flush();
    if (ikbd_status == INPUT_KBD_ACTIVE && now - ikbd_last_ms >= KBD_POLL_MS) {
        ikbd_last_ms = now;
        if (ikbd_round(now) < 0) {
            if (++ikbd_fails >= KBD_LOST_POLLS) {
                ikbd_status = INPUT_KBD_LOST;
                ikbd_release_all();
            }
        } else {
            ikbd_fails = 0;
        }
    } else if (ikbd_status == INPUT_KBD_LOST && ikbd_pend_n == 0 &&
               now - ikbd_last_ms >= KBD_RETRY_MS) {
        ikbd_last_ms = now;
        if (ikbd_attach() == 0) {
            ikbd_status = INPUT_KBD_ACTIVE;
        }
    }
    if (ikbd_pend_n == 0 && kbd_map_tick(&ikbd_map, now, &e) && input_room(1)) {
        ikbd_push(&e);
    }
}

int input_kbd_start(const kbd_board_t *board, uint32_t delay_ms, uint32_t rate_ms, unsigned flags)
{
    kbd_plan_t plan;

    if (ikbd_started) {
        return INPUT_ERR_STATE;
    }
    if (board == NULL || board->layout == NULL ||
        kbd_plan_attach(board->rows, board->cols, board->lamp_col, &plan) < 0) {
        return INPUT_ERR_ARG;
    }
    if (input_add_poller(ikbd_poll) != 0) {
        ikbd_status = INPUT_KBD_OFF;
        return INPUT_ERR_SPACE;
    }
    ikbd_board = *board;
    kbd_map_init(&ikbd_map, board->layout, delay_ms, rate_ms, flags & KBD_REPEAT_CHARS);
    ikbd_started = 1;
    input_script_set_kbd(input_kbd_feed);
    ikbd_last_ms = timer_now_ms();
    if (ikbd_attach() < 0) {
        ikbd_status = INPUT_KBD_ABSENT;
        return INPUT_ERR_NO_CHIP;
    }
    ikbd_status = INPUT_KBD_ACTIVE;
    return 0;
}

int input_kbd_feed(unsigned key, int down)
{
    int r;

    if (!ikbd_started) {
        return INPUT_ERR_STATE;
    }
    if (key < 1 || key > KBD_KEYS) {
        return INPUT_ERR_ARG;
    }
    if (ikbd_flush() || !input_room(1)) {
        return INPUT_ERR_FULL;
    }
    down = down ? 1 : 0;
    if (ikbd_tap) {
        ikbd_tap(key, down);
    }
    r = ikbd_deliver(key, down, 1);
    return r < 0 ? 0 : r;   /* a refused event waits: it is not lost */
}

void input_kbd_set_tap(void (*fn)(unsigned key, int down))
{
    ikbd_tap = fn;
}

int input_kbd_status(void)
{
    return ikbd_status;
}

const char *input_kbd_status_name(int status)
{
    switch (status) {
    case INPUT_KBD_OFF:    return "off";
    case INPUT_KBD_ACTIVE: return "active";
    case INPUT_KBD_LOST:   return "lost";
    case INPUT_KBD_ABSENT: return "absent";
    default:               return "unknown";
    }
}

int input_kbd_attach_rc(void)
{
    return ikbd_attach_result;
}

int input_kbd_lock(void)
{
    return ikbd_started ? kbd_map_lock(&ikbd_map) : 0;
}
