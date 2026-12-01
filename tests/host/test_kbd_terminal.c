#include <stdint.h>
#include <string.h>

#include <robco/input.h>
#include <robco/kbd.h>

#include "rc_test.h"

#define K_SHIFT 31u
#define K_CTRL  65u
#define K_LAYER 66u

static kbd_map_t map;
static input_event_t e;

static void fresh(void)
{
    kbd_map_init(&map, kbd_terminal_layout, 0, 0, 0);
}

/* Press `key` on a fresh map with `mod` held, or 0 for none. Returns
 * what kbd_map_key() returned, with the event in `e`. */
static int press_with(unsigned mod, unsigned key)
{
    fresh();
    if (mod != 0)
        kbd_map_key(&map, mod, 1, 0, &e);
    memset(&e, 0xee, sizeof(e));
    return kbd_map_key(&map, key, 1, 0, &e);
}

static int sends_key(unsigned mod, unsigned key, unsigned code)
{
    return press_with(mod, key) == 1 && e.type == INPUT_EV_KEY && e.code == code &&
           e.value == INPUT_PRESS;
}

static int sends_char(unsigned mod, unsigned key, unsigned c)
{
    return press_with(mod, key) == 1 && e.type == INPUT_EV_CHAR && e.code == c;
}

/* The event a press gives as one number: -1 for none, a character, or
 * 0x100 | code for a named key. */
static int what(unsigned mod, unsigned key)
{
    if (press_with(mod, key) != 1)
        return -1;
    return e.type == INPUT_EV_KEY ? (int)(0x100u | e.code) : (int)e.code;
}

TEST(every_printable_character_is_reachable)
{
    unsigned char seen[128];
    unsigned key, c, missing = 0;

    memset(seen, 0, sizeof(seen));
    for (key = 1; key <= KBD_KEYS; key++) {
        if (press_with(0, key) == 1 && e.type == INPUT_EV_CHAR && e.code < 128)
            seen[e.code] = 1;
        if (press_with(K_SHIFT, key) == 1 && e.type == INPUT_EV_CHAR && e.code < 128)
            seen[e.code] = 1;
    }
    for (c = 0x20; c <= 0x7e; c++) {
        if (!seen[c]) {
            RC_FAIL("character 0x%02x is not reachable", c);
            missing++;
        }
    }
    CHECK_EQ(missing, 0);
}

TEST(every_needed_event_is_reachable)
{
    static const struct {
        unsigned char key, ctrl;
    } ctrl_letters[] = {
        { 22, 1 }, { 36, 2 }, { 34, 3 }, { 24, 4 }, { 14, 5 },
        { 25, 6 }, { 29, 11 }, { 37, 14 }, { 51, 15 }, { 52, 16 },
    };
    unsigned i;

    /* Enter and erase. */
    CHECK(sends_key(0, 64, INPUT_KEY_SELECT));
    CHECK(sends_key(0, 45, INPUT_KEY_BACK));
    CHECK(sends_key(0, 56, INPUT_KEY_BACK));
    /* Arrows, with the layer key. */
    CHECK(sends_key(K_LAYER, 19, INPUT_KEY_UP));
    CHECK(sends_key(K_LAYER, 28, INPUT_KEY_LEFT));
    CHECK(sends_key(K_LAYER, 29, INPUT_KEY_DOWN));
    CHECK(sends_key(K_LAYER, 61, INPUT_KEY_RIGHT));
    CHECK(sends_key(74, 19, INPUT_KEY_UP));
    /* Function keys. */
    CHECK(sends_key(0, 47, INPUT_KEY_F1));
    CHECK(sends_key(0, 48, INPUT_KEY_F2));
    CHECK(sends_key(0, 49, INPUT_KEY_F3));
    CHECK(sends_key(K_SHIFT, 47, INPUT_KEY_F4));
    CHECK(sends_key(73, 47, INPUT_KEY_F4));
    /* Control characters. */
    CHECK(sends_char(0, 46, 1));
    CHECK(sends_char(0, 75, 3));
    CHECK(sends_char(0, 76, 5));
    CHECK(sends_char(0, 11, 9));
    /* Ctrl with a letter, from both Ctrl keys. */
    for (i = 0; i < sizeof(ctrl_letters) / sizeof(ctrl_letters[0]); i++) {
        if (!sends_char(K_CTRL, ctrl_letters[i].key, ctrl_letters[i].ctrl))
            RC_FAIL("ctrl with key %u does not send %u", ctrl_letters[i].key,
                    ctrl_letters[i].ctrl);
        if (!sends_char(77, ctrl_letters[i].key, ctrl_letters[i].ctrl))
            RC_FAIL("ctrl 77 with key %u does not send %u", ctrl_letters[i].key,
                    ctrl_letters[i].ctrl);
    }
}

