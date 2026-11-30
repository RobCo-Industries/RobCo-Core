#include <stdint.h>
#include <string.h>

#include <robco/input.h>
#include <robco/kbd.h>

#include "rc_test.h"

static kbd_key_t layout[KBD_KEYS];
static kbd_map_t map;
static input_event_t e;

static void set(unsigned key, uint16_t base, uint16_t shift, uint16_t layer)
{
    layout[key - 1].base = base;
    layout[key - 1].shift = shift;
    layout[key - 1].layer = layer;
}

static void setup(unsigned flags, uint32_t delay, uint32_t rate)
{
    memset(layout, 0, sizeof(layout));
    set(1, 'a', 'A', KBD_NONE);
    set(2, '1', '!', KBD_NONE);
    set(3, KBD_MOD(KBD_MOD_SHIFT), KBD_NONE, KBD_NONE);
    set(4, KBD_MOD(KBD_MOD_SHIFT), KBD_NONE, KBD_NONE);
    set(5, KBD_MOD(KBD_MOD_CTRL), KBD_NONE, KBD_NONE);
    set(6, KBD_MOD(KBD_MOD_LAYER), KBD_NONE, KBD_NONE);
    set(7, KBD_MOD(KBD_MOD_LOCK), KBD_NONE, KBD_NONE);
    set(8, KBD_KEY(INPUT_KEY_BACK), KBD_KEY(INPUT_KEY_BACK), KBD_KEY(INPUT_KEY_BACK));
    set(9, KBD_KEY(INPUT_KEY_BACK), KBD_KEY(INPUT_KEY_BACK), KBD_KEY(INPUT_KEY_BACK));
    set(10, 'h', 'H', KBD_NONE);
    set(11, 'j', 'J', KBD_KEY(INPUT_KEY_LEFT));
    set(12, 'm', 'M', KBD_NONE);
    set(13, KBD_KEY(INPUT_KEY_F1), KBD_KEY(INPUT_KEY_F4), KBD_KEY(INPUT_KEY_F1));
    set(14, KBD_CHAR(3), KBD_CHAR(3), KBD_CHAR(3));
    set(15, KBD_CHAR(9), KBD_CHAR(9), KBD_NONE);
    set(16, ' ', ' ', KBD_NONE);
    kbd_map_init(&map, layout, delay, rate, flags);
}

static int dn(unsigned key, uint32_t t)
{
    memset(&e, 0xee, sizeof(e));
    return kbd_map_key(&map, key, 1, t, &e);
}

static int up(unsigned key, uint32_t t)
{
    memset(&e, 0xee, sizeof(e));
    return kbd_map_key(&map, key, 0, t, &e);
}

static int tick(uint32_t t)
{
    memset(&e, 0xee, sizeof(e));
    return kbd_map_tick(&map, t, &e);
}

/* Key down then up: the character of the press, or -1 for no character. */
static int ch(unsigned key)
{
    int r = -1;

    if (dn(key, 0) == 1 && e.type == INPUT_EV_CHAR)
        r = e.code;
    up(key, 0);
    return r;
}

static int is_ev(unsigned type, unsigned code, int value)
{
    return e.type == type && e.code == code && e.value == value;
}

TEST(plain_shift_and_lock)
{
    setup(0, 500, 150);
    CHECK_EQ(ch(1), 'a');
    dn(3, 0);
    CHECK_EQ(ch(1), 'A');
    CHECK_EQ(ch(2), '!');
    up(3, 0);
    dn(7, 0);
    up(7, 0);
    CHECK_EQ(ch(1), 'A');
    CHECK_EQ(ch(2), '1');
    dn(3, 0);
    CHECK_EQ(ch(1), 'a');
    up(3, 0);
}

TEST(two_shifts_one_up)
{
    setup(0, 500, 150);
    dn(3, 0);
    dn(4, 0);
    up(3, 0);
    CHECK_EQ(ch(1), 'A');
    up(4, 0);
    CHECK_EQ(ch(1), 'a');
}

TEST(ctrl_makes_control_codes)
{
    setup(0, 500, 150);
    dn(5, 0);
    CHECK_EQ(ch(1), 1);
    dn(3, 0);
    CHECK_EQ(ch(1), 1);
    up(3, 0);
    CHECK_EQ(dn(2, 0), 0);
    up(2, 0);
    CHECK_EQ(dn(16, 0), 0);
    up(16, 0);
    CHECK_EQ(ch(14), 3);
    CHECK_EQ(ch(15), 9);
}

