#include <stdint.h>

#include <robco/input.h>

/*
 * One-of-N decoder. Each sample is a mask with one bit per position.
 * The first sample with exactly one line active sets the position at
 * once. After that a new position must hold for `stable` samples in a
 * row. Any other sample breaks the run. No line or several lines active
 * keep the last position.
 */

void input_sel_init(input_sel_t *s, unsigned positions, unsigned stable_samples)
{
    if (positions < 2) {
        positions = 2;
    }
    if (positions > INPUT_SWITCH_POSITIONS) {
        positions = INPUT_SWITCH_POSITIONS;
    }
    if (stable_samples < 1) {
        stable_samples = 1;
    }
    if (stable_samples > 255) {
        stable_samples = 255;
    }
    s->positions = (uint8_t)positions;
    s->stable = (uint8_t)stable_samples;
    s->count = 0;
    s->first = 1;
    s->pos = INPUT_SWITCH_NONE;
    s->cand = INPUT_SWITCH_NONE;
}

int input_sel_feed(input_sel_t *s, uint32_t active_mask)
{
    uint32_t mask = active_mask;
    int first = s->first;
    int p = 0;

    if (s->positions < 32) {
        mask &= ((uint32_t)1 << s->positions) - 1;
    }
    s->first = 0;
    /* Exactly one bit set. */
    if (mask == 0 || (mask & (mask - 1)) != 0) {
        s->cand = INPUT_SWITCH_NONE;
        s->count = 0;
        return INPUT_SWITCH_NONE;
    }
    while (!(mask & 1)) {
        mask >>= 1;
        p++;
    }
    if (first) {
        s->pos = (int8_t)p;
        return p;
    }
    if (p == s->pos) {
        s->cand = INPUT_SWITCH_NONE;
        s->count = 0;
        return INPUT_SWITCH_NONE;
    }
    if (p != s->cand) {
        s->cand = (int8_t)p;
        s->count = 0;
    }
    s->count++;
    if (s->count < s->stable) {
        return INPUT_SWITCH_NONE;
    }
    s->pos = (int8_t)p;
    s->cand = INPUT_SWITCH_NONE;
    s->count = 0;
    return p;
}
