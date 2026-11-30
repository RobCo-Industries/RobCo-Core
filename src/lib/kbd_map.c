#include <stddef.h>
#include <stdint.h>

#include <robco/input.h>
#include <robco/kbd.h>

/*
 * Keymap engine: key numbers going down and up become characters and
 * named keys, with Shift, Ctrl, a layer key, a lock and key repeat. Pure:
 * the caller passes the time.
 */

#define KIND_MASK   0xff00u
#define KIND_CHAR   0x0000u
#define KIND_KEY    0x0100u
#define KIND_MOD    0x0200u

/* What a held position sent, in sent[]: a character, a named key, or a
 * modifier. 0 while the position is up. */
#define SENT_MOD(m) ((uint16_t)(KIND_MOD | (m)))

static void ev_set(input_event_t *e, unsigned type, unsigned code, int32_t value)
{
    e->type = (uint8_t)type;
    e->source = 0;
    e->code = (uint16_t)code;
    e->value = value;
    e->t_ms = 0;
}

static int is_lower(unsigned c)
{
    return c >= 'a' && c <= 'z';
}

static int is_letter(unsigned c)
{
    return is_lower(c) || (c >= 'A' && c <= 'Z');
}

static int repeat_on(const kbd_map_t *m)
{
    return m->delay_ms != 0 && m->rate_ms != 0;
}

static void repeat_start(kbd_map_t *m, unsigned key, uint32_t now_ms)
{
    m->rep_key = (uint8_t)key;
    m->rep_next_ms = now_ms + m->delay_ms;
}

static void clear_held(kbd_map_t *m)
{
    unsigned i;

    for (i = 0; i < KBD_KEYS; i++)
        m->sent[i] = 0;
    for (i = 0; i < INPUT_KEY_COUNT; i++)
        m->named[i] = 0;
    m->shift = 0;
    m->ctrl = 0;
    m->layer = 0;
    m->rep_key = 0;
    m->rep_next_ms = 0;
}

void kbd_map_init(kbd_map_t *m, const kbd_key_t *layout, uint32_t delay_ms, uint32_t rate_ms,
                  unsigned flags)
{
    if (m == NULL)
        return;
    clear_held(m);
    m->layout = layout;
    m->delay_ms = delay_ms;
    m->rate_ms = rate_ms;
    m->lock = 0;
    m->flags = (uint8_t)flags;
}

/* The entry to send for a press, or KBD_NONE. */
static unsigned pick(const kbd_map_t *m, const kbd_key_t *k)
{
    unsigned v;
    int shifted;

    if (m->layer != 0)
        return k->layer;
    shifted = (m->shift != 0) != (m->lock != 0 && is_lower(k->base));
    v = shifted ? k->shift : k->base;
    if (m->ctrl != 0 && (v & KIND_MASK) == KIND_CHAR && v != KBD_NONE) {
        if (is_letter(v)) {
            v &= 0x1fu;
            if (v == 8)
                return KBD_KEY(INPUT_KEY_BACK);
            if (v == 10 || v == 13)
                return KBD_KEY(INPUT_KEY_SELECT);
        } else if (v >= 0x20u) {
            return KBD_NONE;
        }
    }
    return v;
}

static int press(kbd_map_t *m, unsigned key, uint32_t now_ms, input_event_t *out)
{
    const kbd_key_t *k = &m->layout[key - 1];
    unsigned v;

    if ((k->base & KIND_MASK) == KIND_MOD) {
        switch (k->base & 0xffu) {
        case KBD_MOD_SHIFT:
            m->shift++;
            break;
        case KBD_MOD_CTRL:
            m->ctrl++;
            break;
        case KBD_MOD_LAYER:
            m->layer++;
            break;
        case KBD_MOD_LOCK:
            m->lock = (uint8_t)!m->lock;
            break;
        default:
            break;
        }
        m->sent[key - 1] = SENT_MOD(k->base & 0xffu);
        return 0;
    }

    v = pick(m, k);
    if ((v & KIND_MASK) == KIND_CHAR) {
        if (v == KBD_NONE || v > 0x7eu)
            return 0;
        ev_set(out, INPUT_EV_CHAR, v, 0);
        m->sent[key - 1] = (uint16_t)v;
        if (m->flags & KBD_REPEAT_CHARS)
            repeat_start(m, key, now_ms);
        else
            m->rep_key = 0;
        return 1;
    }
    if ((v & KIND_MASK) == KIND_KEY) {
        unsigned code = v & 0xffu;

        if (code == 0 || code >= INPUT_KEY_COUNT)
            return 0;
        m->sent[key - 1] = (uint16_t)v;
        if (m->named[code]++ != 0)
            return 0;
        ev_set(out, INPUT_EV_KEY, code, INPUT_PRESS);
        repeat_start(m, key, now_ms);
        return 1;
    }
    return 0;   /* a modifier in shift or layer, or an unknown kind */
}

static int release(kbd_map_t *m, unsigned key, input_event_t *out)
{
    unsigned s = m->sent[key - 1];
    int n = 0;

    m->sent[key - 1] = 0;
    if (m->rep_key == key)
        m->rep_key = 0;
    if ((s & KIND_MASK) == KIND_MOD) {
        switch (s & 0xffu) {
        case KBD_MOD_SHIFT:
            m->shift--;
            break;
        case KBD_MOD_CTRL:
            m->ctrl--;
            break;
        case KBD_MOD_LAYER:
            m->layer--;
            break;
        default:
            break;
        }
    } else if ((s & KIND_MASK) == KIND_KEY) {
        unsigned code = s & 0xffu;

        if (--m->named[code] == 0) {
            ev_set(out, INPUT_EV_KEY, code, INPUT_RELEASE);
            n = 1;
        }
    }
    return n;
}

int kbd_map_key(kbd_map_t *m, unsigned key, int down, uint32_t now_ms, input_event_t *out)
{
    if (m == NULL || out == NULL || m->layout == NULL || key < 1 || key > KBD_KEYS)
        return 0;
    if (down) {
        if (m->sent[key - 1] != 0)
            return 0;
        return press(m, key, now_ms, out);
    }
    if (m->sent[key - 1] == 0)
        return 0;
    return release(m, key, out);
}

int kbd_map_tick(kbd_map_t *m, uint32_t now_ms, input_event_t *out)
{
    unsigned s;

    if (m == NULL || out == NULL || m->rep_key == 0 || !repeat_on(m))
        return 0;
    if ((int32_t)(now_ms - m->rep_next_ms) < 0)
        return 0;
    s = m->sent[m->rep_key - 1];
    if ((s & KIND_MASK) == KIND_KEY)
        ev_set(out, INPUT_EV_KEY, s & 0xffu, INPUT_REPEAT);
    else
        ev_set(out, INPUT_EV_CHAR, s, INPUT_REPEAT);
    m->rep_next_ms = now_ms + m->rate_ms;
    return 1;
}

unsigned kbd_map_release_all(kbd_map_t *m, input_event_t *out)
{
    unsigned code, n = 0;

    if (m == NULL)
        return 0;
    for (code = 1; code < INPUT_KEY_COUNT; code++) {
        if (m->named[code] != 0 && out != NULL)
            ev_set(&out[n++], INPUT_EV_KEY, code, INPUT_LOST);
    }
    clear_held(m);
    return n;
}

int kbd_map_lock(const kbd_map_t *m)
{
    return m != NULL && m->lock != 0;
}