TEST(ctrl_h_j_and_m_are_keys)
{
    setup(0, 500, 150);
    dn(5, 0);
    CHECK_EQ(dn(10, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS));
    CHECK_EQ(up(10, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_RELEASE));
    CHECK_EQ(dn(11, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_PRESS));
    CHECK_EQ(up(11, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_RELEASE));
    CHECK_EQ(dn(12, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_PRESS));
    CHECK_EQ(up(12, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_SELECT, INPUT_RELEASE));
}

TEST(the_layer_wins)
{
    setup(0, 500, 150);
    dn(6, 0);
    CHECK_EQ(dn(11, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_LEFT, INPUT_PRESS));
    up(11, 0);
    dn(3, 0);
    dn(5, 0);
    CHECK_EQ(dn(11, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_LEFT, INPUT_PRESS));
    up(11, 0);
    up(3, 0);
    up(5, 0);
    CHECK_EQ(dn(1, 0), 0);
    up(1, 0);
    up(6, 0);

    CHECK_EQ(dn(13, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_F1, INPUT_PRESS));
    up(13, 0);
    dn(3, 0);
    CHECK_EQ(dn(13, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_F4, INPUT_PRESS));
    up(13, 0);
    dn(6, 0);
    CHECK_EQ(dn(13, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_F1, INPUT_PRESS));
    up(13, 0);
}

TEST(a_position_keeps_what_it_sent)
{
    setup(0, 500, 150);
    dn(6, 0);
    CHECK_EQ(dn(11, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_LEFT, INPUT_PRESS));
    up(6, 0);
    CHECK_EQ(up(11, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_LEFT, INPUT_RELEASE));

    setup(KBD_REPEAT_CHARS, 500, 150);
    dn(3, 1000);
    CHECK_EQ(dn(1, 1000), 1);
    CHECK(is_ev(INPUT_EV_CHAR, 'A', 0));
    up(3, 1100);
    CHECK_EQ(tick(1500), 1);
    CHECK(is_ev(INPUT_EV_CHAR, 'A', INPUT_REPEAT));
}

TEST(two_positions_on_one_named_key)
{
    setup(0, 500, 150);
    CHECK_EQ(dn(8, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_PRESS));
    CHECK_EQ(dn(9, 0), 0);
    CHECK_EQ(up(8, 0), 0);
    CHECK_EQ(up(9, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_RELEASE));
}

TEST(modifiers_send_no_event)
{
    unsigned k;

    setup(0, 500, 150);
    for (k = 3; k <= 7; k++) {
        CHECK_EQ(dn(k, 0), 0);
        CHECK_EQ(up(k, 0), 0);
    }
    CHECK_EQ(kbd_map_lock(&map), 1);
    dn(7, 0);
    up(7, 0);
    CHECK_EQ(kbd_map_lock(&map), 0);
}

TEST(a_named_key_repeats)
{
    setup(0, 500, 150);
    dn(8, 1000);
    CHECK_EQ(tick(1499), 0);
    CHECK_EQ(tick(1500), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_REPEAT));
    CHECK_EQ(tick(1649), 0);
    CHECK_EQ(tick(1650), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_REPEAT));
}

TEST(a_character_repeats_only_with_the_flag)
{
    setup(0, 500, 150);
    dn(1, 1000);
    CHECK_EQ(tick(1500), 0);
    CHECK_EQ(tick(1650), 0);

    setup(KBD_REPEAT_CHARS, 500, 150);
    dn(1, 1000);
    CHECK_EQ(tick(1500), 1);
    CHECK(is_ev(INPUT_EV_CHAR, 'a', INPUT_REPEAT));
    CHECK_EQ(tick(1650), 1);
    CHECK(is_ev(INPUT_EV_CHAR, 'a', INPUT_REPEAT));
}

TEST(the_newest_key_repeats_and_its_release_stops_it)
{
    setup(0, 500, 150);
    dn(8, 1000);
    dn(13, 1100);
    CHECK_EQ(tick(1600), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_F1, INPUT_REPEAT));
    CHECK_EQ(up(13, 1700), 1);
    CHECK_EQ(tick(2000), 0);
    CHECK_EQ(tick(5000), 0);

    setup(0, 500, 150);
    dn(8, 1000);
    dn(1, 1100);
    CHECK_EQ(tick(1500), 0);
    CHECK_EQ(tick(1600), 0);
    CHECK_EQ(tick(5000), 0);
}

