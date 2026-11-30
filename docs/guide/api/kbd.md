# Keypad scanner

This page covers the TI TCA8418 keypad scanner. The chip scans a key matrix of up to 8 rows and 10 columns on the I2C bus that [`i2c.h`](./buses.md#i2c-master-i2ch) drives. Return codes and context rules follow the [Conventions](../API.md#conventions).

## TCA8418 keypad scanner (`kbd.h`)

`kbd.h` drives one chip at the fixed address `0x34`. It needs `i2c_init()` first and runs in main context only. It polls the chip and allocates no memory.

The chip has 18 pins: ROW0 to ROW7 and COL0 to COL9. Each pin is part of the key matrix or a plain GPIO. Every register is 0 after power-on, so every pin starts as a GPIO input with its pull-up on. The key of row r and column c has the number `r * 10 + c + 1`, from 1 to 80. The chip debounces the matrix itself and keeps up to 10 key events in a FIFO, five strokes of a press and a release. It scans every column once every 25 ms, so a press shows 25 to 40 ms after it. That delay and the matrix debounce cannot be changed. A FIFO byte has bit 7 set for a press and the key number in bits 6 to 0. The data sheet is SCPS215G.

One column pin outside the matrix can drive a lamp. The pin is a GPIO output that rests high. A low pin lights the lamp.

| Constant | Value | Meaning |
|---|---|---|
| `KBD_ADDR` | `0x34` | I2C address |
| `KBD_ROWS`, `KBD_COLS` | `8`, `10` | Largest matrix |
| `KBD_KEYS` | `80` | Key numbers 1 to 80 |
| `KBD_FIFO` | `10` | Events the FIFO holds |
| `KBD_NO_LAMP` | `0xff` | No lamp pin |
| `KBD_REG_*` | | Register addresses: `CFG` `0x01`, `INT_STAT` `0x02`, `KEY_LCK_EC` `0x03`, `KEY_EVENT_A` `0x04`, `GPIO_DAT_OUT1` to `3` `0x17` to `0x19`, `KP_GPIO1` to `3` `0x1d` to `0x1f`, `GPI_EM1` to `3` `0x20` to `0x22`, `GPIO_DIR1` to `3` `0x23` to `0x25`, `DEBOUNCE_DIS1` to `3` `0x29` to `0x2b`, `GPIO_PULL1` to `3` `0x2c` to `0x2e` |
| `KBD_CFG_KE_IEN`, `KBD_CFG_OVR_FLOW_IEN`, `KBD_CFG_OVR_FLOW_M` | `0x01`, `0x08`, `0x20` | Bits of `CFG` |
| `KBD_INT_K`, `KBD_INT_GPI`, `KBD_INT_K_LCK`, `KBD_INT_OVR_FLOW`, `KBD_INT_CAD` | `0x01` to `0x10` | Bits of `INT_STAT` |
| `KBD_INT_ALL` | `0x1f` | Every bit of `INT_STAT` |
| `KBD_EVENT_PRESS`, `KBD_EVENT_KEY`, `KBD_EVENT_NONE` | `0x80`, `0x7f`, `0` | Parts of a FIFO byte, and the byte of an empty FIFO |
| `KBD_LCK_EC_COUNT` | `0x0f` | Event count in `KEY_LCK_EC` |
| `KBD_PINS_PER_REG` | `8` | Pins per register of a group |
| `KBD_PLAN_MAX` | `18` | Writes a plan holds |
| `KBD_ERR_ARG` | `-40` | Bad size, lamp column, NULL, or no lamp |
| `KBD_ERR_ABSENT` | `-41` | Nothing acknowledged the probe |
| `KBD_ERR_BUS` | `-42` | Any other I2C failure, including a missing `i2c_init()` |
| `KBD_ERR_ID` | `-43` | A register did not read back as written |
| `KBD_ERR_DETACHED` | `-44` | `kbd_attach()` has not succeeded |

### Pure helpers

```c
int kbd_plan_attach(unsigned rows, unsigned cols, unsigned lamp_col, kbd_plan_t *plan);
int kbd_plan_lamp(unsigned lamp_col, int on, kbd_plan_t *plan);
```

These run on the host, in `src/lib/kbd_regs.c`. A `kbd_plan_t` lists up to `KBD_PLAN_MAX` register writes in order.

`kbd_plan_attach()` puts ROW0 to ROW`rows-1` and COL0 to COL`cols-1` in the matrix. `rows` is 1 to 8 and `cols` 1 to 10. `lamp_col` is a column from `cols` to 9, or `KBD_NO_LAMP`. Anything else gives `KBD_ERR_ARG`. The plan writes `CFG` to `0x29`, which turns on key events and the overflow flag and makes a full FIFO push out its oldest event. It then writes `KP_GPIO1` to `3` with the matrix pins and `GPI_EM1` to `3` with 0, so no GPIO pin makes an event. It writes `DEBOUNCE_DIS1` to `3` and `GPIO_PULL1` to `3` with 0, so every pin has debounce and its pull-up on. It then writes 0 to `GPIO_DIR1` to `3`, so every pin is an input, whatever an earlier attach or boot stage left in the chip. A lamp that an earlier attach left lit goes dark here. With a lamp, the plan then writes the lamp's bit to its `GPIO_DAT_OUT` register, the off level, and last the lamp's bit to its `GPIO_DIR` register. So no pin is ever driven to a level it was not already driven to. For 8 rows, 9 columns and lamp column 9, the plan has 18 writes: `0x29`, `0xff`, `0xff`, `0x01`, then 0 to the nine registers `0x20` to `0x22` and `0x29` to `0x2e`, then 0 to `0x23`, `0x24` and `0x25`, then `0x02` to `0x19` and `0x02` to `0x25`. Without a lamp it has 16 writes.

`kbd_plan_lamp()` gives one write to the lamp's `GPIO_DAT_OUT` register: 0 when `on`, the lamp's bit when off. `KBD_ERR_ARG` for `KBD_NO_LAMP`, a column above 9 or NULL.

```c
unsigned kbd_key_number(unsigned row, unsigned col);
int kbd_key_pos(unsigned key, unsigned *row, unsigned *col);
int kbd_event_decode(uint8_t byte, unsigned *key, int *down);
```

`kbd_key_number()` returns the key number, or 0 for a row above 7 or a column above 9. `kbd_key_pos()` is the way back. It returns `KBD_ERR_ARG` for a key outside 1 to 80, and either pointer may be NULL.

`kbd_event_decode()` returns 1 for a FIFO byte with a key number from 1 to 80, with the key and `down` 1 for a press or 0 for a release. It returns 0 for byte 0 and for every other key number, such as the GPIO events 97 to 114, and leaves the outputs alone.

### The driver

```c
int kbd_attach(unsigned rows, unsigned cols, unsigned lamp_col);
int kbd_detach(void);
int kbd_present(void);
```

`kbd_attach()` starts over each time: a call while attached forgets the chip first. It refuses the arguments `kbd_plan_attach()` refuses with `KBD_ERR_ARG` and no transfer. It probes the chip with one read of `CFG`. No acknowledge gives `KBD_ERR_ABSENT` after that one transfer. It then writes the whole plan, also to a chip that is already set up, and reads each planned register back once, against the last value the plan gives it. A value that differs gives `KBD_ERR_ID`. It then empties the FIFO with at most `KBD_FIFO + 1` reads of `KEY_EVENT_A` and writes `0x1f` to `INT_STAT`. Any other bus failure gives `KBD_ERR_BUS`. On every error the chip is not attached. A good attach of 8 rows, 9 columns and a lamp takes 38 transfers.

`kbd_detach()` forgets the chip and writes nothing. `kbd_present()` returns 1 while attached, else 0.

```c
int kbd_status(uint8_t *flags);
int kbd_next(unsigned *key, int *down);
int kbd_clear(uint8_t flags);
int kbd_lamp(int on);
const char *kbd_strerror(int code);
```

`kbd_status()` reads `INT_STAT` in one transfer. `kbd_next()` reads `KEY_EVENT_A`. It returns 1 with a key event, or 0 when the FIFO is empty. It drops a byte that is not a matrix key and reads again, at most `KBD_FIFO` reads in one call. `kbd_clear()` writes `flags & 0x1f` to `INT_STAT`. The chip keeps `KBD_INT_K` set while the FIFO holds an event. `kbd_lamp()` lights the lamp with 1 and puts it out with 0, in one write. It returns `KBD_ERR_ARG` and makes no transfer when the attach named no lamp.

These four return `KBD_ERR_DETACHED` with no transfer while not attached, `KBD_ERR_ARG` for a NULL pointer and `KBD_ERR_BUS` for a failed transfer. A bus error does not detach the chip. `kbd_strerror()` gives a short text for a `KBD_ERR_*` code.

The chip sets `KBD_INT_CAD` when keys 1 and 11, or keys 1 and 21, are down together. The data sheet lists this as an erratum. The flag is false and the key events are right. The driver reports the bit in `kbd_status()` and does nothing else with it.

The data sheet draws a register read with a repeated start. `i2c.h` has none, so each read is a write, a STOP and a read. Every register read of the driver is in one function and every write in another.

### Not done

- The chip's interrupt output. Poll `kbd_status()` or `kbd_next()` instead.
- The key lock.
- GPIO events. The plan turns them off.

### QEMU

QEMU has no model of the chip. The host test `tests/host/test_kbd.c` runs the driver on a model of the chip, `tests/host/tca8418_model.h`, written from the data sheet. The driver is tested against that model only and never ran on hardware.

A QEMU test types through the script line `kbd <key> <1|0>` instead. The input backend below sets that line up at its start, also when the chip is absent, so a key number goes through the real layout and the keymap. See [the input backend](#the-input-backend).

## Keymap

The keymap engine in `src/lib/kbd_map.c` turns key numbers going down and up into input events: characters and named keys. It handles Shift, Ctrl, a layer key, a lock and key repeat. It is pure code. It calls no driver and reads no clock: the caller passes the time.

```c
typedef struct {
    uint16_t base, shift, layer;
} kbd_key_t;

void kbd_map_init(kbd_map_t *m, const kbd_key_t *layout, uint32_t delay_ms, uint32_t rate_ms,
                  unsigned flags);
int kbd_map_key(kbd_map_t *m, unsigned key, int down, uint32_t now_ms, input_event_t *out);
int kbd_map_tick(kbd_map_t *m, uint32_t now_ms, input_event_t *out);
unsigned kbd_map_release_all(kbd_map_t *m, input_event_t *out);
int kbd_map_lock(const kbd_map_t *m);
```

A layout holds `KBD_KEYS` entries, one per position. The entry of key n is `layout[n - 1]`. The caller keeps the table alive. Each column holds one of these values.

| Macro | Value | Meaning |
|---|---|---|
| `KBD_NONE` | `0` | Nothing |
| `KBD_CHAR(c)` | `c` | A character, `0x01` to `0x7e` |
| `KBD_KEY(k)` | `0x100 \| k` | A named key, an `INPUT_KEY_*` code |
| `KBD_MOD(m)` | `0x200 \| m` | A modifier, in `base` only |
| `KBD_MOD_SHIFT`, `KBD_MOD_CTRL`, `KBD_MOD_LAYER`, `KBD_MOD_LOCK` | `1` to `4` | The modifiers |
| `KBD_REPEAT_CHARS` | `1` | Flag: characters repeat too |
| `KBD_MAP_LOST_MAX` | `INPUT_KEY_COUNT` | Events `kbd_map_release_all()` can write |

`kbd_map_init()` clears every held position, the modifiers and the lock. A `delay_ms` or a `rate_ms` of 0 turns the repeat off.

`kbd_map_key()` takes one key going down or up at `now_ms`. It writes at most one event and returns 0 or 1. The event has `source` 0 and `t_ms` 0, and the caller fills them, with `INPUT_SRC_KEYBOARD` as the source. A key outside 1 to `KBD_KEYS`, a NULL pointer, a press of a position already down and a release of a position that is not down send nothing.

A position whose `base` is a modifier is a modifier. Shift, Ctrl and the layer key count the positions that hold them, so two Shift keys work together. The lock flips at each press and does nothing at a release. A modifier sends no event and does not touch the repeat. `kbd_map_lock()` returns 1 while the lock is on.

The engine picks a column at each press. With the layer key held it takes `layer`, whatever else is held. Otherwise it takes `shift` when exactly one of two things is true: Shift is held, or the lock is on and `base` is a small letter. So the lock acts on letters only, and Shift with the lock gives a small letter.

Ctrl acts on a character from `base` or `shift`, never on `layer`. A letter of either case becomes its control code. Another printable character becomes nothing. A character below `0x20` stays as it is. Ctrl with `h` gives the named key BACK, and Ctrl with `j` or `m` gives SELECT, as the console parser does for those bytes.

A position sends nothing and stays up when its column holds `KBD_NONE`, a modifier in `shift` or `layer`, a named key whose code is 0 or at least `INPUT_KEY_COUNT`, or a character above `0x7e`. Such a press leaves the repeat alone.

A character sends one `INPUT_EV_CHAR` with value 0. A named key sends `INPUT_EV_KEY` with `INPUT_PRESS`. The engine counts the positions that hold each named key. Only the first sends a press, and only the last to let go sends `INPUT_RELEASE`. A character sends nothing at its release.

Each position remembers what it sent at its press. Its release ends that, whatever the modifiers are then. So the layer key let go before its key still gives the release of the layer's named key.

`kbd_map_tick()` makes the repeats and returns 0 or 1. Only one position repeats: the newest named key, or the newest character with `KBD_REPEAT_CHARS`. Without the flag, a character press stops the repeat. A second position on a held named key leaves it alone. The first repeat comes `delay_ms` after the press, then one every `rate_ms`. A repeat sends what the position sent at its press, with value `INPUT_REPEAT`. After a stall the next repeat is due one `rate_ms` from now, with no burst. The release of the repeat position stops the repeat. No older held key takes it back. Times wrap at 32 bits.

`kbd_map_release_all()` is for a lost chip or a lost event. For each held named key it writes one `INPUT_EV_KEY` with `INPUT_LOST`, in the order of the key codes, to `out`, which holds `KBD_MAP_LOST_MAX` events. Then every position is up, no modifier is held and the repeat is off. The lock keeps its state. It returns the count.

The held-key state of the input library does not track `INPUT_SRC_KEYBOARD`. So `input_key_down()` never sees a keyboard key, and the library repeat of `input_set_repeat()` never fires for one. The engine makes its own repeat. The host test `tests/host/test_kbd_map.c` covers every rule.

## The terminal's layout

`src/lib/kbd_terminal.c` holds the terminal's layout: 65 keys on a key matrix of 8 rows and 9 columns, as a layout table for the keymap engine.

```c
typedef struct {
    const kbd_key_t *layout;
    uint8_t rows, cols;
    uint8_t lamp_col;
} kbd_board_t;

extern const kbd_key_t kbd_terminal_layout[KBD_KEYS];
extern const kbd_board_t kbd_terminal;
const char *kbd_terminal_legend(unsigned key);
```

A `kbd_board_t` names a layout and the matrix a board wires: `rows`, `cols` and `lamp_col`, the column pin of the caps lock lamp or `KBD_NO_LAMP`. `kbd_terminal` holds `kbd_terminal_layout`, 8 rows, 9 columns and lamp column 9. Column 9 is outside the matrix, so its pin drives the lamp. Pass the three numbers to `kbd_attach()`.

`kbd_terminal_legend()` returns the words on a key, such as `Q` or `1 !`. It returns NULL for a key outside 1 to 80 and for a position with no key. The space bar has no word on it, and its legend is `SPACE`.

The table lists what each key sends plain, with Shift, with Ctrl and with the layer key. An empty cell sends nothing. Row and column follow the key number: key n sits on row `(n - 1) / 10` and column `(n - 1) % 10`.

| Key | Row | Column | Legend | Plain | Shift | Ctrl | Layer |
|---|---|---|---|---|---|---|---|
| 1 | 0 | 0 | `` ` ~ `` | `` ` `` | `~` |  |  |
| 2 | 0 | 1 | `1 !` | `1` | `!` |  |  |
| 3 | 0 | 2 | `2 @` | `2` | `@` |  |  |
| 4 | 0 | 3 | `3 #` | `3` | `#` |  |  |
| 5 | 0 | 4 | `4 $` | `4` | `$` |  |  |
| 6 | 0 | 5 | `5 %` | `5` | `%` |  |  |
| 7 | 0 | 6 | `6 ^` | `6` | `^` |  |  |
| 8 | 0 | 7 | `7 &` | `7` | `&` |  |  |
| 9 | 0 | 8 | `8 *` | `8` | `*` |  |  |
| 11 | 1 | 0 | `TAB` | char 9 | char 9 | char 9 |  |
| 12 | 1 | 1 | `Q` | `q` | `Q` | char 17 |  |
| 13 | 1 | 2 | `W` | `w` | `W` | char 23 |  |
| 14 | 1 | 3 | `E` | `e` | `E` | char 5 |  |
| 15 | 1 | 4 | `R` | `r` | `R` | char 18 |  |
| 16 | 1 | 5 | `T` | `t` | `T` | char 20 |  |
| 17 | 1 | 6 | `Y` | `y` | `Y` | char 25 |  |
| 18 | 1 | 7 | `U` | `u` | `U` | char 21 |  |
| 19 | 1 | 8 | `I` | `i` | `I` | char 9 | UP |
| 21 | 2 | 0 | `LOCK` | Lock |  |  |  |
| 22 | 2 | 1 | `A` | `a` | `A` | char 1 |  |
| 23 | 2 | 2 | `S` | `s` | `S` | char 19 |  |
| 24 | 2 | 3 | `D` | `d` | `D` | char 4 |  |
| 25 | 2 | 4 | `F` | `f` | `F` | char 6 |  |
| 26 | 2 | 5 | `G` | `g` | `G` | char 7 |  |
| 27 | 2 | 6 | `H` | `h` | `H` | BACK |  |
| 28 | 2 | 7 | `J` | `j` | `J` | SELECT | LEFT |
| 29 | 2 | 8 | `K` | `k` | `K` | char 11 | DOWN |
| 31 | 3 | 0 | `SHIFT` | Shift |  |  |  |
| 32 | 3 | 1 | `Z` | `z` | `Z` | char 26 |  |
| 33 | 3 | 2 | `X` | `x` | `X` | char 24 |  |
| 34 | 3 | 3 | `C` | `c` | `C` | char 3 |  |
| 35 | 3 | 4 | `V` | `v` | `V` | char 22 |  |
| 36 | 3 | 5 | `B` | `b` | `B` | char 2 |  |
| 37 | 3 | 6 | `N` | `n` | `N` | char 14 |  |
| 38 | 3 | 7 | `M` | `m` | `M` | SELECT |  |
| 39 | 3 | 8 | `, <` | `,` | `<` |  |  |
| 41 | 4 | 0 | `9 (` | `9` | `(` |  |  |
| 42 | 4 | 1 | `0 )` | `0` | `)` |  |  |
| 43 | 4 | 2 | `- _` | `-` | `_` |  |  |
| 44 | 4 | 3 | `= +` | `=` | `+` |  |  |
| 45 | 4 | 4 | `BACK` | BACK | BACK | BACK | BACK |
| 46 | 4 | 5 | `HOME` | char 1 | char 1 | char 1 | char 1 |
| 47 | 4 | 6 | `FN1` | F1 | F4 | F1 | F1 |
| 48 | 4 | 7 | `FN2` | F2 | F2 | F2 | F2 |
| 49 | 4 | 8 | `FN3` | F3 | F3 | F3 | F3 |
| 51 | 5 | 0 | `O` | `o` | `O` | char 15 |  |
| 52 | 5 | 1 | `P` | `p` | `P` | char 16 |  |
| 53 | 5 | 2 | `[ {` | `[` | `{` |  |  |
| 54 | 5 | 3 | `] }` | `]` | `}` |  |  |
| 55 | 5 | 4 | `\ \|` | `\` | `\|` |  |  |
| 56 | 5 | 5 | `ESC` | BACK | BACK | BACK | BACK |
| 61 | 6 | 0 | `L` | `l` | `L` | char 12 | RIGHT |
| 62 | 6 | 1 | `; :` | `;` | `:` |  |  |
| 63 | 6 | 2 | `' "` | `'` | `"` |  |  |
| 64 | 6 | 3 | `RETURN` | SELECT | SELECT | SELECT | SELECT |
| 65 | 6 | 4 | `CTRL` | Ctrl |  |  |  |
| 66 | 6 | 5 | `ALT` | Layer |  |  |  |
| 67 | 6 | 6 | `SPACE` | space | space |  |  |
| 71 | 7 | 0 | `. >` | `.` | `>` |  |  |
| 72 | 7 | 1 | `/ ?` | `/` | `?` |  |  |
| 73 | 7 | 2 | `SHIFT` | Shift |  |  |  |
| 74 | 7 | 3 | `ALT` | Layer |  |  |  |
| 75 | 7 | 4 | `STOP` | char 3 | char 3 | char 3 | char 3 |
| 76 | 7 | 5 | `END` | char 5 | char 5 | char 5 | char 5 |
| 77 | 7 | 6 | `CTRL` | Ctrl |  |  |  |

- The layer key is the one marked `ALT`. With it, I, J, K and L send the arrows UP, LEFT, DOWN and RIGHT. Every other character key sends nothing with it.
- `FN1` with Shift sends F4.
- `HOME`, `STOP` and `END` send the control characters 1, 3 and 5, whatever modifier is held. The keyboard adds no key code: `INPUT_KEY_COUNT` stays 14. `TAB` sends character 9. `ESC` sends BACK, as `BACK` does.
- Ctrl with a letter sends its control code, by the rules of the engine above.
- The positions 10, 20, 30, 40, 50, 57 to 60, 68 to 70 and 78 to 80 have no key. They send nothing and have no legend.
- The layout and the legends are two separate objects. An image that never names `kbd_terminal_legend()` does not carry the legends.

The host test `tests/host/test_kbd_terminal.c` drives the engine over this table. It checks that the keys reach all 95 printable characters and every named key above, and it pins the legend of each key number. The tool test `tests/tools/test_kbd_terminal_table.py` checks that the source keeps one line per key.

## The input backend

`src/drv/input_kbd.c` joins the driver and the keymap to the input queue. It reads the chip from a poller of `input_poll()` and `input_wait()` in main context, runs each key through the keymap engine and pushes the events with the source `INPUT_SRC_KEYBOARD`. It takes one poller slot and no tick slot: it makes its repeats in its poller. It does not use the library debouncer, because the chip debounces its matrix itself. Nothing here ran on hardware.

| Constant | Value | Meaning |
|---|---|---|
| `KBD_POLL_MS` | `10` | Time between two reads of the chip |
| `KBD_GUARD_MS` | `100` | After each attach, every chip event is dropped for this long |
| `KBD_LOST_POLLS` | `5` | Failed polls in a row before the backend is lost |
| `KBD_RETRY_MS` | `1000` | Time between two attach tries while lost |

| Status | Name | Meaning |
|---|---|---|
| `INPUT_KBD_OFF` | `off` | Not started, or the start refused |
| `INPUT_KBD_ACTIVE` | `active` | Events flow |
| `INPUT_KBD_LOST` | `lost` | The chip stopped answering. The backend tries again. |
| `INPUT_KBD_ABSENT` | `absent` | The chip did not answer at the start |

```c
int input_kbd_start(const kbd_board_t *board, uint32_t delay_ms, uint32_t rate_ms, unsigned flags);
```

Starts the backend on `board`, with the keymap's delay, rate and flags. The backend copies the board's numbers. The layout the board names must stay alive. `flags` is 0 or `KBD_REPEAT_CHARS`: with 0, named keys repeat and characters do not. Call `i2c_init()` first. Main context. The checks run in this order:

| Case | Result |
|---|---|
| A NULL board, a NULL layout, or rows, columns and lamp that `kbd_plan_attach()` refuses | `INPUT_ERR_ARG`. Nothing starts and no transfer is made. |
| A call after a start that returned 0 or `INPUT_ERR_NO_CHIP` | `INPUT_ERR_STATE` |
| No poller slot | `INPUT_ERR_SPACE`. The status stays `off` and no transfer is made. |
| `kbd_attach()` returns 0 | 0. The status is `active`. |
| `kbd_attach()` fails | `INPUT_ERR_NO_CHIP`. The status is `absent`. The backend never touches the bus again. |

In the last two cases the backend is started: the keymap runs, the poller is registered and the script line `kbd` gets `input_kbd_feed()` through `input_script_set_kbd()`. So with no chip a script line still types through the layout, and a held key still repeats. An absent chip costs the transfers of one failed attach, which is one when nothing acknowledges. The start never waits and never retries.

```c
int input_kbd_status(void);
const char *input_kbd_status_name(int status);
int input_kbd_attach_rc(void);
int input_kbd_lock(void);
```

`input_kbd_status_name()` returns `"unknown"` for any other value. `input_kbd_attach_rc()` returns the result of the last `kbd_attach()`, 0 before a start. `input_kbd_lock()` returns 1 while the lock is on, 0 otherwise and before a start.

```c
int input_kbd_feed(unsigned key, int down);
void input_kbd_set_tap(void (*fn)(unsigned key, int down));
```

`input_kbd_feed()` feeds key 1 to 80 going down (1) or up (0) into the path of a chip event after the guard: the tap, the keymap, the push. It works in every started status. It returns what `input_push()` returned for the key's event: 0 or `INPUT_DROPPED_OLDEST`. It returns 0 also when the key makes no event. It returns `INPUT_ERR_STATE` before a start, `INPUT_ERR_ARG` for another key, or `INPUT_ERR_FULL` when `input_room(1)` is 0 or a refused event waits. The tap and the keymap do not see the key then, so the same call later types it. The keymap is never ahead of the queue: when the push refuses the event after the room check, the event waits like a refused chip event, goes out first, in order, and the call returns 0. The script line answers `err full`, `ok dropped` and `ok` from these. Main context.

`input_kbd_set_tap()` sets a function that gets every chip event and every fed key, as a key number and 1 or 0, before the guard and before the keymap. `NULL` removes it. A test screen uses it to show a modifier key, which sends no event.

The rules of the poller:

- While active it reads the chip when 10 ms or more passed since the last read. It makes one round of reads per call at most and does not catch up after a stall.
- A round reads `INT_STAT`. With the overflow flag, every event of `kbd_map_release_all()` goes out first. With the key flag or the overflow flag, and no loss event pending, it reads up to 10 events. It clears every flag it read but the key flag before it reads any event, so an overflow during the reads sets the flag again and the next round sees it. The false `KBD_INT_CAD` flag is cleared there and changes nothing. It clears the key flag after the reads: the chip keeps that flag while the FIFO holds an event.
- Each chip event goes to the tap, then through the guard, then to the keymap. An event the keymap makes is pushed.
- Outside the guard the poller asks `input_room(1)` before each event. With no room it stops the round and leaves the rest in the chip. The check is only a hint: the tick or the GPIO backend can take the last slot from an interrupt before the push. A key event the push refuses is not lost. It waits with the loss events, goes out first, in order, before any later keyboard event, and the round stops there. Under `INPUT_DROP_OLDEST` a push never refuses.
- After a round, when the lock differs from the level the lamp shows, one `kbd_lamp()` call. A board with no lamp makes none.
- On every call, in every status but `off`, the keymap's repeat runs. Its event is pushed when `input_room(1)` allows, and dropped otherwise or when the push refuses it. A repeat changes no state, so dropping one is safe.
- A round with a failed transfer is a failed poll. A round with none sets the count back to 0. After 5 failed polls in a row the status becomes `lost` first, then every held named key gets an `INPUT_LOST` event. No person let go.
- A loss event is never dropped. The backend keeps each `INPUT_LOST` event the queue has no room for, then pushes them in order, before any other keyboard event, as room comes. An event leaves this list only once its push succeeded. The list holds one loss event for every named key and one refused key event, the most the backend can make wait. A round reads no event while one waits and stops at its first refused one, and a feed keeps one only when the list is empty, so at most one key event waits. Each call of the poller and each `input_kbd_feed()` tries first. While one is pending the poller reads no event from the FIFO, the repeat sends nothing and `input_kbd_feed()` returns `INPUT_ERR_FULL`.
- While lost, with no loss event pending, it calls `kbd_attach()` once a second. So the status stays `lost` until every loss event is out. A success makes it active again, starts the guard again and writes the lamp from the lock at the next round. The lock keeps its state across a loss.
- While absent it makes no transfer at all.

### The guard

Three stages of a boot chain may each start this backend in turn, on a chip the stage before left configured. A key held across that handoff must not type into the next stage. So for the first 100 ms after each attach, at the start and after a loss, the poller takes every chip event out of the chip and drops it, press or release. The guard ends only in a round at or after the end of the 100 ms that empties the FIFO and drops what it held. A round that a pending loss event, a full queue or a bus error stops before the FIFO is empty does not end it. So the guard lasts until such a round runs, then the poller accepts events. So an event that entered the FIFO during the guard never types, however late the poller reads it. The keymap never sees a dropped event. A key that was down before the attach therefore never types, whether the chip reports it again or not, and its release later matches no press and sends nothing. A key held through the guard stays silent until it is pressed again. `kbd_attach()` writes its whole plan and empties the FIFO, so events typed before the start are gone too. The backend keeps nothing from an earlier image. The cost: a press in the first 100 ms after an attach is lost.

### Cost

While nothing is pressed the backend reads one register every 10 ms from the main loop. On a dead bus each transfer can block for about 20 ms. The backend reads only inside `input_poll()` and `input_wait()`. While the main loop is away, the chip keeps 10 events, and an overflow releases what was held. `input_key_down()` does not see a keyboard key.

The host test `tests/host/test_input_kbd.c` runs the backend and the driver on the chip model. `examples/kbd` boots it, and `tests/target/test_kbd.py` drives it in QEMU through the script line.