static const struct {
    unsigned char key;
    const char *legend;
} expected[] = {
    { 1, "` ~" },  { 2, "1 !" },  { 3, "2 @" },  { 4, "3 #" },  { 5, "4 $" },
    { 6, "5 %" },  { 7, "6 ^" },  { 8, "7 &" },  { 9, "8 *" },
    { 11, "TAB" }, { 12, "Q" },   { 13, "W" },   { 14, "E" },   { 15, "R" },
    { 16, "T" },   { 17, "Y" },   { 18, "U" },   { 19, "I" },
    { 21, "LOCK" }, { 22, "A" },  { 23, "S" },   { 24, "D" },   { 25, "F" },
    { 26, "G" },   { 27, "H" },   { 28, "J" },   { 29, "K" },
    { 31, "SHIFT" }, { 32, "Z" }, { 33, "X" },   { 34, "C" },   { 35, "V" },
    { 36, "B" },   { 37, "N" },   { 38, "M" },   { 39, ", <" },
    { 41, "9 (" }, { 42, "0 )" }, { 43, "- _" }, { 44, "= +" }, { 45, "BACK" },
    { 46, "HOME" }, { 47, "FN1" }, { 48, "FN2" }, { 49, "FN3" },
    { 51, "O" },   { 52, "P" },   { 53, "[ {" }, { 54, "] }" }, { 55, "\\ |" },
    { 56, "ESC" },
    { 61, "L" },   { 62, "; :" }, { 63, "' \"" }, { 64, "RETURN" }, { 65, "CTRL" },
    { 66, "ALT" }, { 67, "SPACE" },
    { 71, ". >" }, { 72, "/ ?" }, { 73, "SHIFT" }, { 74, "ALT" }, { 75, "STOP" },
    { 76, "END" }, { 77, "CTRL" },
};

TEST(each_key_keeps_its_position)
{
    unsigned i;

    CHECK_EQ(sizeof(expected) / sizeof(expected[0]), 65);
    for (i = 0; i < sizeof(expected) / sizeof(expected[0]); i++) {
        const char *got = kbd_terminal_legend(expected[i].key);

        if (got == NULL || strcmp(got, expected[i].legend) != 0)
            RC_FAIL("key %u: legend \"%s\", expected \"%s\"", expected[i].key,
                    got ? got : "(null)", expected[i].legend);
    }
}

TEST(empty_positions_send_nothing)
{
    static const unsigned char empty[] = { 10, 20, 30, 40, 50, 57, 58, 59, 60, 68, 69, 70, 78,
                                           79, 80 };
    unsigned i;

    for (i = 0; i < sizeof(empty); i++) {
        const kbd_key_t *k = &kbd_terminal_layout[empty[i] - 1];

        CHECK_EQ(k->base, KBD_NONE);
        CHECK_EQ(k->shift, KBD_NONE);
        CHECK_EQ(k->layer, KBD_NONE);
        CHECK(kbd_terminal_legend(empty[i]) == NULL);
        if (press_with(0, empty[i]) != 0)
            RC_FAIL("empty key %u sends an event", empty[i]);
    }
    CHECK(kbd_terminal_legend(0) == NULL);
    CHECK(kbd_terminal_legend(81) == NULL);
}

TEST(the_board_is_eight_rows_by_nine_columns)
{
    kbd_plan_t plan;
    unsigned key, row, col;

    CHECK(kbd_terminal.layout == kbd_terminal_layout);
    CHECK_EQ(kbd_terminal.rows, 8);
    CHECK_EQ(kbd_terminal.cols, 9);
    CHECK_EQ(kbd_terminal.lamp_col, 9);
    CHECK_EQ(kbd_plan_attach(kbd_terminal.rows, kbd_terminal.cols, kbd_terminal.lamp_col, &plan),
             0);
    for (key = 1; key <= KBD_KEYS; key++) {
        if (kbd_terminal_legend(key) == NULL)
            continue;
        CHECK_EQ(kbd_key_pos(key, &row, &col), 0);
        if (col >= kbd_terminal.cols)
            RC_FAIL("key %u sits in column %u", key, col);
    }
}

TEST(the_keys_are_65)
{
    unsigned key, legends = 0, shift = 0, ctrl = 0, layer = 0, lock = 0;

    for (key = 1; key <= KBD_KEYS; key++) {
        uint16_t b = kbd_terminal_layout[key - 1].base;

        if (kbd_terminal_legend(key) != NULL)
            legends++;
        if (b == KBD_MOD(KBD_MOD_SHIFT))
            shift++;
        if (b == KBD_MOD(KBD_MOD_CTRL))
            ctrl++;
        if (b == KBD_MOD(KBD_MOD_LAYER))
            layer++;
        if (b == KBD_MOD(KBD_MOD_LOCK))
            lock++;
    }
    CHECK_EQ(legends, 65);
    CHECK_EQ(shift, 2);
    CHECK_EQ(ctrl, 2);
    CHECK_EQ(layer, 2);
    CHECK_EQ(lock, 1);
}

TEST(named_keys_ignore_the_modifiers)
{
    static const unsigned char same[] = { 45, 56, 64, 46, 75, 76, 48, 49 };
    unsigned i;
    int plain;

    for (i = 0; i < sizeof(same); i++) {
        plain = what(0, same[i]);
        CHECK(plain != -1);
        if (what(K_SHIFT, same[i]) != plain)
            RC_FAIL("key %u differs with Shift", same[i]);
        if (what(K_CTRL, same[i]) != plain)
            RC_FAIL("key %u differs with Ctrl", same[i]);
        if (what(K_LAYER, same[i]) != plain)
            RC_FAIL("key %u differs with the layer key", same[i]);
    }
    plain = what(0, 47);
    CHECK(what(K_SHIFT, 47) != plain);
    CHECK_EQ(what(K_CTRL, 47), plain);
    CHECK_EQ(what(K_LAYER, 47), plain);
}