TEST(no_burst_after_a_stall)
{
    setup(0, 500, 150);
    dn(8, 1000);
    CHECK_EQ(tick(6000), 1);
    CHECK_EQ(tick(6001), 0);
    CHECK_EQ(tick(6149), 0);
    CHECK_EQ(tick(6150), 1);
}

TEST(repeat_off)
{
    uint32_t t;

    setup(KBD_REPEAT_CHARS, 0, 150);
    dn(8, 1000);
    dn(1, 1000);
    for (t = 1000; t < 4000; t += 50)
        CHECK_EQ(tick(t), 0);

    setup(KBD_REPEAT_CHARS, 500, 0);
    dn(8, 1000);
    for (t = 1000; t < 4000; t += 50)
        CHECK_EQ(tick(t), 0);
}

TEST(a_release_with_no_press_is_ignored)
{
    setup(0, 500, 150);
    CHECK_EQ(up(1, 0), 0);
    CHECK_EQ(up(8, 0), 0);
    CHECK_EQ(up(3, 0), 0);
    CHECK_EQ(ch(1), 'a');
    dn(3, 0);
    CHECK_EQ(ch(1), 'A');
}

TEST(a_second_press_of_a_held_position_is_ignored)
{
    setup(0, 500, 150);
    CHECK_EQ(dn(8, 0), 1);
    CHECK_EQ(dn(8, 0), 0);
    CHECK_EQ(up(8, 0), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_RELEASE));
    CHECK_EQ(up(8, 0), 0);
}

TEST(release_all_sends_lost)
{
    input_event_t lost[KBD_MAP_LOST_MAX];

    setup(0, 500, 150);
    dn(7, 1000);
    up(7, 1000);
    dn(8, 1000);
    dn(13, 1000);
    dn(3, 1000);
    CHECK_EQ(tick(1500), 1);
    CHECK_EQ(kbd_map_release_all(&map, lost), 2);
    CHECK_EQ(lost[0].type, INPUT_EV_KEY);
    CHECK_EQ(lost[0].code, INPUT_KEY_BACK);
    CHECK_EQ(lost[0].value, INPUT_LOST);
    CHECK_EQ(lost[1].type, INPUT_EV_KEY);
    CHECK_EQ(lost[1].code, INPUT_KEY_F1);
    CHECK_EQ(lost[1].value, INPUT_LOST);
    CHECK_EQ(tick(1650), 0);
    CHECK_EQ(tick(3000), 0);
    CHECK_EQ(up(8, 3000), 0);
    CHECK_EQ(kbd_map_lock(&map), 1);
    CHECK_EQ(ch(1), 'A');
}

TEST(bad_arguments_send_nothing)
{
    setup(0, 500, 150);
    CHECK_EQ(dn(0, 0), 0);
    CHECK_EQ(up(0, 0), 0);
    CHECK_EQ(dn(81, 0), 0);
    CHECK_EQ(up(81, 0), 0);
    CHECK_EQ(kbd_map_key(rc_launder(NULL), 1, 1, 0, &e), 0);
    CHECK_EQ(kbd_map_tick(rc_launder(NULL), 0, &e), 0);
    CHECK_EQ(kbd_map_release_all(rc_launder(NULL), rc_launder(NULL)), 0);
    CHECK_EQ(kbd_map_lock(rc_launder(NULL)), 0);
}

TEST(an_empty_position_sends_nothing)
{
    setup(0, 500, 150);
    dn(8, 1000);
    CHECK_EQ(dn(20, 1200), 0);
    CHECK_EQ(up(20, 1300), 0);
    CHECK_EQ(tick(1500), 1);
    CHECK(is_ev(INPUT_EV_KEY, INPUT_KEY_BACK, INPUT_REPEAT));
}

TEST(events_leave_source_and_time_zero)
{
    setup(0, 500, 150);
    CHECK_EQ(dn(1, 1000), 1);
    CHECK_EQ(e.source, 0);
    CHECK_EQ(e.t_ms, 0);
    CHECK_EQ(dn(8, 1000), 1);
    CHECK_EQ(e.source, 0);
    CHECK_EQ(e.t_ms, 0);
    CHECK_EQ(tick(1500), 1);
    CHECK_EQ(e.source, 0);
    CHECK_EQ(e.t_ms, 0);
}
