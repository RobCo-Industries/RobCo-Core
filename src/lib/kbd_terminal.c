/*
 * The terminal's layout: 65 keys on a key matrix of 8 rows and 9 columns,
 * for the keymap engine. Key n of the list is the entry layout[n - 1], and
 * key n sits on row (n - 1) / 10 and column (n - 1) % 10. A position the
 * list does not name has no key and sends nothing.
 *
 * The columns are base, shift and layer. The layer key is the one marked
 * ALT. With it, I, J, K and L are the arrows up, left, down and right.
 * FN1 with Shift is F4. HOME, STOP and END send the control characters 1,
 * 3 and 5. TAB sends character 9. ESC sends BACK, as BACK does.
 *
 * The legends are the words on the keys, in their own array, so an image
 * that never names kbd_terminal_legend() does not carry them.
 *
 * One line per key, in the form K(number, "legend", base, shift, layer).
 */
#include <stddef.h>

#include <robco/input.h>
#include <robco/kbd.h>

#define KBD_TERMINAL_KEYS(K) \
    K( 1, "` ~",    KBD_CHAR('`'),            KBD_CHAR('~'),            KBD_NONE) \
    K( 2, "1 !",    KBD_CHAR('1'),            KBD_CHAR('!'),            KBD_NONE) \
    K( 3, "2 @",    KBD_CHAR('2'),            KBD_CHAR('@'),            KBD_NONE) \
    K( 4, "3 #",    KBD_CHAR('3'),            KBD_CHAR('#'),            KBD_NONE) \
    K( 5, "4 $",    KBD_CHAR('4'),            KBD_CHAR('$'),            KBD_NONE) \
    K( 6, "5 %",    KBD_CHAR('5'),            KBD_CHAR('%'),            KBD_NONE) \
    K( 7, "6 ^",    KBD_CHAR('6'),            KBD_CHAR('^'),            KBD_NONE) \
    K( 8, "7 &",    KBD_CHAR('7'),            KBD_CHAR('&'),            KBD_NONE) \
    K( 9, "8 *",    KBD_CHAR('8'),            KBD_CHAR('*'),            KBD_NONE) \
    K(11, "TAB",    KBD_CHAR(9),              KBD_CHAR(9),              KBD_NONE) \
    K(12, "Q",      KBD_CHAR('q'),            KBD_CHAR('Q'),            KBD_NONE) \
    K(13, "W",      KBD_CHAR('w'),            KBD_CHAR('W'),            KBD_NONE) \
    K(14, "E",      KBD_CHAR('e'),            KBD_CHAR('E'),            KBD_NONE) \
    K(15, "R",      KBD_CHAR('r'),            KBD_CHAR('R'),            KBD_NONE) \
    K(16, "T",      KBD_CHAR('t'),            KBD_CHAR('T'),            KBD_NONE) \
    K(17, "Y",      KBD_CHAR('y'),            KBD_CHAR('Y'),            KBD_NONE) \
    K(18, "U",      KBD_CHAR('u'),            KBD_CHAR('U'),            KBD_NONE) \
    K(19, "I",      KBD_CHAR('i'),            KBD_CHAR('I'),            KBD_KEY(INPUT_KEY_UP)) \
    K(21, "LOCK",   KBD_MOD(KBD_MOD_LOCK),    KBD_NONE,                 KBD_NONE) \
    K(22, "A",      KBD_CHAR('a'),            KBD_CHAR('A'),            KBD_NONE) \
    K(23, "S",      KBD_CHAR('s'),            KBD_CHAR('S'),            KBD_NONE) \
    K(24, "D",      KBD_CHAR('d'),            KBD_CHAR('D'),            KBD_NONE) \
    K(25, "F",      KBD_CHAR('f'),            KBD_CHAR('F'),            KBD_NONE) \
    K(26, "G",      KBD_CHAR('g'),            KBD_CHAR('G'),            KBD_NONE) \
    K(27, "H",      KBD_CHAR('h'),            KBD_CHAR('H'),            KBD_NONE) \
    K(28, "J",      KBD_CHAR('j'),            KBD_CHAR('J'),            KBD_KEY(INPUT_KEY_LEFT)) \
    K(29, "K",      KBD_CHAR('k'),            KBD_CHAR('K'),            KBD_KEY(INPUT_KEY_DOWN)) \
    K(31, "SHIFT",  KBD_MOD(KBD_MOD_SHIFT),   KBD_NONE,                 KBD_NONE) \
    K(32, "Z",      KBD_CHAR('z'),            KBD_CHAR('Z'),            KBD_NONE) \
    K(33, "X",      KBD_CHAR('x'),            KBD_CHAR('X'),            KBD_NONE) \
    K(34, "C",      KBD_CHAR('c'),            KBD_CHAR('C'),            KBD_NONE) \
    K(35, "V",      KBD_CHAR('v'),            KBD_CHAR('V'),            KBD_NONE) \
    K(36, "B",      KBD_CHAR('b'),            KBD_CHAR('B'),            KBD_NONE) \
    K(37, "N",      KBD_CHAR('n'),            KBD_CHAR('N'),            KBD_NONE) \
    K(38, "M",      KBD_CHAR('m'),            KBD_CHAR('M'),            KBD_NONE) \
    K(39, ", <",    KBD_CHAR(','),            KBD_CHAR('<'),            KBD_NONE) \
    K(41, "9 (",    KBD_CHAR('9'),            KBD_CHAR('('),            KBD_NONE) \
    K(42, "0 )",    KBD_CHAR('0'),            KBD_CHAR(')'),            KBD_NONE) \
    K(43, "- _",    KBD_CHAR('-'),            KBD_CHAR('_'),            KBD_NONE) \
    K(44, "= +",    KBD_CHAR('='),            KBD_CHAR('+'),            KBD_NONE) \
    K(45, "BACK",   KBD_KEY(INPUT_KEY_BACK),  KBD_KEY(INPUT_KEY_BACK),  KBD_KEY(INPUT_KEY_BACK)) \
    K(46, "HOME",   KBD_CHAR(1),              KBD_CHAR(1),              KBD_CHAR(1)) \
    K(47, "FN1",    KBD_KEY(INPUT_KEY_F1),    KBD_KEY(INPUT_KEY_F4),    KBD_KEY(INPUT_KEY_F1)) \
    K(48, "FN2",    KBD_KEY(INPUT_KEY_F2),    KBD_KEY(INPUT_KEY_F2),    KBD_KEY(INPUT_KEY_F2)) \
    K(49, "FN3",    KBD_KEY(INPUT_KEY_F3),    KBD_KEY(INPUT_KEY_F3),    KBD_KEY(INPUT_KEY_F3)) \
    K(51, "O",      KBD_CHAR('o'),            KBD_CHAR('O'),            KBD_NONE) \
    K(52, "P",      KBD_CHAR('p'),            KBD_CHAR('P'),            KBD_NONE) \
    K(53, "[ {",    KBD_CHAR('['),            KBD_CHAR('{'),            KBD_NONE) \
    K(54, "] }",    KBD_CHAR(']'),            KBD_CHAR('}'),            KBD_NONE) \
    K(55, "\\ |",   KBD_CHAR('\\'),           KBD_CHAR('|'),            KBD_NONE) \
    K(56, "ESC",    KBD_KEY(INPUT_KEY_BACK),  KBD_KEY(INPUT_KEY_BACK),  KBD_KEY(INPUT_KEY_BACK)) \
    K(61, "L",      KBD_CHAR('l'),            KBD_CHAR('L'),            KBD_KEY(INPUT_KEY_RIGHT)) \
    K(62, "; :",    KBD_CHAR(';'),            KBD_CHAR(':'),            KBD_NONE) \
    K(63, "' \"",   KBD_CHAR('\''),           KBD_CHAR('"'),            KBD_NONE) \
    K(64, "RETURN", KBD_KEY(INPUT_KEY_SELECT), KBD_KEY(INPUT_KEY_SELECT), KBD_KEY(INPUT_KEY_SELECT)) \
    K(65, "CTRL",   KBD_MOD(KBD_MOD_CTRL),    KBD_NONE,                 KBD_NONE) \
    K(66, "ALT",    KBD_MOD(KBD_MOD_LAYER),   KBD_NONE,                 KBD_NONE) \
    K(67, "SPACE",  KBD_CHAR(' '),            KBD_CHAR(' '),            KBD_NONE) \
    K(71, ". >",    KBD_CHAR('.'),            KBD_CHAR('>'),            KBD_NONE) \
    K(72, "/ ?",    KBD_CHAR('/'),            KBD_CHAR('?'),            KBD_NONE) \
    K(73, "SHIFT",  KBD_MOD(KBD_MOD_SHIFT),   KBD_NONE,                 KBD_NONE) \
    K(74, "ALT",    KBD_MOD(KBD_MOD_LAYER),   KBD_NONE,                 KBD_NONE) \
    K(75, "STOP",   KBD_CHAR(3),              KBD_CHAR(3),              KBD_CHAR(3)) \
    K(76, "END",    KBD_CHAR(5),              KBD_CHAR(5),              KBD_CHAR(5)) \
    K(77, "CTRL",   KBD_MOD(KBD_MOD_CTRL),    KBD_NONE,                 KBD_NONE) \
    /* end of the list */

#define KBD_TERMINAL_ENTRY(n, legend, b, s, l) [(n) - 1] = { (b), (s), (l) },
#define KBD_TERMINAL_LEGEND(n, legend, b, s, l) [(n) - 1] = legend,

const kbd_key_t kbd_terminal_layout[KBD_KEYS] = {
    KBD_TERMINAL_KEYS(KBD_TERMINAL_ENTRY)
};

const kbd_board_t kbd_terminal = {
    .layout = kbd_terminal_layout,
    .rows = 8,
    .cols = 9,
    .lamp_col = 9,
};

static const char *const kbd_terminal_legends[KBD_KEYS] = {
    KBD_TERMINAL_KEYS(KBD_TERMINAL_LEGEND)
};

const char *kbd_terminal_legend(unsigned key)
{
    if (key < 1 || key > KBD_KEYS)
        return NULL;
    return kbd_terminal_legends[key - 1];
}
