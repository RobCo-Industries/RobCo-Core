# Pip-OS ABI

This is the contract between Pip-OS and the code it runs: the Deitrix ROM and programs. A program is a holotape item that holds code, see [Holotapes](#holotapes). The ABI version is 1.0, `abi_version = 0x00010000` in the image header.

Pip-OS implements 1.0 and reports ABI 1.0, `0x00010000`. It loads images of major 1 only. It has run the controls in QEMU only, and no real board has shown them.

Version rule: a new call, a new button number or a new dial number raises the minor version, because an image may rely on it. A change to a stable row raises the major version. The loader checks only the major. So an image runs on every Pip-OS of its own major and on no other. The refusal is step 5 of the [validation](./IMAGE_FORMAT.md#validation), `RIMG_E_ABI`. See [Other versions](#other-versions). An image reads the version it runs on in `pipos_startup_t.abi_version`.

An image ignores an event type and a flag bit it does not know. A field the spec marks as reserved may carry a value in a later minor version.

Rows marked "draft" in a status column may change in a minor version. Rows marked "stable" will not change within major version 1. Two things prove a draft row. Pip-OS implements it and its conformance ROM passes its checks. Then a test on a real board, wired as [Pip-Boy controls](./BOARD_SUPPORT.md#pip-boy-controls) says where the row needs the controls, shows it doing what this document says, and [HARDWARE_VALIDATION.md](../HARDWARE_VALIDATION.md) records it. After that the row becomes stable.

## Entry state

Pip-OS loads the image as described in [BOOT_PROTOCOL.md](./BOOT_PROTOCOL.md) and enters it at `load_addr`. This is a launch. The launch column of [State at entry](./BOOT_PROTOCOL.md#state-at-entry) holds the same values beside those of a firmware entry and of a handoff, with the MMU, the caches and the devices.

| Item | ROM | Program |
|---|---|---|
| Entry address | `0x00400000` | `0x00800000` |
| Mode | USR | USR |
| IRQ | Enabled | Enabled |
| FIQ | Masked | Masked |
| sp | `0x01800000` | `0x02000000` |
| r0 | Pointer to `pipos_startup_t` | Pointer to `pipos_startup_t` |
| r1 to r3 | 0 | 0 |
| lr | Exit trampoline | Exit trampoline |

Returning from the entry function goes to the exit trampoline. It acts like `exit(r0)`.

The image's `crt0.S` zeroes BSS, then calls `pip_main(const pipos_startup_t *)`.

```c
#include <stdint.h>

typedef struct __attribute__((packed)) pipos_startup {
    uint32_t abi_version;
    uint32_t size;
    uint32_t heap_base;
    uint32_t heap_size;
    uint32_t stack_top;
    uint32_t kind;
    uint32_t flags;
    char     args[100];
} pipos_startup_t;

_Static_assert(sizeof(pipos_startup_t) == 128, "pipos_startup_t must be 128 bytes");
```

| Offset | Size | Field | Meaning | Status |
|---|---|---|---|---|
| `0x00` | 4 | `abi_version` | ABI Pip-OS implements, `(major << 16) \| minor` | stable |
| `0x04` | 4 | `size` | `128` | stable |
| `0x08` | 4 | `heap_base` | ROM `0x01000000`, program `0x01800000` | stable |
| `0x0C` | 4 | `heap_size` | `0x007F0000`, the region minus the 64 KiB stack | stable |
| `0x10` | 4 | `stack_top` | Same value as sp at entry | stable |
| `0x14` | 4 | `kind` | 0 ROM, 1 program | stable |
| `0x18` | 4 | `flags` | Reserved, 0 | draft |
| `0x1C` | 100 | `args` | NUL-terminated argument string from the launcher | draft |
| | 128 | | Total | |

Pip-OS writes the struct and the exit trampoline at the bottom of the image's stack area, at `stack_top - 0x10000`. Both sit in the image's own memory, so the image can overwrite them. Pip-OS never reads them back. An image that overwrites the trampoline must end with `exit`.

## Syscall convention

| Item | Rule |
|---|---|
| Instruction | `svc #0` |
| Number | r7 |
| Arguments | r0 to r3. Calls with more arguments take a pointer to a struct. |
| Return | r0. `>= 0` is success. A negative value is `-PIP_E*`. |
| Unknown number | Returns `-PIP_ENOSYS` |
| Preserved | r4 to r11, sp, lr |
| Clobbered | r0 to r3, r12, flags |
| Pointers | Pip-OS checks every pointer and length. The whole range must lie in the caller's image or heap region. Otherwise it returns `-PIP_EFAULT`. A program's input pointers may also point into the ROM slot, which it can read. |

`libpip.a` wraps each call as a C function with the name `pip_<name>`.

## Error codes

```c
#define PIP_EPERM      1   /* not allowed for this caller */
#define PIP_ENOENT     2   /* file, save or item not found */
#define PIP_EIO        5   /* SD card or device error */
#define PIP_EBADF      9   /* bad file handle */
#define PIP_ENOMEM    12   /* out of memory or handles */
#define PIP_EFAULT    14   /* bad pointer or range */
#define PIP_EBUSY     16   /* resource in use */
#define PIP_EEXIST    17   /* already exists */
#define PIP_EINVAL    22   /* bad argument */
#define PIP_ENOSPC    28   /* card full */
#define PIP_ERANGE    34   /* value out of range */
#define PIP_ENOSYS    38   /* unknown syscall */
#define PIP_ENOEXEC   40   /* the item failed validation */
#define PIP_ENODEV    41   /* hardware not present or removed */
#define PIP_ETIMEDOUT 42   /* wait timed out */
#define PIP_ECANCELED 43   /* the mode selector ended the program */
```

Only `holo_launch` and `holo_last_status` return `PIP_ECANCELED`. See [The mode selector and holotapes](#the-mode-selector-and-holotapes).

## Syscall table

Colours are `0x00RRGGBB`. Coordinates are in the logical 320x240 surface.

| Number | Name | Arguments | Return | Status |
|---|---|---|---|---|
| `0x01` | `draw_line` | `int32 x0, int32 y0, int32 x1, int32 y1` | 0 | stable |
| `0x02` | `draw_point` | `int32 x, int32 y, uint32 color` | 0 | stable |
| `0x03` | `draw_text` | `int32 x, int32 y, const char *text, uint32 scale` | Width drawn in pixels | stable |
| `0x04` | `clear` | `uint32 color` | 0 | stable |
| `0x05` | `gfx_info` | `pip_gfx_info_t *out` | 0 | draft |
| `0x06` | `rect` | `int32 x, int32 y, uint32 wh, uint32 fill`. `wh` is `(w << 16) \| h`. | 0 | draft |
| `0x07` | `polyline` | `const int16 *xy, uint32 count, uint32 closed` | 0 | draft |
| `0x08` | `arc` | `const pip_arc_t *a`: center, radius, start and end angle in degrees, fill | 0 | draft |
| `0x09` | `blit_1bpp` | `const pip_blit_t *b`: x, y, w, h, stride, data, color | 0 | draft |
| `0x0A` | `blit_rgb` | `const pip_blit_t *b`: x, y, w, h, stride, data as `0x00RRGGBB` | 0 | draft |
| `0x0B` | `set_clip` | `int32 x, int32 y, uint32 wh`. `wh = 0` clears the clip. | 0 | draft |
| `0x0C` | `set_color` | `uint32 fg, uint32 bg` | 0 | draft |
| `0x0D` | `text_metrics` | `const char *text, uint32 scale` | `(width << 16) \| height` | draft |
| `0x0E` | `present` | none | 0, or `-PIP_ENODEV`. Copies the back buffer to the display. | draft |
| `0x0F` | `set_font` | `uint32 font_id` | 0, or `-PIP_EINVAL` | draft |
| `0x10` | `read_buttons` | none | Bit mask of the buttons that are down. Bit 0 is the list push, `PIP_BTN_PUSH`. Bits 1 to 31 are 0. Never an error. | draft |
| `0x11` | `read_dial` | `uint32 dial`, a `PIP_DIAL_*` value, 0 to 2 | Position of that dial, 0 to 359, or `-PIP_EINVAL` for a dial above 2 | draft |
| `0x12` | `poll_event` | `pip_event_t *out` | 1 if an event was read, 0 if none | draft |
| `0x13` | `wait_event` | `pip_event_t *out, uint32 timeout_ms` | 1, or `-PIP_ETIMEDOUT` | draft |
| `0x14` | `read_mode` | none | Position of the mode selector, a `PIP_MODE_*` value, 0 to 4, or `-PIP_ENODEV` while Pip-OS knows no position. | draft |
| `0x20` | `tone` | `uint32 freq_hz, uint32 duration_ms` | 0 | stable |
| `0x21` | `sample` | `const uint8 *data, uint32 length` | 0. 8-bit unsigned, at the rate set by `sample_rate`, 8000 Hz unless set. | stable |
| `0x22` | `audio_stop` | none | 0 | draft |
| `0x23` | `volume` | `uint32 level`, 0 to 100 | Previous level. A ROM sets the master level and a program sets its own trim. See [Volume, master and trim](#volume-master-and-trim). | draft |
| `0x24` | `audio_status` | none | 1 if playing, 0 if idle | draft |
| `0x25` | `play_seq` | `const pip_note_t *notes, uint32 count` | 0 | draft |
| `0x26` | `sample_queue` | `const uint8 *data, uint32 length` | 0, or an error | draft |
| `0x27` | `sample_rate` | `uint32 hz`, 8000 or 37500 | Previous rate, or `-PIP_EINVAL` | draft |
| `0x28` | `sound_kind` | `uint32 kind`, 0 to 3 | Previous kind, or `-PIP_EINVAL` or `-PIP_EPERM` | draft |
| `0x29` | `sound_level` | `uint32 which, uint32 level`. `which` is a kind, 0 to 3, or `PIP_LEVEL_MASTER`, 4. `level` is 0 to 100, or `PIP_LEVEL_ASK` to read. | That level before the call, or `-PIP_EINVAL` or `-PIP_EPERM` | draft |
| `0x2A` | `sound_store` | none | 0, or `-PIP_EPERM`, `-PIP_ENOSPC` or `-PIP_EIO`. ROM only. | draft |
| `0x30` | `read_sensor` | `uint32 sensor, uint32 *value` | 0, or `-PIP_ENODEV` | stable |
| `0x31` | `sensor_available` | `uint32 sensor` | 1 or 0 | stable |
| `0x40` | `get_time` | `uint32 *unix_seconds` | 0, or `-PIP_ENODEV` when no clock is set | stable |
| `0x41` | `get_battery` | none | Percent, 0 to 100, or `-PIP_ENODEV` | stable |
| `0x42` | `ticks_ms` | none | Milliseconds since boot, wraps at 2^31, about 24.9 days. Measure the time from `a` to `b` as `(b - a) & 0x7FFFFFFF`. Plain unsigned subtraction is wrong across the wrap. | draft |
| `0x43` | `sleep_ms` | `uint32 ms` | 0, or `-PIP_ERANGE` above `0x7FFFFFFF` | draft |
| `0x44` | `exit` | `int32 status` | Does not return. The exit status is the low 8 bits. | draft |
| `0x45` | `sys_info` | `pip_sys_info_t *out`: board, ABI, Pip-OS version, hardware flags | 0 | draft |
| `0x46` | `mem_info` | `pip_mem_info_t *out`: heap base, size | 0 | draft |
| `0x47` | `power` | `uint32 op`: 0 reboot, 1 halt, 2 screen off, 3 screen on | 0, does not return, or `-PIP_EINVAL` | draft |
| `0x48` | `log` | `const char *text` | 0. Prints on the PL011. | draft |
| `0x49` | `rand` | none | Random value, 0 to 2^31 - 1, or `-PIP_EIO` | draft |
| `0x4A` | `set_time` | `uint32 unix_seconds` | 0, or `-PIP_EIO` if the clock chip write fails. ROM only. | draft |
| `0x50` | `read_save` | `const char *name, void *buf, uint32 size` | Bytes read | stable number, draft arguments |
| `0x51` | `write_save` | `const char *name, const void *buf, uint32 size` | Bytes written | stable number, draft arguments |
| `0x52` | `save_info` | `const char *name, uint32 *size` | 0 | draft |
| `0x53` | `save_delete` | `const char *name` | 0 | draft |
| `0x54` | `file_open` | `const char *path` | Handle `>= 0`. Read only. | draft |
| `0x55` | `file_read` | `int32 handle, void *buf, uint32 size` | Bytes read, 0 at end. `-PIP_ENODEV` for a handle whose tape left. | draft |
| `0x56` | `file_close` | `int32 handle` | 0 | draft |
| `0x57` | `dir_list` | `const char *path, pip_dirent_t *out, uint32 max, uint32 start` | Entries written | draft |
| `0x58` | `file_seek` | `int32 handle, uint32 offset` | 0, or `-PIP_EBADF`, `-PIP_EINVAL` or `-PIP_ENODEV`. Sets the position of the next `file_read`. | draft |
| `0x60` | `holo_enumerate` | `pip_holo_info_t *out, uint32 max` | Entries written | draft |
| `0x61` | `holo_launch` | `const char *name, const char *args` | Program exit status, 0 to 255. `-PIP_ENODEV` when the slot card was pulled while the program ran. `-PIP_ECANCELED` when the mode selector ended the program. `-PIP_ETIMEDOUT` when the hang rule ended it. ROM only. | draft |
| `0x62` | `holo_last_status` | none | Result of the last `holo_launch`, or `-PIP_ENOENT` | draft |
| `0x63` | `holo_eject_event` | none | Mask of `PIP_HOLO_EV_*` bits since the caller's last call, 0 for nothing. Clears the mask. Bit 3, `PIP_HOLO_EV_AT_BOOT`, comes beside `INSERTED` or `BAD` for a tape that was in when Pip-OS started. | draft |
| `0x64` | `holo_open` | `const char *name` | A file handle, 0 to 7, read only, at byte 0 of the item's file, or an error. | draft |

The argument lists of `read_save` and `write_save` are draft.

Buttons for `read_buttons`: bit 0 is the list push, `PIP_BTN_PUSH`. There is no other button. Sensors for `read_sensor`: 0 RTC, 1 battery, 2 geiger, 3 GPS, 4 accelerometer, 5 temperature, 6 heart rate. The sensor values come from Pip-OS and are stable.

Programs cannot call `holo_launch`, `power` or `set_time`. They get `-PIP_EPERM`. They also get it from `sound_store`, from a `sound_level` that sets a level, and from `sound_kind` for two of the four kinds. See [The three calls](#the-three-calls). A program may call `holo_open` and `file_seek`, as a ROM does.

A call that this version of Pip-OS does not implement returns `-PIP_ENOSYS`, like an unknown number.

## Display

Every image draws on a logical surface of 320x240 pixels. `gfx_info` reports it.

```c
typedef struct __attribute__((packed)) pip_gfx_info {
    uint16_t width;    /* 320 */
    uint16_t height;   /* 240 */
    uint32_t format;   /* 0: 0x00RRGGBB */
    uint32_t backend;  /* 0 HDMI framebuffer, 1 SPI TFT */
    uint32_t fg_default; /* colour of the configured screen scheme */
} pip_gfx_info_t;     /* 16 bytes */
```

| Offset | Size | Field |
|---|---|---|
| `0x00` | 2 | `width` |
| `0x02` | 2 | `height` |
| `0x04` | 4 | `format` |
| `0x08` | 4 | `backend` |
| `0x0C` | 4 | `fg_default` |

Drawing goes to a back buffer. `present` shows it. On HDMI, Pip-OS scales the surface by the largest whole factor that fits the framebuffer and centres it. The border around it is black. On the default 640x480 mode the factor is 2. On the SPI TFT it copies 1:1. The surface is the same on both backends, so one set of golden images covers both.

### Drawing state

Each image has its own drawing state. Pip-OS resets it when the image starts.

| State | Set by | Start value |
|---|---|---|
| Foreground colour | `set_color` | `fg_default` from `gfx_info` |
| Background colour | `set_color` | `PIP_COLOR_NONE` |
| Clip rectangle | `set_clip` | The whole surface |
| Font | `set_font` | 0 |

`PIP_COLOR_NONE` is `0x01000000`. As a background it means transparent. Pip-OS ignores the top byte of every other colour argument.

Every call clips to the clip rectangle and to the surface. Coordinates outside are legal and draw nothing. When the ROM starts, the back buffer is cleared to black. The boot screen stays until the ROM's first `present`.

### Drawing calls

| Call | Rules |
|---|---|
| `draw_line` | Foreground colour. Bresenham: along the longer axis each step moves one pixel. The other axis moves `round(i * minor / major)` at step `i`, with halves rounded away from the start point. Both end points are drawn. A line from a point to itself draws that point. |
| `draw_point` | Uses the colour argument, not the foreground colour. |
| `draw_text` | Glyphs in the foreground colour. If the background is not `PIP_COLOR_NONE`, each glyph cell is filled with it first. `x, y` is the top left corner. `scale` is 1 to 8, and each font pixel becomes a `scale` by `scale` block. The text is at most 255 bytes. Bytes outside 0x20 to 0x7E draw as `?`. Returns the width in pixels, 8 times `scale` per byte. Checks `scale` before the text pointer. |
| `text_metrics` | Same limits and check order as `draw_text`. Draws nothing. |
| `clear` | Fills the whole surface with the colour argument. Ignores the clip rectangle. |
| `rect` | `fill` 0 draws the outline, 1 fills. Foreground colour. The outline is the first and last row and column, so a rectangle 1 or 2 pixels wide or high is filled. A zero width or height draws nothing. |
| `polyline` | `xy` holds `count` pairs of `int16 x, y`. `count` is 2 to 256. `closed` 0 leaves it open, 1 joins the last point to the first. Foreground colour. Checks the limits, then copies the points in. |
| `arc` | See `pip_arc_t`. Foreground colour. Copies the struct in, then checks the limits. |
| `blit_1bpp` | See `pip_blit_t`. Rows are packed most significant bit first. Set bits draw in `color`. Clear bits draw nothing. |
| `blit_rgb` | See `pip_blit_t`. Each pixel is a `uint32` `0x00RRGGBB`. `color` is ignored. |
| `set_clip` | `wh = 0` resets the clip to the whole surface. A non-zero `wh` with a zero width or height returns `-PIP_EINVAL`. The rectangle is cut to the surface. A rectangle entirely outside leaves an empty clip, and nothing draws until the next `set_clip`. |
| `set_font` | Font 0 is the 8x16 system font. ABI 1.0 has no other font, so any other value returns `-PIP_EINVAL`. |
| `present` | Copies the back buffer to the display. The back buffer keeps its content. Returns `-PIP_ENODEV` with no framebuffer or one smaller than 320x240. |

A bad limit, such as `scale` 9, `count` 1 or a `fill`, `closed` or blit `flags` value out of range, returns `-PIP_EINVAL`.

```c
typedef struct __attribute__((packed)) pip_arc {
    int16_t  cx, cy;      /* center */
    uint16_t radius;      /* 1 to 512 */
    uint16_t start_deg;   /* 0 to 359 */
    uint16_t end_deg;     /* 0 to 360 */
    uint16_t fill;        /* 0 outline, 1 filled slice */
} pip_arc_t;              /* 12 bytes */

typedef struct __attribute__((packed)) pip_blit {
    int16_t  x, y;        /* top left corner on the surface */
    uint16_t w, h;        /* 1 to 320, 1 to 240 */
    uint16_t stride;      /* bytes from one row to the next */
    uint16_t flags;       /* 0 */
    uint32_t data;        /* pointer to the first row */
    uint32_t color;       /* blit_1bpp only */
} pip_blit_t;             /* 20 bytes */
```

Angles are in degrees, clockwise on the screen, from the positive x axis. So 90 points down. The arc runs clockwise from `start_deg` to `end_deg`. If `end_deg` is not above `start_deg`, it passes through 0. `start_deg` 0 with `end_deg` 360 is a full circle.

The disk of an arc is every pixel with `dx^2 + dy^2 <= r^2 + r`. The outline is the disk pixels with at least one of their four neighbours outside the disk. A pixel is drawn when its angle lies between the start and end rays, both rays included. The rays come from a table of `round(65536 * sin(d))` for whole degrees, and the test uses exact integer cross products. A filled slice includes the centre.

A row of `blit_1bpp` is `(w + 7) / 8` bytes. A row of `blit_rgb` is `4 * w` bytes. `stride` must be at least one row. A blit copies its struct in and checks it. Then Pip-OS checks the range from `data` to the end of the last row, `stride * (h - 1)` plus one row. A bad range returns `-PIP_EFAULT` and draws nothing.

## Input

The input follows the control layout of the device. It has seven controls. An image handles three of them. Pip-OS handles the four others itself and tells the image what it did.

| Control | Part | Handled by | What an image gets |
|---|---|---|---|
| Mode selector | A switch with five positions | Pip-OS, which keeps the position | `read_mode` and `PIP_EV_MODE` |
| List knob | An endless knob with a push | The image | `read_dial` and `PIP_EV_DIAL` with `PIP_DIAL_LIST`. For the push, `read_buttons` and `PIP_EV_BUTTON` with `PIP_BTN_PUSH`. |
| Submenu wheel | An endless wheel | The image | `read_dial` and `PIP_EV_DIAL` with `PIP_DIAL_SUB` |
| Radio tuner | An endless knob | The image | `read_dial` and `PIP_EV_DIAL` with `PIP_DIAL_TUNE` |
| Volume wheel | An endless wheel | Pip-OS, which moves the master level | `PIP_EV_SYSTEM` with `PIP_SYSEV_MASTER` |
| Flashlight button | A button | Pip-OS, which turns the screen white and back | `PIP_EV_SYSTEM` with `PIP_SYSEV_SCREEN` |
| Power button | A button | Pip-OS, which turns the screen off and on, and halts after a long hold | `PIP_EV_SYSTEM` with `PIP_SYSEV_SCREEN`. Nothing for the halt. |

[BOARD_SUPPORT.md](./BOARD_SUPPORT.md#pip-boy-controls) has the pin of each control. [System controls](#system-controls) has the rules of the four controls that Pip-OS handles.

Pip-OS implements this section and the next one, and its own documents list its known limits. It has run these controls in QEMU only. No real board has shown them.

```c
/* Buttons: the bit of read_buttons and the code of PIP_EV_BUTTON */
#define PIP_BTN_PUSH         0     /* the push of the list knob */
#define PIP_BTN_COUNT        1

/* Dials: the argument of read_dial and the code of PIP_EV_DIAL */
#define PIP_DIAL_LIST        0     /* the list knob */
#define PIP_DIAL_SUB         1     /* the submenu wheel */
#define PIP_DIAL_TUNE        2     /* the radio tuner */
#define PIP_DIAL_COUNT       3
#define PIP_DIAL_MAX         359   /* read_dial: 0 to 359 degrees */
#define PIP_DIAL_DETENT_DEG  15    /* one detent */

/* Positions of the mode selector: read_mode and the value of PIP_EV_MODE */
#define PIP_MODE_STAT        0
#define PIP_MODE_INV         1
#define PIP_MODE_DATA        2
#define PIP_MODE_MAP         3
#define PIP_MODE_RADIO       4
#define PIP_MODE_COUNT       5

/* Event types */
#define PIP_EV_BUTTON        1
#define PIP_EV_DIAL          2
#define PIP_EV_TAPE          3     /* holotape slot change */
#define PIP_EV_MODE          4     /* new position of the mode selector */
#define PIP_EV_SYSTEM        5     /* something Pip-OS did for a control */

/* Values of PIP_EV_BUTTON */
#define PIP_EV_RELEASE       0
#define PIP_EV_PRESS         1
#define PIP_EV_LONG          2
#define PIP_EV_CLICK         3

/* Codes of PIP_EV_SYSTEM */
#define PIP_SYSEV_SCREEN     0     /* value: the new screen state */
#define PIP_SYSEV_MASTER     1     /* value: the new master level, 0 to 100 */

/* Screen states: the value of a PIP_SYSEV_SCREEN event */
#define PIP_SCREEN_OFF       0
#define PIP_SCREEN_ON        1
#define PIP_SCREEN_LIGHT     2

/* Times and steps. PIPOS.CFG can replace the first three, so an image never assumes them. */
#define PIP_LONG_PUSH_MS     600   /* built-in hold time of PIP_EV_LONG */
#define PIP_POWER_HOLD_MS    3000  /* built-in hold time of the power button's halt */
#define PIP_VOLUME_STEP      5     /* built-in change of the master per detent of the volume wheel */
#define PIP_MODE_EXIT_MS     1000  /* Pip-OS ends a program that still runs this long after a new position */
#define PIP_EVENT_QUEUE      32    /* events the queue holds */
```

Pip-OS also takes every control from its serial console and its script channel, for development and tests. Which key or command stands for which control is Pip-OS's own matter and not part of this contract, with two exceptions. The characters `1` to `5` on the serial console, which [Console input a tool may rely on](./BOOT_PROTOCOL.md#console-input-a-tool-may-rely-on) fixes as the positions 0 to 4 of the mode selector. The script key `dial_push`, which stands for the push of the list knob: `key dial_push 1` is its press and `key dial_push 0` its release, timed as sent. Every other script key stays Pip-OS's own matter. Such an input acts as the control it stands for, by every rule of this document.

### Buttons

`read_buttons` returns the buttons that are down now, as a bit mask. It takes no argument and never returns an error.

| Bit | Name | Button |
|---|---|---|
| 0 | `PIP_BTN_PUSH` | The push of the list knob |
| 1 to 31 | | No button. Always 0. |

The mask comes from the held state of the push, not from the event queue. So it stays right after a queue overflow.

The flashlight button and the power button are not buttons of this call. They never show in the mask, and they never send a `PIP_EV_BUTTON` event.

### Dials

`read_dial` takes the number of a dial and returns its position in degrees.

| `dial` | Name | Knob | Return |
|---|---|---|---|
| 0 | `PIP_DIAL_LIST` | The list knob | Position, 0 to 359 |
| 1 | `PIP_DIAL_SUB` | The submenu wheel | Position, 0 to 359 |
| 2 | `PIP_DIAL_TUNE` | The radio tuner | Position, 0 to 359 |
| 3 or more | | No such dial | `-PIP_EINVAL` |

One detent is 15 degrees, so a position is a multiple of 15 and a full turn is 24 detents. A clockwise detent adds 15, and 345 is followed by 0. Each dial has its own position, and each starts at 0 at boot.

A position comes from a running total of that dial's detents since boot, so it does not depend on the event queue. It counts turns whose events were dropped and turns made while no image runs. An image start or end does not reset it.

The volume wheel is not a dial of this call. `read_dial(3)` returns `-PIP_EINVAL`, and no value of `dial` reads the wheel. An image reads the master level instead, see [The volume wheel](#the-volume-wheel).

Positive detents are clockwise. An image reads them this way, so that every image turns the same way:

| Dial | What a clockwise detent does |
|---|---|
| `PIP_DIAL_LIST` | Moves to the next row of a list, or makes a value larger |
| `PIP_DIAL_SUB` | Moves to the next sub-page |
| `PIP_DIAL_TUNE` | Moves to a higher frequency |

### Mode selector

The mode selector is a switch with five positions. The device names them STAT, INV, DATA, MAP and RADIO. A ROM uses the position as its tab. What an image shows in a position is its own choice.

Pip-OS keeps one position. It takes a new one only once the selector has settled in it. [BOARD_SUPPORT.md](./BOARD_SUPPORT.md#pip-boy-controls) says how it reads the lines. `read_mode` returns the position Pip-OS keeps. It takes no argument.

| Case | `read_mode` returns | `PIP_EV_MODE` |
|---|---|---|
| The selector rests in a position | That position: `PIP_MODE_STAT` 0, `PIP_MODE_INV` 1, `PIP_MODE_DATA` 2, `PIP_MODE_MAP` 3 or `PIP_MODE_RADIO` 4 | One event when Pip-OS takes the position, if it differs from the one it kept |
| The selector is between two positions | The position Pip-OS kept | None |
| The selector reports no position where it rests: a broken line, a broken common wire or two lines at once | The position Pip-OS kept | None |
| Pip-OS took no position since boot, with `PIP_HW_CONTROLS` set: the selector has reported none so far | `-PIP_ENODEV` | None. The first position Pip-OS takes later sends one event. |
| No expander, `PIP_HW_CONTROLS` clear, and no position set from the serial console or the script channel | `-PIP_ENODEV` | None |
| The expander stops answering while Pip-OS runs | The position Pip-OS kept | None |
| The serial console or the script channel sets a position | That position, as if the selector had reported it. It stays until the selector or another such input gives a new one. | One event, if it differs from the one Pip-OS kept |

- `-PIP_ENODEV` is the only error of `read_mode`. It comes only while Pip-OS has taken no position since boot. Once Pip-OS has taken one, `read_mode` returns a position until power-off.
- Pip-OS reads the selector before it starts the ROM. When the selector rests in a position at power-on, the first `read_mode` of the ROM returns it.
- The position belongs to the device. An image start or end does not change it.
- `PIP_EV_MODE` has `code` 0 and the new position as `value`, 0 to 4. The queue can drop it, and the queue is emptied at an image start and end. So the event is a hint and `read_mode` is the truth.
- A fast sweep over several positions sends an event only for the positions the selector settled in, often the last one alone. An image that gets `PIP_EV_MODE` may call `read_mode` and use that value.
- A ROM that gets `-PIP_ENODEV` picks a position itself, such as the last one it saved. With `PIP_HW_CONTROLS` clear the device has no selector. With the bit set, the selector gave no position yet, and the ROM may say so.
- A new position also ends a program, see [The mode selector and holotapes](#the-mode-selector-and-holotapes).

### Events

Events come from a queue of 32, `PIP_EVENT_QUEUE`. When the queue is full, the oldest event is dropped. The queue is emptied when an image starts and when it ends. Every input call takes new input first, so an image that only polls still sees events. `read_mode` is an input call too. `poll_event` checks its `out` pointer before it looks at the queue, so a bad pointer returns `-PIP_EFAULT` even when no event waits.

```c
typedef struct __attribute__((packed)) pip_event {
    uint32_t type;      /* PIP_EV_* */
    uint32_t code;
    int32_t  value;
    uint32_t time_ms;   /* ticks_ms when Pip-OS registered the event */
} pip_event_t;          /* 16 bytes */
```

| `type` | Name | `code` | `value` |
|---|---|---|---|
| 1 | `PIP_EV_BUTTON` | `PIP_BTN_PUSH`, 0. No other button exists. | `PIP_EV_RELEASE` 0, `PIP_EV_PRESS` 1, `PIP_EV_LONG` 2 or `PIP_EV_CLICK` 3. See [The list push](#the-list-push). |
| 2 | `PIP_EV_DIAL` | The dial: `PIP_DIAL_LIST` 0, `PIP_DIAL_SUB` 1 or `PIP_DIAL_TUNE` 2 | Signed detents, never 0. Positive is clockwise. One event may carry several detents. |
| 3 | `PIP_EV_TAPE` | 0 | `PIP_HOLO_EV_*` bits for one change of the holotape slot, a read error on a mounted card included. See [Holotapes](#holotapes). |
| 4 | `PIP_EV_MODE` | 0 | The new position of the mode selector, 0 to 4. See [Mode selector](#mode-selector). |
| 5 | `PIP_EV_SYSTEM` | `PIP_SYSEV_SCREEN`, 0 | The new screen state: `PIP_SCREEN_OFF` 0, `PIP_SCREEN_ON` 1 or `PIP_SCREEN_LIGHT` 2. See [Screen states](#screen-states). |
| 5 | `PIP_EV_SYSTEM` | `PIP_SYSEV_MASTER`, 1 | The new master level, 0 to 100. See [The volume wheel](#the-volume-wheel). |

An image ignores an event whose `type` it does not know. It also ignores a `PIP_EV_SYSTEM` event whose `code` it does not know. A later minor version may add either.

A turn of the volume wheel never sends `PIP_EV_DIAL`. The flashlight button and the power button never send `PIP_EV_BUTTON`.

`time_ms` is the `ticks_ms` time when Pip-OS registered the event. The list push and the four encoders are sampled every 10 ms, so the stamp of a press, a release or a turn comes within about 10 ms of the change, after the 20 ms debounce of the push. The mode selector and the two buttons are read through the expander, every 20 ms while Pip-OS does its [control work](#control-work), so their stamp can come later. Input from the serial console or the script channel is stamped when Pip-OS reads it, which can be later than the key press. It is never later than the `ticks_ms` value an image reads after it gets the event. Stamps follow `ticks_ms`, so they wrap when it wraps. Between wraps, stamps of successive events never go backwards. Compare stamps the way the `ticks_ms` row of the syscall table says to compare `ticks_ms` values.

`wait_event` blocks until an event arrives or `timeout_ms` passes. A timeout of 0 does not block. `0xFFFFFFFF` waits forever. Any other value above `0x7FFFFFFF` returns `-PIP_ERANGE`. It checks `timeout_ms`, then `out`, before it waits. It returns `-PIP_ETIMEDOUT` only when the queue is empty at the deadline, and then writes nothing. An event that arrives just after the deadline is returned.

### The list push

Pip-OS times the push of the list knob. An image keeps no timer for it. Every press ends as one of two things: a click or a long push.

| Rule | Detail |
|---|---|
| `PIP_EV_PRESS` | Sent when the push goes down, after the 20 ms debounce |
| The hold time | 600 ms, `PIP_LONG_PUSH_MS`, unless `PIPOS.CFG` sets `[input] long_push_ms`. See [Control settings](#control-settings). |
| `PIP_EV_LONG` | Sent once for a press that lasts the hold time or longer. Pip-OS sends it as soon as it sees that the hold time has passed since the press, so as a rule while the push is still down. Its `time_ms` is the press plus the hold time, or later. |
| `PIP_EV_RELEASE` | Sent when the push goes up, for every press |
| `PIP_EV_CLICK` | Sent right after the `PIP_EV_RELEASE` of a press that got no `PIP_EV_LONG`, with the same `time_ms` |
| Click or long push | The stamps decide. A release less than the hold time after its press makes a click. A release at the hold time or later makes a long push. A press never gets both, and never neither, with one exception. When the kernel never received the release of a press, because the input queue in front of it overflowed, the hold time is unknown. That press ends with its release event alone: no click and no long push. |
| Order of a click | `PIP_EV_PRESS`, `PIP_EV_RELEASE`, `PIP_EV_CLICK` |
| Order of a long push | `PIP_EV_PRESS`, `PIP_EV_LONG`, `PIP_EV_RELEASE` |
| A release Pip-OS takes late | When the stamps of the press and the release are the hold time or more apart and no `PIP_EV_LONG` was sent yet, Pip-OS sends `PIP_EV_LONG` first, then `PIP_EV_RELEASE`. So an image that reads its events late still gets what the user did. |
| No repeat | A held push sends nothing between `PIP_EV_PRESS` and `PIP_EV_LONG`, and nothing between `PIP_EV_LONG` and `PIP_EV_RELEASE`. No button repeats. |
| A push that is down when an image starts or ends | It belongs to no image. Pip-OS sends no further event for it: no `PIP_EV_LONG`, no `PIP_EV_RELEASE` and no `PIP_EV_CLICK`. `read_buttons` still shows bit 0 until the release. The next press starts fresh. |
| A full queue | The queue drops its oldest event, whichever it is. Each of the four values stands alone, so a dropped one changes the meaning of no other. |

An image selects on `PIP_EV_CLICK` and goes back on `PIP_EV_LONG`. It needs no state from one event to the next, so a lost event cannot turn a back into a select. `PIP_EV_PRESS` and `PIP_EV_RELEASE` are for an image that shows the push or times it in its own way, such as a game.

A push that is down across an image start or end sends nothing, so that a press which ended a program cannot select in the ROM behind it.

### What an image reads at start

The event queue is emptied when an image starts and when it ends. So no event tells an image the state it starts in. A ROM that waited inside `holo_launch` got none of the events of that time: they went to the program.

| When | What the image reads |
|---|---|
| A ROM, at start | `sys_info` for `PIP_HW_CONTROLS` in `hw_flags` and `PIP_START_DEFAULTS` in `start_flags`. `read_mode` for the position. `sound_level(PIP_LEVEL_MASTER, PIP_LEVEL_ASK)` for the master. |
| A ROM, after each `holo_launch` returns, whatever it returned | `read_mode` and the master again, since the selector and the volume wheel may have moved while the program ran. Also `holo_eject_event`, as [What a ROM does](#what-a-rom-does) says. |
| A program, at start | `read_mode`, if it uses the position |
| Any image, on `PIP_EV_MODE` | `read_mode`, if it wants the position the selector rests in now and not each one it passed |

No call reads the screen state, see [What the input leaves open](#what-the-input-leaves-open).

## System controls

Four controls work the same whatever runs: a ROM, a program or no image. Pip-OS handles them itself. So no image can turn them off, and a program that holds the device cannot keep its user from the volume, the light, the power button or the way out.

| Control | What Pip-OS does | What the running image gets |
|---|---|---|
| Volume wheel, each detent | Moves the master level by the volume step, 5 unless set, up for a clockwise detent and down for the other way. It keeps the master in 0 to 100. See [The volume wheel](#the-volume-wheel). | `PIP_EV_SYSTEM` with `PIP_SYSEV_MASTER` and the new master |
| Flashlight button, at its press | Changes the screen state: to `PIP_SCREEN_ON` from `PIP_SCREEN_LIGHT`, and to `PIP_SCREEN_LIGHT` from the two other states. See [Screen states](#screen-states). | `PIP_EV_SYSTEM` with `PIP_SYSEV_SCREEN` and the new state |
| Flashlight button, held or released | Nothing | Nothing |
| Power button, released before the power hold time | A power click. At the release it changes the screen state: to `PIP_SCREEN_ON` from `PIP_SCREEN_OFF`, and to `PIP_SCREEN_OFF` from the two other states. | `PIP_EV_SYSTEM` with `PIP_SYSEV_SCREEN` and the new state |
| Power button, down for the power hold time | Halts, as `power` with `op` 1 does, as soon as Pip-OS sees that the time has passed, with the button still down. The power hold time is 3000 ms unless set. | Nothing. The image does not run again. |
| Power button, still down at the power restart time | Restarts the device after the halt screen. Until then the processor has not stopped. See [A long hold of the power button](#a-long-hold-of-the-power-button). | Nothing |
| Mode selector, a new position | Keeps the position. Ends a program that still runs 1000 ms later. See [The mode selector and holotapes](#the-mode-selector-and-holotapes). | `PIP_EV_MODE` with the new position |

These rules hold for all four:

- None of them sends `PIP_EV_BUTTON` or `PIP_EV_DIAL`, and none shows in `read_buttons` or `read_dial`.
- Pip-OS sends each event to the image that runs: the program while one runs, else the ROM. With no image running, Pip-OS acts the same and sends no event.
- Pip-OS never writes the card for them. What must last past power-off, a ROM stores.
- No button repeats. The flashlight button acts once for each press.
- Pip-OS debounces the two buttons over two reads of the expander, 40 ms.
- Pip-OS ignores a flashlight or power button that reads pressed when Pip-OS starts, until it has read released once. So a line shorted to ground is a dead button, not a halt at every boot.
- The power hold counts from the read that first shows the button down. When it halts, the release does nothing more.
- A halt by the power button gives the image no time to save. So a ROM stores what must last when it changes, not at power-off.
- With `[input] power_hold_ms = 0` the power button never halts, and every press of it is a power click at its release, however long it lasted.

### Screen states

The screen has one state with three values. It is `PIP_SCREEN_ON` at boot.

| State | Value | What the display shows |
|---|---|---|
| `PIP_SCREEN_OFF` | 0 | Black |
| `PIP_SCREEN_ON` | 1 | What the image presents, or the console when the image has not called `present` yet |
| `PIP_SCREEN_LIGHT` | 2 | White, `0x00FFFFFF`, on the whole display, the border around the surface included. This is the flashlight. |

Four things change the state. Each row is the state before, and each cell the state after.

| State before | Flashlight press | Power click | `power` with `op` 2 | `power` with `op` 3 |
|---|---|---|---|---|
| `PIP_SCREEN_ON` | `PIP_SCREEN_LIGHT` | `PIP_SCREEN_OFF` | `PIP_SCREEN_OFF` | `PIP_SCREEN_ON`, no change |
| `PIP_SCREEN_LIGHT` | `PIP_SCREEN_ON` | `PIP_SCREEN_OFF` | `PIP_SCREEN_OFF` | `PIP_SCREEN_ON` |
| `PIP_SCREEN_OFF` | `PIP_SCREEN_LIGHT` | `PIP_SCREEN_ON` | `PIP_SCREEN_OFF`, no change | `PIP_SCREEN_ON` |

- In every state, drawing and `present` keep working on the back buffer and return what they return in `PIP_SCREEN_ON`. `PIP_SCREEN_OFF` and `PIP_SCREEN_LIGHT` only hide the result.
- A change to `PIP_SCREEN_ON` shows the back buffer as it is now, or the console when the image has not called `present` yet.
- The state belongs to the device. An image start or end does not change it. A program launched in `PIP_SCREEN_OFF` runs unseen.
- `PIP_SCREEN_OFF` is not a lock. Every control keeps working, every event still arrives and sound keeps playing. An image that wants a standby makes it itself when it gets `PIP_SCREEN_OFF`: it can stop its sound, store its state and drop the other events until `PIP_SCREEN_ON` comes.
- `PIP_SCREEN_LIGHT` has no time limit. It ends by the flashlight button, by a power click or by `power`.
- Pip-OS sends one `PIP_SYSEV_SCREEN` event for each change that a button makes, with the new state as `value`. A button always changes the state, so each flashlight press and each power click sends one.
- A `power` call sends no event, whether it changes the state or not. The caller knows what it asked for.
- A program cannot call `power` and gets `-PIP_EPERM`. It gets the `PIP_SYSEV_SCREEN` events while it runs.
- There is no brightness. The screen is off, on or white.

### The mode selector and holotapes

A program holds the whole device while it runs. The mode selector is the way out of it that does not depend on the program's code.

| Rule | Detail |
|---|---|
| What starts the time | A new position that Pip-OS takes while a program runs, in step 3 of [Launching](#launching). The first position Pip-OS takes since boot counts too. |
| The time | 1000 ms, `PIP_MODE_EXIT_MS`, counted from the `time_ms` of that position's `PIP_EV_MODE`. It is not a setting. |
| What the program gets | The `PIP_EV_MODE` event, like a ROM. It can save and call `exit` within the time. |
| A program that ends within the time | `holo_launch` returns what it returns for any program that ends by itself: the exit status, 0 to 255 |
| A program that still runs when the time has passed | Pip-OS ends it at its next syscall of any kind after the time has passed, before that call runs. A call in progress when the time passes, such as a `sleep_ms`, runs to its end first. A program that makes no syscall runs on, until the [hang rule](#hang-recovery) ends it. With `hang_ms = 0` it runs on for good. |
| The line | Pip-OS prints `ev=holo_kill reason=mode pc=<pc>`, where `pc` is the program counter at the syscall where Pip-OS ended the program, in the same format as for a fault |
| What `holo_launch` returns | `-PIP_ECANCELED`, -43. `holo_last_status` returns it too. |
| After the end | Step 4 of [Launching](#launching) runs as for any ended program. The ROM's queue is empty, so the ROM calls `read_mode`. The time ends with the program: the next program starts with none. |
| A second new position within the time | It sends its own `PIP_EV_MODE`. It does not start the time again and does not stop it, even when it is the position the selector had at first. |
| A new position before the program runs | A position Pip-OS takes before step 3, the load of step 1 included, starts no time |
| A slot card pulled as well | When the tape of a running program has left and the time has passed at the same syscall, the eject wins: `holo_launch` returns `-PIP_ENODEV` and the line says `reason=eject` |
| A ROM | The mode selector never ends a ROM |
| An item that a ROM plays or shows | It is no program and never runs inside `holo_launch`, so the mode selector ends nothing. The selector ends a program only. What a ROM does with such an item at a new position is the ROM's choice. |
| No way to turn it off | No call and no key of `PIPOS.CFG` turns this rule off |

A ROM treats `-PIP_ECANCELED` as an ordinary end: its user turned the selector, so it shows the tab of the new position. A program that keeps a game state saves it when it gets `PIP_EV_MODE` and then calls `exit`.

Pip-OS takes a new position only while it does its [control work](#control-work). A program that makes none of those calls is not ended by the selector.

### Control work

Pip-OS reads the mode selector, the flashlight button and the power button through a port expander. It reads the expander from its main loop, once every 20 ms, and not from an interrupt. While an image runs, it does this control work at least inside these calls: `sleep_ms`, `poll_event`, `wait_event`, `read_buttons`, `read_dial`, `read_mode`, `file_read`, `holo_enumerate` and `holo_eject_event`. While no image runs, it does it in its own main loop.

| Control | While the image makes none of those calls |
|---|---|
| Mode selector | Pip-OS takes no new position. It takes the position the selector rests in at the next control work. |
| Flashlight button, power button | Pip-OS misses a press that begins and ends in that time. A power button held through that time starts its hold at the next control work. |
| List push and the three dials | Pip-OS loses nothing. The timer tick samples them, so `read_buttons` and `read_dial` stay right. Their events wait in the queue, which holds 32. |
| Volume wheel | Pip-OS loses no detent. The timer tick samples the wheel. Pip-OS moves the master at the next control work. |

A `wait_event` or a `sleep_ms` in progress does control work the whole time it waits.

### The control expander

`PIP_HW_CONTROLS` in the `hw_flags` of [`sys_info`](#system-information) says whether the expander answered at boot.

| Case | `PIP_HW_CONTROLS` | Mode selector | Flashlight and power buttons | List push, dials and volume wheel |
|---|---|---|---|---|
| The expander answered at boot | Set | Read | Read | Work |
| The expander did not answer at boot | Clear until the next power-on. Pip-OS does not look for it again. | `read_mode` returns `-PIP_ENODEV` until the serial console or the script channel sets a position | No button. The screen state changes only by `power`, or from the serial console or the script channel. | Work. They sit on the board's own pins, and Pip-OS cannot detect them. |
| The expander stops answering later | Stays set. The bit never changes while Pip-OS runs. | Pip-OS keeps the position it had | Nothing happens while it is away. Pip-OS drops a press in progress, with no screen change and no halt. | Work |
| The expander answers again | Set | Read again. A new position sends `PIP_EV_MODE`. | Read again. Pip-OS ignores a button that reads pressed then, until it has read released once. | Work |

The bit says nothing about the four encoders and the list push. A board without them reads no turn and no press, and no flag tells.

### Control settings

`PIPOS.CFG` takes four keys in a section `[input]`. Pip-OS reads them once at boot.

| Key | Values | Built-in value | What it sets |
|---|---|---|---|
| `long_push_ms` | 300 to 2000 | 600, `PIP_LONG_PUSH_MS` | The hold time of `PIP_EV_LONG`, in milliseconds |
| `power_hold_ms` | 0, or 1000 to 10000 | 3000, `PIP_POWER_HOLD_MS` | The time the power button stays down before Pip-OS halts, in milliseconds. 0 means the button never halts. |
| `power_restart_ms` | 0, or above `power_hold_ms` and at most 30000 | 10000 | The time from the first press of the power button to the restart after a halt, in milliseconds. 0 means the button never restarts. See [A long hold of the power button](#a-long-hold-of-the-power-button). |
| `volume_step` | 1 to 25 | 5, `PIP_VOLUME_STEP` | The change of the master for one detent of the volume wheel |

- Each value is a whole decimal number. An absent key keeps the built-in value. A value outside its limits is a bad value: the key keeps the built-in value, as every key of `PIPOS.CFG` does.
- `power_restart_ms` is judged against the `power_hold_ms` in use. When the built-in 10000 is not above it either, with `power_hold_ms = 10000`, the button never restarts.
- No call reads or changes these four values, and `PIPOS.SET` does not hold them. An image never assumes them.
- The 20 ms debounce of the push, the 1000 ms of `PIP_MODE_EXIT_MS` and the queue of 32 are not settings.

```ini
[input]
long_push_ms = 600
power_hold_ms = 3000
power_restart_ms = 10000
volume_step = 5
```

### What a holotape sees and may do

| Item | For a program |
|---|---|
| `read_buttons`, `read_dial`, `read_mode`, `poll_event`, `wait_event` | The same calls with the same results as for a ROM |
| Events | `PIP_EV_BUTTON`, `PIP_EV_DIAL`, `PIP_EV_MODE` and `PIP_EV_SYSTEM`, as a ROM gets them. Never `PIP_EV_TAPE`. |
| List knob, submenu wheel, radio tuner | Its own to use while it runs. The ROM gets none of their events. |
| Volume wheel | Moves the master, not the program's trim. The program gets `PIP_SYSEV_MASTER` with the master. Its own `volume` call still sets its trim. |
| Flashlight button, power button | Work as always. The program gets `PIP_SYSEV_SCREEN`. It cannot call `power`: `-PIP_EPERM`. |
| Mode selector | The program gets `PIP_EV_MODE`, and `read_mode` returns the position. It has 1000 ms to save and call `exit`. Then Pip-OS ends it. |
| What it may not do | Turn a system control off, take its event away from Pip-OS, or keep running past the mode selector |

### What the input leaves open

- A call that reads the screen state. An image that starts takes the screen as on and follows `PIP_SYSEV_SCREEN` from there. A ROM that comes back from `holo_launch` does not learn a change made while the program ran.
- What an image shows in each position of the mode selector.
- A time bound for the selector and the two buttons while an image does no control work.

## Hang recovery

State: Pip-OS has every rule of this section: the hang rule, the long hold of the power button, the hardware watchdog, the `[watchdog]` keys and `ev=reset`.

A Pip-Boy that hangs restarts by itself. Pip-OS keeps one time stamp, "the main context made progress". The stamp moves at each of these:

- the entry to a call that a ROM or a program makes, and the return from it,
- the start of a ROM or a program, and its end,
- each poll of the controls, the [control work](#control-work),
- each pass of the idle loop of Pip-OS,
- each block read and each block write of a card, so a long load counts as progress,
- each step of 100 ms or less of a wait inside Pip-OS, such as the pause after a ROM ends,
- each line of a long reply that Pip-OS sends on the serial console, such as a dump of the screen.

The timer tick reads the stamp. When the stamp has not moved for `hang_ms`, the tick acts on what runs.

| What made no progress for `hang_ms` | What Pip-OS does |
|---|---|
| A program | Ends the program and prints `ev=holo_kill reason=hang pc=<pc>`, where `pc` is the program counter where the tick found it. The ROM gets the screen back, as after an eject. `holo_launch` returns `-PIP_ETIMEDOUT`, -42, and `holo_last_status` returns it too. |
| A program that Pip-OS told to end, still running `hang_ms` after Pip-OS told it | Prints `ev=hang what=tape ms=<n>`, then restarts the device |
| The ROM | Prints `ev=hang what=rom ms=<n>`, then restarts the device |
| Pip-OS with no ROM running | Prints `ev=hang what=kernel ms=<n>`, then restarts the device |

- For a program that Pip-OS told to end, the second `hang_ms` counts from the moment Pip-OS told it, not from the stamp.
- When the stamp moves again before that second `hang_ms` ends, no restart comes. The rule counts from the stamp again, as before Pip-OS told the program.
- `ms` is the time since the stamp last moved, in milliseconds.
- With `hang_ms = 0` the rule is off. A ROM, a program or Pip-OS that makes no progress then runs on. The mode selector cannot end such a program, and the hardware watchdog does not catch it either, since the timer tick still kicks it.
- The rule sleeps during the boot. It wakes when the ROM gets its first instruction, or when the idle loop of Pip-OS starts.
- The rule is software on the timer tick. It runs on every board and in QEMU.
- Pip-OS sends the `hang` line to the serial port only, with a sender that never waits on the port. When the port takes no byte, the line comes cut short or not at all. The restart happens in every case.
- A restart by this rule is the restart of `power` with `op` 0: `power_reboot()` of RobCo-Core, which resets the board through the PM watchdog with a short timeout. Pip-OS prints no `reboot` line before it: `hang` is the last line, as [Whose line a marker is](./BOOT_PROTOCOL.md#whose-line-a-marker-is) says for a watchdog.
- A program that makes no syscall runs until this rule ends it, or for good with `hang_ms = 0`. The mode selector alone cannot end it, see [The mode selector and holotapes](#the-mode-selector-and-holotapes).

### A long hold of the power button

The power button restarts a device that its user cannot reach any other way.

The halt of today masks interrupts and sleeps for good, so nothing could read the button after it. With a restart time in use, the halt comes in two parts. In this order:

1. At `power_hold_ms`, Pip-OS does everything a halt does before the processor stops. It ends what runs, draws the halt screen and prints `ev=halt`. It does not stop the processor yet.
2. While the button stays down, Pip-OS keeps its timer tick and keeps reading the button.
3. When the button is released before `power_restart_ms`, Pip-OS stops the processor for good, as a halt does today. Only a power cycle wakes it.
4. When the button is still down at `power_restart_ms`, counted from the first press, Pip-OS prints `ev=reboot source=hold` and restarts the device, as `power` with `op` 0 does.

- `halt` comes at `power_hold_ms`, every time. `reboot source=hold` comes only for a restart, after `halt`. This is the one case where a `halt` line of a boot is followed by a `reboot` line of the same boot.
- With `power_restart_ms = 0`, or a `power_restart_ms` not above `power_hold_ms`, Pip-OS stops the processor at once at `power_hold_ms`, as today. With `power_hold_ms = 0` the button never halts, so it never restarts either.
- When the main context is dead, nothing reads the button. The hang rule has restarted the device by then, unless `hang_ms = 0`.

### The hardware watchdog

The chip's own watchdog, the PM watchdog of RobCo-Core's `wdog.h`, also restarts a device whose timer tick has stopped. It sits behind the key `[watchdog] hardware`.

- With `hardware = on`, Pip-OS arms the watchdog at 15999 ms once the boot ends, when the hang rule wakes. The timer tick kicks it.
- A halt stops it. A panic leaves it running: the panic screen shows for up to 16 seconds, then the device restarts. The watchdog prints no line.
- When the watchdog fails to start, Pip-OS prints `ev=wdog result=off timeout_ms=15999` and runs on without it. The hang rule still runs.
- The built-in value is `off`. QEMU restarts the machine at the moment the watchdog is armed and never counts. So a QEMU test with `hardware = on` sees that restart and nothing more. See [What QEMU cannot test](./TESTING.md#what-qemu-cannot-test).

### Recovery settings

`PIPOS.CFG` takes two keys in a section `[watchdog]`, and `[input] power_restart_ms` of [Control settings](#control-settings). Pip-OS reads them once at boot.

| Key | Values | Built-in value | What it sets |
|---|---|---|---|
| `hang_ms` | 0, or 5000 to 60000 | 10000 | The time with no progress before the hang rule acts, in milliseconds. 0 turns the rule off. |
| `hardware` | `on` or `off` | `off` | Whether Pip-OS arms the hardware watchdog |

A value outside its limits is a bad value: the key keeps the built-in value, as every key of `PIPOS.CFG` does.

```ini
[watchdog]
hang_ms = 10000
hardware = off
```

### Why the device started

Right after `boot`, Pip-OS prints `ev=reset rsts=<hex>`, the raw reset status of the chip, PM_RSTS, from `power_reset_status()`. The meaning of each value is not specified yet: QEMU gives the same value after every reset, so no test can tell a cause.

## Rescue start

State: Pip-OS has every rule of this section. Deitrix reads `PIP_START_DEFAULTS`: with the flag set, it reads no save file, starts from its defaults and shows "Started with defaults." until the first event.

A Pip-Boy with a damaged ROM or a bad save must still start into something. A control held at power-on opens a rescue screen, and a missing or damaged ROM opens it by itself.

| Rule | Detail |
|---|---|
| The trigger | The push of the list knob, held from power-on until Pip-OS checks it, about one second into the boot. It is a native pin, so it works with a dead expander, and a lost expander can never trigger it. |
| What Pip-OS does | It mounts the card and reads `PIPOS.CFG`, as at every boot. It does not load the ROM. It prints `ev=rescue why=control` and shows the rescue screen. |
| A missing or damaged ROM | Pip-OS opens the same screen by itself, with `why=rom` and the Restart row only. The lines of today stay: `error`, `rom`, then `rescue why=rom` and `ready rom=0`. |
| The screen | Pip-OS draws it as text. It says why it opened. It shows the ROM file: present or not, valid or not, and its version. It shows `PIPOS.CFG` and the stored levels: read, or what was wrong. Then it shows the rows below. |
| The rows | The list knob moves the selection. Its push chooses a row once the push of the trigger was released. |
| The card | The rescue screen never writes to the card |

| Row | What it does |
|---|---|
| Start | Loads the ROM and goes on as a normal boot |
| Start with defaults | Ignores the stored levels, and starts the ROM with `PIP_START_DEFAULTS` set in `start_flags`. See [System information](#system-information). |
| Restart | Prints `ev=reboot source=rescue` and restarts the device, as `power` with `op` 0 does |

- When the ROM is missing or does not pass validation, the screen shows the Restart row only, whatever opened it.
- "Start with defaults" keeps `PIPOS.CFG`, since that file describes the wiring of the screen.
- A ROM that sees `PIP_START_DEFAULTS` does not read its save files and starts from its own defaults. It deletes nothing. Its next save replaces the file, as any save does.
- Sending a ROM over the serial line is not part of this. It is planned with the desktop tool, after the first release.

## Audio

There is one voice. `tone`, `sample` and `play_seq` return at once and the sound plays in the background. A new sound replaces the one that is playing.

| Call | Rules |
|---|---|
| `tone` | `freq_hz` 20 to 20000. `duration_ms` 1 to 60000. |
| `sample` | 8-bit unsigned mono at the rate set by `sample_rate`, 8000 Hz unless set. 128 is silence. A sample that starts and ends at 128 makes no step when the output rests at its midpoint, see [Rest level](#rest-level). 1 to 65536 bytes, so length 0 returns `-PIP_EINVAL`. Pip-OS checks the length before the pointer. It copies the data before it returns. |
| `play_seq` | `count` is 1 to 256. Pip-OS checks every note before anything plays. One bad note refuses the whole sequence. It copies the notes before it returns. |
| `volume` | 0 to 100. Returns the previous level. The start value comes from `PIPOS.CFG`, 100 without one. At 0 sounds still play silently and `audio_status` reports them. The level a ROM sets is the master, a program sets its own trim, the stored levels can replace the start value, and a sound that plays follows a new level as [Level changes](#level-changes) says. See [Volume, master and trim](#volume-master-and-trim). |
| `audio_status` | 1 while a sound the image started plays, or a queued sample waits. The power-on beep does not count. |
| `sample_queue` | Same format, limits, check order and error codes as `sample` for the length and the pointer. Pip-OS copies the data before it returns. If a `sample` or a queued sample plays, the data plays right after it with no gap, at the rate of that play. One sample can wait: when one already waits, the call returns `-PIP_EBUSY` and changes nothing. If no sample plays, `sample_queue` acts exactly like `sample`: it starts the data now and replaces a tone or a sequence. |
| `audio_stop` | Stops the sound and drops a waiting sample. Returns 0 also when nothing plays. |
| `sample_rate` | `hz` is 8000 or 37500. Sets the rate of `sample` and `sample_queue` and returns the rate set before the call. Any other value returns `-PIP_EINVAL` and changes nothing. See [Sample rate](#sample-rate). |
| `sound_kind` | `kind` is 0 to 3, a `PIP_SND_*` value. Sets the kind of the sounds the image starts after the call and returns the kind set before. It starts and stops nothing. A program may set two of the four kinds. See [Sound kinds and levels](#sound-kinds-and-levels). |
| `sound_level` | `which` is a kind, 0 to 3, or `PIP_LEVEL_MASTER`, 4, for the master. `level` is 0 to 100 to set that level, or `PIP_LEVEL_ASK` to read it. Returns the level before the call. A program may only read. See [The three calls](#the-three-calls). |
| `sound_store` | Writes the master and the four levels to the boot card. It starts no sound and cuts none. ROM only. See [Stored levels](#stored-levels). |

A value outside these limits returns `-PIP_EINVAL`. `tone`, `sample`, `sample_queue` and `play_seq` return `-PIP_EIO` when the audio driver refuses the sound. A call refused for its arguments plays nothing and leaves the current sound playing.

When several errors apply, a call returns the first one in this order:

1. A number out of its limits: `-PIP_EINVAL`. These are the frequency and duration of `tone`, the length of `sample` and `sample_queue`, the count of `play_seq`, the level of `volume`, the rate of `sample_rate`, the kind of `sound_kind` and the `which` and the level of `sound_level`.
2. A call or a value this caller may not use: `-PIP_EPERM`. For a program these are `sound_store`, a `sound_level` that sets a level, and `sound_kind` with `PIP_SND_RADIO` or `PIP_SND_SFX`.
3. A bad pointer: `-PIP_EFAULT`.
4. A bad note in `play_seq`: `-PIP_EINVAL`.
5. A sample already waiting, for `sample_queue`: `-PIP_EBUSY`.
6. The audio driver refuses the sound: `-PIP_EIO`.
7. A storage error, for `sound_store`: `-PIP_ENOSPC` for a full card, and `-PIP_EIO` for a missing card, a failed card or another file system error. These are the codes of the save calls, see [Files](#files).

So `sample_queue` with a bad length or pointer returns that error even when a sample already waits. A program that calls `sound_level` with a `which` of 5 and a level of 50 gets `-PIP_EINVAL`, not `-PIP_EPERM`. A program that calls `sound_store` with no card gets `-PIP_EPERM`, not `-PIP_EIO`.

A refused call changes nothing. It stops no sound, so the audio trace prints no `op=stop` line for it. `audio_stop` with nothing playing returns 0 and prints no line either. A call that replaces a playing sound prints `op=stop` once, then its start line, as the stop rule in the [audio guide](../guide/api/audio.md) states.

The volume belongs to the device, not to the image. A level set by a ROM or a program stays after it ends, until the next power-on. This holds for a ROM only: a program's `volume` sets a trim of its own, which ends with the program, and `sound_store` keeps the device's levels past a power-off. See [Sound kinds and levels](#sound-kinds-and-levels). Pip-OS stops the sound an image started, and a waiting sample, when the image starts and when it ends.

`tone`, `sample`, `play_seq` and `audio_stop` drop the waiting sample as well as the playing one.

Streaming: a ROM calls `sample_queue` in its loop with the next chunk until it returns 0, then prepares the following chunk. A chunk of 65536 bytes lasts 8.192 s at 8000 Hz and about 1.748 s at 37500 Hz. If the ROM is late and the sound ends, the next call starts it again, with a gap. That call starts a new play at the rate in force, so a ROM that streams keeps its rate set until the stream ends.

```c
typedef struct __attribute__((packed)) pip_note {
    uint16_t freq_hz;      /* 20 to 20000, or 0 for a rest */
    uint16_t duration_ms;  /* 1 to 60000 */
} pip_note_t;              /* 4 bytes */
```

### Rest level

Between two sounds the audio output rests at one level. `PIP_HW_AUDIO_MID` in the `hw_flags` of [`sys_info`](#system-information) tells which one.

Pip-OS sets it when it moved the rest level to the midpoint at boot and that move completed. The move is the rest ramp of the [audio guide](../guide/api/audio.md#rest-level). Otherwise the bit is clear and the output rests at its low level.

| | `PIP_HW_AUDIO_MID` set | `PIP_HW_AUDIO_MID` clear |
|---|---|---|
| Rest level | The midpoint, the level of the sample value 128 | The low level |
| `sample` and `sample_queue` | A sample that starts and ends at 128 starts and ends at the rest level, with no step | A sample that starts and ends at 128 begins and ends with a step between the low level and the midpoint. A speaker turns it into a thump. The step is the distance between the low level and the sample's first and last values once the volume is applied. A sample makes no step only if those two values land on the low level: 0 at volume 100. |
| `tone` and `play_seq` | A tone is a square centred on the rest level. Its height follows the volume. A pitch above half the rate of the kernel's tone grid plays at that half. Pip-OS builds with a grid of 37500 Hz, so the top is 18750 Hz. A kernel built with a lower grid has a lower top. | A tone is a pulse. Its width follows the volume. Every pitch of the `tone` row plays at its own pitch. |

An image may read the bit to decide whether it plays short sample effects. The bit never changes while an image runs. It means something only with `PIP_HW_AUDIO` set, and it reads 0 with `PIP_HW_AUDIO` clear.

### Sample rate

`sample_rate` sets the rate at which `sample` and `sample_queue` play their bytes.

| Rule | Detail |
|---|---|
| Values | 8000 and 37500, in hertz. Any other value returns `-PIP_EINVAL` and changes nothing. |
| Return | The rate set before the call, 8000 or 37500 |
| No busy error | A valid value always succeeds, whatever plays or waits, and also with `PIP_HW_AUDIO` clear. The call starts no sound, stops none and drops no waiting sample. |
| When it applies | A play takes the rate when it starts and keeps it to its end. The call does not change a sound that plays. |
| `sample` | Plays at the rate in force at the call |
| `sample_queue` behind a play | The data keeps the rate of the play it joins, whatever the rate in force. Every buffer of one play has one rate. |
| `sample_queue` that starts a play | When no sample plays, the call starts a new play at the rate in force at the call |
| `tone` and `play_seq` | Not affected |

The rate belongs to the image, like the [drawing state](#drawing-state). The volume belongs to the device. Pip-OS sets the rate to 8000 when an image starts, a ROM and a program alike. A program's rate ends with the program. When it ends, the ROM gets back the rate it had at `holo_launch`, as it gets back its drawing state. Pip-OS stops the sound at both ends of a launch, so no play crosses from one image to the other.

The limits stay in bytes at both rates: 1 to 65536 bytes per call, and one waiting sample. No limit is a time. So the longest buffer lasts less at the higher rate.

| Rate | One second takes | 65536 bytes last |
|---|---|---|
| 8000 Hz | 8000 bytes | 8.192 s |
| 37500 Hz | 37500 bytes | About 1.748 s |

Why two values and not a range: 8000 Hz is the rate of an image that never sets one. 37500 Hz is one sample per period of the audio output's carrier, the highest rate the output can hold, `AUDIO_PCM_RATE_MAX` in the [audio guide](../guide/api/audio.md). It lets a sound reach above 4 kHz.

The `sample` row stays stable. An image that never calls `sample_rate` plays at 8000 Hz.

A play takes its rate when it starts, so an image can set the old rate back right after `sample`. Data made for 37500 Hz played at 8000 Hz lasts 4.6875 times longer and sounds that much lower.

### Sound kinds and levels

The device has five sound levels. One is the master, the level `volume` sets. The four others each belong to one kind of sound. The image that starts a sound says which kind it is, and Pip-OS turns the levels into one gain for that play. The user sets the levels through the ROM.

```c
#define PIP_SND_RADIO       0
#define PIP_SND_SFX         1
#define PIP_SND_RECORDINGS  2
#define PIP_SND_GAMES       3
#define PIP_LEVEL_MASTER    4             /* sound_level only: the master, not a kind */
#define PIP_LEVEL_ASK       0xFFFFFFFFu   /* sound_level: read the level, change nothing */
```

| Kind | Name | Level key | Covers |
|---|---|---|---|
| 0 | `PIP_SND_RADIO` | `radio` | What a ROM plays as its radio |
| 1 | `PIP_SND_SFX` | `sfx` | Effects: the sounds of the interface, such as a key tone or a click, and every sound Pip-OS starts itself |
| 2 | `PIP_SND_RECORDINGS` | `recordings` | Recorded sound that an image plays back, such as an audio item that a ROM plays |
| 3 | `PIP_SND_GAMES` | `games` | The sounds of a game |

The image that starts a sound picks its kind. This document does not say which kind a given sound takes. A sound that fits two kinds, such as a recorded piece on a radio station, takes the kind its ROM picks.

Each level is 0 to 100. The built-in values are 30 for `radio`, 100 for `sfx`, 80 for `recordings` and 50 for `games`. A long tune at full level is far louder than the short interface sounds, so the kinds that play for seconds start lower. `PIPOS.CFG` and the [stored levels](#stored-levels) can replace it, and the user can change it. So a ROM reads a level with `PIP_LEVEL_ASK` and never assumes its value.

The master is not a kind. No sound has it as its kind, and `sound_kind` takes 0 to 3 only. `PIP_LEVEL_MASTER` is a fifth value for the first argument of `sound_level`, so that call reaches all five levels.

This section is a rule for Pip-OS and for the audio driver of RobCo-Core. Both follow it. [The volume wheel](#the-volume-wheel) is Pip-OS's part alone.

The three calls answer the same with `PIP_HW_AUDIO` clear, like `sample_rate`. The device keeps its levels even when it cannot play.

#### The kind of a play

The kind belongs to the image, like the [sample rate](#sample-rate). The levels belong to the device.

| Rule | Detail |
|---|---|
| At image start | Pip-OS sets the kind to `PIP_SND_SFX` for a ROM and to `PIP_SND_GAMES` for a program. It does so at every start. |
| An image that never calls `sound_kind` | Every sound of a ROM is `sfx`. Every sound of a program is `games`. |
| `sound_kind` | Sets the kind in force and returns the kind set before the call. It starts no sound, stops none and drops no waiting sample. |
| When it applies | A play takes the kind in force when it starts and keeps it to its end. The call does not change a sound that plays. This holds for `tone`, `sample`, `play_seq` and a `sample_queue` that starts a play. |
| `sample_queue` behind a play | The data keeps the kind of the play it joins, whatever the kind in force. Every buffer of one play has one kind. |
| At the end of a program | The program's kind ends with it. The ROM gets back the kind it had at `holo_launch`, as it gets back its sample rate. |
| Sounds Pip-OS starts itself | Each one is `sfx`, the power-on beep included, whichever image runs. The rest ramp of [Rest level](#rest-level) has no kind and no level. It always plays at full scale. |

There is one voice, so one play has one kind and one gain. Two kinds never sound together.

An image sets a kind, starts its sound and sets the old kind back:

```c
void play_as(uint32_t kind, const uint8_t *data, uint32_t length)
{
    int32_t prev;

    prev = pip_sound_kind(kind);
    pip_sample(data, length);
    if (prev >= 0) {
        pip_sound_kind((uint32_t)prev);
    }
}
```

The play took its kind when it started, so the image can set the old kind back right after the start.

#### The three calls

`sound_kind`, number `0x28`:

| Rule | Detail |
|---|---|
| Argument | `uint32 kind`, 0 to 3, a `PIP_SND_*` value |
| Return | The kind in force before the call, 0 to 3 |
| Errors, in this order | `-PIP_EINVAL` for a kind above 3, `PIP_LEVEL_MASTER` included. Then `-PIP_EPERM` for a kind the caller may not set. |
| A ROM | May set every kind |
| A program | May set `PIP_SND_GAMES` and `PIP_SND_RECORDINGS`. `PIP_SND_RADIO` and `PIP_SND_SFX` return `-PIP_EPERM`. |
| No busy error | A call that passes these checks always succeeds, whatever plays or waits |
| A refused call | Leaves the kind as it was |

`sound_level`, number `0x29`:

| Rule | Detail |
|---|---|
| Arguments | `uint32 which`, the level to reach: a kind, 0 to 3, or `PIP_LEVEL_MASTER`, 4, for the master. `uint32 level`, 0 to 100 to set that level, or `PIP_LEVEL_ASK`, `0xFFFFFFFF`, to read it. |
| Return | That level before the call, 0 to 100. With `PIP_LEVEL_ASK` that is the level in force, and the call changes nothing. |
| Errors, in this order | `-PIP_EINVAL` for a `which` above 4, or for a level that is neither 0 to 100 nor `PIP_LEVEL_ASK`. Then `-PIP_EPERM` when a program sets a level, the master included. |
| A ROM | May read and set all five levels |
| A program | May read all five levels. A set returns `-PIP_EPERM`, for the master as for the four others. Its own `volume` stays its trim. |
| What a set changes | One of the five levels of the device. A sound that plays follows it when the level is the master or the level of that sound's kind, as [Level changes](#level-changes) says. The call never writes the card. |
| How long a set lasts | The level stays after the image ends, until the next power-on. `sound_store` keeps it longer. |
| `PIP_LEVEL_MASTER` | `sound_level(PIP_LEVEL_MASTER, PIP_LEVEL_ASK)` returns the master and changes nothing. `sound_level(PIP_LEVEL_MASTER, v)` sets the master as `volume(v)` does for a ROM and returns the master before the call. |
| Why the master is here | `volume` cannot read the master without setting it. A ROM that shows the master on a screen must be able to read it and change nothing. |
| A refused call | Changes no level |

`sound_store`, number `0x2A`:

| Rule | Detail |
|---|---|
| Arguments | None |
| Return | 0 once the boot card holds the master and the four levels in force |
| Errors, in this order | `-PIP_EPERM` for a program. Then a storage error, with the codes of the save calls: `-PIP_ENOSPC` for a full card, and `-PIP_EIO` for a missing card, a failed card, a read-only card or another file system error. |
| A ROM | May call it |
| A program | Always gets `-PIP_EPERM` |
| What it writes | The file of [Stored levels](#stored-levels) |
| Sound | It starts no sound and cuts none. The disk click, which Pip-OS plays for card work when `PIPOS.CFG` sets `[audio] system_sound = yes`, treats this write as it treats the write of `write_save`. |
| A refused or failed call | Changes no level. The levels in force stay in force. A refused call leaves the card as it was. After a write that failed, the card holds one whole file, the one from before or the new one, never a part of one. So a ROM that gets an error stores again later and relies on neither. |

#### Volume, master and trim

`volume` does one of two things, by its caller. Its number, its argument and its limits stay as they are. A level above 100 returns `-PIP_EINVAL` and changes nothing, for both callers. `volume` never writes the card.

| Caller | What `volume(level)` does |
|---|---|
| A ROM | Sets the master of the device, 0 to 100, and returns the master before the call. The master stays after the ROM ends, until the next power-on. `sound_store` keeps it longer. `sound_level(PIP_LEVEL_MASTER, level)` does the same, and it can also read the master. |
| A program | Sets the program's trim, 0 to 100, and returns the trim before the call. It does not change the master, and it changes none of the four levels. A program reads the master with `sound_level(PIP_LEVEL_MASTER, PIP_LEVEL_ASK)`. |

The trim follows these rules:

- Pip-OS sets the trim to 100 at each `holo_launch`.
- The trim ends with the program. The next program starts at 100 again.
- The trim scales only the sounds the program starts. A ROM's sounds and the sounds Pip-OS starts itself always use 100.
- The trim only lowers. At 100 the program's sounds play at the level the user chose. No value plays them louder.

So a program can make itself quieter, and it can never make the device louder than its user set it.

Where this document says a sound follows the volume, it follows the gain of its play.

#### The volume wheel

The device has a volume wheel, and Pip-OS itself turns it into the master. No image reads the wheel. It is one of the [system controls](#system-controls). Pip-OS follows this part.

| Rule | Detail |
|---|---|
| One detent | A clockwise detent adds the volume step to the master. A detent the other way subtracts it. |
| The volume step | 5, `PIP_VOLUME_STEP`, unless `PIPOS.CFG` sets `[input] volume_step`. See [Control settings](#control-settings). |
| The limits | The master stays in 0 to 100. A result under 0 is 0, and a result over 100 is 100. From 98, a clockwise detent taken alone gives 100, and a detent back taken alone then gives 95. |
| Several detents at once | Pip-OS takes the wheel as a net count of detents since it last looked: the detents one way less the detents the other way. It adds that count times the step, then applies the limits once. So one detent each way taken in one go leaves the master as it was, at a limit too. A net count of 0 changes nothing. |
| What it sets | The master, the level a ROM's `volume` sets. Never one of the four levels, and never a program's trim. |
| A sound that plays | It follows the new master as [Level changes](#level-changes) says. The audio trace prints one `op=gain` line when the gain of the playing sound changes. |
| Whatever runs | The wheel acts the same with a ROM, with a program and with no image, and in every [screen state](#screen-states) |
| The event | Each time Pip-OS takes a net count other than 0, it sends one `PIP_EV_SYSTEM` event with `code` `PIP_SYSEV_MASTER` to the image that runs. `value` is the master after the change, 0 to 100. |
| At a limit | Pip-OS sends the event also when the master was at a limit and did not change. So an image can show the level at every turn. |
| The calls send no event | `volume` and `sound_level` never send `PIP_SYSEV_MASTER`. The caller knows what it set. |
| Pip-OS loses no turn | It counts the wheel's detents apart from the event queue. A full queue can drop the event, never the change of the master. |
| The card | The wheel never writes the card. A master that no `sound_store` saved is lost at power-off. |
| `PIP_HW_AUDIO` clear | The master still moves, and the event still comes |

A ROM keeps the master its user set:

1. At start it reads the master with `sound_level(PIP_LEVEL_MASTER, PIP_LEVEL_ASK)`. It does not set the master from a save of its own, since that would undo a turn of the wheel made before it started.
2. On `PIP_SYSEV_MASTER` it shows the new level if it wants. It calls `sound_store` once the events have stopped for a moment, so that a long turn makes one write and not one for each detent.
3. After each `holo_launch` returns, it reads the master again, and stores it if it changed. The events of that time went to the program.

A program gets the same event. The wheel does not touch its trim, and a program cannot store the master.

#### The gain of a play

Pip-OS computes one gain for each play, from the master, the level of the play's kind and the trim:

```
gain = (master * level * level * trim + 5000) / 10000
```

| Term | Value |
|---|---|
| `master` | The master level, 0 to 100 |
| `level` | The level of the play's kind, 0 to 100 |
| `trim` | The program's trim for a sound a program started, 0 to 100. 100 for a ROM's sound and for a sound Pip-OS starts itself. |
| `gain` | 0 to 10000, in units of 1/10000 of full scale. The divide is an integer divide, so the result is rounded to the nearest unit, a half up. |

The master and the trim are linear. The four levels follow a square law. Half the level gives a quarter of the gain, 12 dB less. The largest product is 10^8, so the sum fits 32 bits.

| `master` | `level` | `trim` | `gain` |
|---|---|---|---|
| 100 | 100 | 100 | 10000 |
| 80 | 100 | 100 | 8000 |
| 100 | 50 | 100 | 2500 |
| 80 | 40 | 100 | 1280 |
| 100 | 45 | 90 | 1823 |
| 100 | 100 | 0 | 0 |

```mermaid
flowchart LR
    wheel["Volume wheel"] -- "detents" --> master["Master"]
    rom["ROM"] -- "volume, sound_level" --> master
    rom -- "sound_level" --> levels["Four levels"]
    rom -- "sound_kind" --> kind["Kind of the next play"]
    tape["Program"] -- "volume" --> trim["Trim of the program"]
    tape -- "sound_kind, two kinds" --> kind
    master --> gain["Gain of a play"]
    levels --> gain
    kind --> gain
    trim --> gain
    gain --> out["Audio output"]
    rom -- "sound_store" --> file["PIPOS.SET on the boot card"]
    file -- "at boot" --> master
    file -- "at boot" --> levels
```

The gain scales a sound around the midpoint, 128:

| Sound | Output |
|---|---|
| `sample` and `sample_queue` | A byte `s` plays as `128 + r((s - 128) * gain / 10000)`. `r()` rounds to the nearest whole step, a half away from zero. |
| `tone` and `play_seq`, with `PIP_HW_AUDIO_MID` set | The height of the square is its height at full gain times `gain / 10000`, rounded to the nearest step |
| `tone` and `play_seq`, with `PIP_HW_AUDIO_MID` clear | The width of the pulse is `(gain + 50) / 100` percent of half a period |

A ROM may rely on these rules:

- Full level scales by the master alone. With the level of a play's kind at 100 and a trim of 100, the gain is `master * 100`.
- Nothing clips. The gain is never above 10000, so a scaled sound stays inside 0 to 255.
- A gain of 0 is silence, not a stop. The sound still plays and `audio_status` reports it. With `PIP_HW_AUDIO_MID` set the output stays at the rest level, so a muted sound makes no step.
- With `PIP_HW_AUDIO_MID` clear, a sample still makes the step of [Rest level](#rest-level) at its start and its end. No level removes that step.
- A play starts at the gain in force at its start. Nothing fades in.

#### Level changes

Three calls can change the gain of a sound that plays. `sound_level` does it when it sets the level of that play's kind, or the master. `volume` from a ROM does it through the master. `volume` from a program does it through the trim, for the program's own play. `sound_kind` never does, because a play keeps its kind. The volume wheel changes it too, through the master, by the same rules. See [The volume wheel](#the-volume-wheel).

| Rule | Detail |
|---|---|
| Nothing plays | The change applies to the next play that starts |
| A sample plays, or a tone with `PIP_HW_AUDIO_MID` set | The gain moves from its old value to the new one in equal steps, one per sample of the play. It reaches the new value within 20 ms and never passes it. |
| No click | Between two samples, the change of the gain alone moves the output by at most one step of the 0 to 255 scale. Before the output is rounded to a whole step it is less than one. A level change makes no jump, at 8000 Hz and at 37500 Hz. |
| A second change before the first is done | The gain moves on from where it is toward the newest value |
| A tone plays with `PIP_HW_AUDIO_MID` clear | The pulse takes its new width at its next note |
| The order inside Pip-OS | Pip-OS sets a play's gain after it stops the sound that played and before the new play's first sample. So no play sounds at the gain of another kind. |

#### Stored levels

Pip-OS keeps the master and the four levels in one file on the boot card, so the device starts at the levels its user chose.

| Rule | Detail |
|---|---|
| The file | `/PIPBOY/PIPOS.SET` on the boot card |
| Format | INI text in the syntax of `PIPOS.CFG`, at most 512 bytes. One section, `[audio]`, with five keys: `volume`, `radio`, `sfx`, `recordings` and `games`. `volume` is the master. |
| What Pip-OS writes | Exactly six lines, each ended by one line feed, and no other byte: `[audio]`, then `volume = N`, `radio = N`, `sfx = N`, `recordings = N` and `games = N`, in that order. Each `N` is a decimal number, 0 to 100, with no leading zero. The file is 72 bytes at most. |
| What Pip-OS accepts | The section `[audio]` only, and only the five keys, each at most once, each a whole number 0 to 100, in decimal digits. Leading zeros are fine, so `080` is 80. Comments and blank lines are fine, since a person may edit the file on a computer. A key that is absent keeps the value from before the file. |
| A file that is not valid | One that is larger than 512 bytes, has a syntax error, another section, another key or a key twice, or has a value that is not a whole number 0 to 100. Pip-OS then ignores the whole file. No part of it applies. |
| Who writes it | Pip-OS only, inside `sound_store`, with RobCo-Core's atomic write. A power cut leaves the old file or the new one. |
| When | Only when a ROM calls `sound_store`. `volume` and `sound_level` never write the card, and no other event does. |
| What | The master and the four levels in force at the call. Pip-OS stores no kind and no trim. |
| Order at boot | First the built-in values: 100 for the master, 30 for `radio`, 100 for `sfx`, 80 for `recordings` and 50 for `games`. Then `PIPOS.CFG`, whose `[audio]` section takes the same five keys. Then `PIPOS.SET`. A key in `PIPOS.SET` wins over `PIPOS.CFG`, and a key in `PIPOS.CFG` wins over the built-in value. |
| Before the first sound | Pip-OS reads both files before it starts its first sound, so the power-on beep follows the stored levels |
| A deleted file | The next boot uses the values of `PIPOS.CFG` again |
| A missing file | It is not an error and prints nothing. A fresh card has none. Pip-OS keeps the values it has after `PIPOS.CFG`. |
| A file that cannot be read | A card error while Pip-OS reads the file counts as a file that is not valid, with the reason `read`. |
| A file that is not valid, at boot | It never stops the boot. Pip-OS keeps the values it has after `PIPOS.CFG` and prints one `ev=levels` line, see [Trace lines](#trace-lines). |
| A valid file | It prints nothing. The gain on the start line of the next sound shows it. |
| `PIPOS.CFG` | Pip-OS never writes it |

No image can write `PIPOS.SET` directly. The [file calls](#files) are read only, and the [save calls](#save-files) reach `/PIPBOY/SAVE` only. `sound_store` is the one way to the file, and only a ROM may call it.

The file Pip-OS writes looks like this, 68 bytes here:

```ini
[audio]
volume = 70
radio = 45
sfx = 100
recordings = 60
games = 55
```

A level that no `sound_store` saved is lost at power-off. So a ROM that lets its user change a level calls `sound_store`, for example when it saves its own state.

#### Trace lines

A test may rely on these lines of the audio trace. The other fields of each line are those of the [audio guide](../guide/api/audio.md).

```
@RC stage=<stage> ev=audio op=tone hz=<n> vol=<n> t_ms=<ms> [gain=<n>]
@RC stage=<stage> ev=audio op=pcm rate=<hz> len=<bytes> vol=<n> crc=<8 hex> t_ms=<ms> [gain=<n>]
@RC stage=<stage> ev=audio op=gain gain=<n> t_ms=<ms>
```

| Line or field | Rule |
|---|---|
| `vol=` of a start line | A start line is the `op=tone`, `op=pcm` or `op=voice` line of a play. Its `vol` field is `gain / 100`, rounded down. |
| `gain=` of a start line | When the gain is not a multiple of 100, the start line ends with `gain=<n>`, 0 to 10000, as its last field. When it is a multiple of 100 the line has no `gain` field. |
| `op=gain` | The trace prints one line for each call that changes the gain of the sound that plays. `gain` is the new value, 0 to 10000. |
| No line | A change while nothing plays prints nothing. The next start line carries the new gain. A call that leaves the gain of the playing sound as it is prints nothing either, such as a `sound_level` for another kind. |
| Sounds Pip-OS starts itself | Their start lines carry the gain of `sfx` with a trim of 100, also while a ROM or a program runs |
| A program at trim 100 | Its start lines carry the gain of its kind. A `volume(100)` from a program leaves that gain as it is. |
| `ev=levels` | At boot, when `PIPOS.SET` is not valid, Pip-OS prints one line: `@RC stage=pipos ev=levels result=bad reason=<read\|size\|syntax\|key\|value>`. A missing file and a valid file print no `ev=levels` line. |
| `reason=` of `ev=levels` | `read` for a card error while reading the file. `size` for a file larger than 512 bytes. `syntax` for a syntax error. `key` for another section, another key or a key twice. `value` for a value that is not a whole number 0 to 100. When several apply, the line names the first one in the order `read`, `size`, `syntax`, `key`, `value`. |

A sound at master 80 and level 40 starts with `vol=12` and ends its line with `gain=1280`. A sound at master 80 and level 50 starts with `vol=20` and has no `gain` field.

#### What the levels leave open

- Which kind a ROM gives each of its sounds. The ROM picks.
- A check of a program's kind. A program says by itself whether it is `games` or `recordings`, and Pip-OS takes its word.
- Two kinds at once. There is one voice, so this version has no rule for mixing two kinds.

## Time, sensors and power

Pip-OS keeps a software clock in Unix seconds. At boot it reads a real-time clock chip if one answers. `set_time` sets the software clock. When a real-time clock chip answered at boot and the time is inside the chip's range, Pip-OS also writes the time to the chip, so it survives power-off. If the chip write fails, `set_time` returns `-PIP_EIO`. The software clock keeps the new value. With no chip, `set_time` returns 0 and the time is lost at power-off. The chips hold years 2000 to 2099, Unix seconds 946684800 to 4102444799. For a time outside that range, the software clock takes it, the chip is not written, `set_time` returns 0, and the time is lost at power-off. With no chip and no `set_time`, the clock is not set and `get_time` returns `-PIP_ENODEV` and writes nothing.

The clock counts on the 1 MHz system timer, so periods with interrupts off do not slow it. It only goes back through `set_time`. `set_time` accepts any value. The clock stops at `0xFFFFFFFF` instead of wrapping.

`read_sensor` with sensor 0 returns the same value and result as `get_time`. No other sensor exists on the current hardware, so sensors 1 to 6 return `-PIP_ENODEV`, and so does `get_battery`. `sensor_available` returns 1 only when `read_sensor` would succeed. A `sensor` above 6 returns `-PIP_EINVAL` from both calls. `read_sensor` and `get_time` check the pointer first, so a bad pointer returns `-PIP_EFAULT` even for a missing sensor.

| `power` `op` | Effect |
|---|---|
| 0 | Resets the board. The ROM loads again. |
| 1 | Stops the sound, shows a halt line on the console, then halts with interrupts masked. Only a power cycle wakes it. |
| 2 | Turns the screen black. Drawing and `present` keep working on the back buffer. |
| 3 | Turns the screen back on. It shows the back buffer as it is now, or the console when the image has not called `present` yet. |

Any other `op` returns `-PIP_EINVAL`.

The screen has one state, which `power` shares with the power button and the flashlight button. See [Screen states](#screen-states).

| `power` `op` | With the screen state |
|---|---|
| 1 | The power button does the same when it stays down for the power hold time. See [System controls](#system-controls). |
| 2 | Sets the screen state to `PIP_SCREEN_OFF`, from `PIP_SCREEN_ON` and from `PIP_SCREEN_LIGHT`. So it also ends the flashlight. In `PIP_SCREEN_OFF` it changes nothing and returns 0. |
| 3 | Sets the screen state to `PIP_SCREEN_ON`, from `PIP_SCREEN_OFF` and from `PIP_SCREEN_LIGHT`. So it also ends the flashlight. In `PIP_SCREEN_ON` it changes nothing and returns 0. |

`power` sends no `PIP_SYSEV_SCREEN` event. A later press of a button acts on the state `power` left. A ROM that turned the screen off with `op` 2 gets `PIP_SYSEV_SCREEN` with `PIP_SCREEN_ON` when its user clicks the power button.

## System information

```c
typedef struct __attribute__((packed)) pip_sys_info {
    uint32_t size;           /* 32 */
    uint32_t abi_version;    /* (major << 16) | minor */
    uint32_t pipos_version;  /* (major << 16) | (minor << 8) | patch */
    uint32_t board_rev;      /* firmware board revision code */
    uint32_t soc;            /* value from BOARD_SUPPORT.md */
    uint32_t mem_size;       /* RAM in bytes */
    uint32_t hw_flags;       /* PIP_HW_* */
    uint32_t start_flags;    /* PIP_START_* */
} pip_sys_info_t;            /* 32 bytes */

#define PIP_HW_RTC        (1u << 0)  /* a clock chip answered at boot */
#define PIP_HW_AUDIO      (1u << 2)  /* the audio driver started */
#define PIP_HW_TAPE       (1u << 3)  /* a holotape slot exists */
#define PIP_HW_AUDIO_MID  (1u << 4)  /* the audio output rests at its midpoint */
#define PIP_HW_CONTROLS   (1u << 5)  /* the control expander answered at boot */

#define PIP_START_DEFAULTS (1u << 0) /* the user chose Start with defaults */

typedef struct __attribute__((packed)) pip_mem_info {
    uint32_t heap_base;
    uint32_t heap_size;
    uint32_t stack_top;
    uint32_t stack_size;     /* 0x00010000 */
} pip_mem_info_t;            /* 16 bytes */
```

| Offset | Size | Field | Meaning |
|---|---|---|---|
| `0x00` | 4 | `size` | `32` |
| `0x04` | 4 | `abi_version` | ABI Pip-OS implements, as in `pipos_startup_t` |
| `0x08` | 4 | `pipos_version` | `(major << 16) \| (minor << 8) \| patch` |
| `0x0C` | 4 | `board_rev` | Firmware board revision code |
| `0x10` | 4 | `soc` | SoC value from [BOARD_SUPPORT.md](./BOARD_SUPPORT.md) |
| `0x14` | 4 | `mem_size` | RAM in bytes |
| `0x18` | 4 | `hw_flags` | Hardware flags. See below. |
| `0x1C` | 4 | `start_flags` | Flags about this start. See below. |
| | 32 | | Total |

| `hw_flags` bit | Name | Set when |
|---|---|---|
| 0 | `PIP_HW_RTC` | A real-time clock chip answered at boot. It says nothing about a later write. See below. |
| 1 | | Reserved, 0. `gfx_info` already reports the display backend. |
| 2 | `PIP_HW_AUDIO` | The audio driver started at boot, so the sound calls can play |
| 3 | `PIP_HW_TAPE` | `PIPOS.CFG` sets `[holotape] slot = on` and the slot driver started at boot. It says a slot exists, not that a card is in. |
| 4 | `PIP_HW_AUDIO_MID` | The audio output rests at its midpoint: `PIPOS.CFG` sets `[audio] system_sound = yes` and the rest ramp reached its end at boot. 0 when `PIP_HW_AUDIO` is clear. See [Rest level](#rest-level). |
| 5 | `PIP_HW_CONTROLS` | The control expander answered at boot. Pip-OS then reads the mode selector, the flashlight button and the power button. The bit says nothing about the four encoders and the list push, which Pip-OS cannot detect. It never changes while Pip-OS runs. Draft. See [The control expander](#the-control-expander). |
| 6 to 31 | | Reserved, 0 |

| `start_flags` bit | Name | Set when |
|---|---|---|
| 0 | `PIP_START_DEFAULTS` | The user chose "Start with defaults" on the [rescue screen](#rescue-start). The ROM reads no save file and starts from its own defaults. It never changes while Pip-OS runs. Pip-OS sets it only in a run that "Start with defaults" started. Deitrix reads it. |
| 1 to 31 | | Reserved, 0 |

`start_flags` was the field `reserved` at `0x1C`, always 0. The rule at the top of this document lets a reserved field carry a value. The ABI stays 1.0, since nothing was released. An image built before this field ignores it, so it starts as usual and reads its save files even after "Start with defaults". A kernel that does not implement it writes 0, which reads as a normal start.

What a ROM can tell its user: a set time lasts past power-off only when `PIP_HW_RTC` is set, the time lies in 946684800 to 4102444799, and `set_time` returns 0. With the bit set and a time outside that range, the time lasts until power-off. With `-PIP_EIO` the chip write failed and the time lasts until power-off. With the bit clear the time is always lost at power-off.

The struct is 32 bytes. A ROM ignores a `hw_flags` or `start_flags` bit it does not know.

`log` takes at most 255 bytes of text. With no NUL in the first 256 bytes it returns `-PIP_EINVAL`. Bytes other than printable ASCII, newline and tab print as `?`.

`sleep_ms` sleeps at least `ms` milliseconds.

`rand` returns `-PIP_EIO` when the hardware generator fails.

## Save files

- Path: `/PIPBOY/SAVE/<NAME>.SAV`. `NAME` is 1 to 8 characters from `A-Z`, `0-9` and `_`, and ends with a NUL within 9 bytes. Pip-OS upper-cases it. Anything else returns `-PIP_EINVAL`.
- A save is at most 64 KiB. A file on the card larger than that is not a valid save: `read_save` and `save_info` return `-PIP_ERANGE` and write nothing. `save_delete` removes it and `write_save` replaces it.
- `write_save` takes 0 to 65536 bytes and returns `size`. It replaces the file with RobCo-Core's atomic write. A power cut leaves the old save or the new one. A larger `size` returns `-PIP_ERANGE`. It creates `/PIPBOY/SAVE` when the folder is missing.
- The atomic write keeps work files named `~<NAME>.SAV` and `#<NAME>.SAV` in the folder. `read_save`, `save_info` and `save_delete` recover from them first. The [storage guide](../guide/api/storage.md#whole-files) describes the steps.
- `read_save` checks the whole `size` bytes of `buf`, then copies at most `size` bytes and returns the count. A missing save returns `-PIP_ENOENT`. `size` 0 needs no buffer.
- `save_info` stores the save's size. `save_delete` removes the save and both work files.
- ROMs and programs share the save folder. A program should use its own name prefix.

On a read-only card, `read_save` and `save_info` read the file the recovery steps choose and change nothing. `save_delete` and `write_save` return `-PIP_EIO` and change nothing.

## Files

File calls are read only. `file_open` and `dir_list` reach the boot card only, never the tape. One call opens a file of the tape: `holo_open` opens an item there, see [Opening an item](#opening-an-item). `file_read`, `file_seek` and `file_close` then work on its handle as on any other.

- A path is absolute, uses `/`, and is at most 127 bytes before the NUL. Pip-OS upper-cases the path.
- Each component is an 8.3 name: 1 to 8 characters, then an optional dot and 1 to 3 characters. The characters are `A-Z`, `0-9` and ``! # $ % & ' ( ) - @ ^ _ ` { } ~``.
- These return `-PIP_EINVAL`: a relative path, `//`, `.` or `..`, a trailing `/` or dot, a space, `\`, `:`, or any byte outside the set above. Only `dir_list` accepts `/` alone.
- A path in `/PIPBOY/SAVE` returns `-PIP_EPERM`, in any case and also through an 8.3 alias of `PIPBOY` or `SAVE`.
- An image can hold 8 open files. Handles are 0 to 7. `file_open` takes the lowest free handle and returns `-PIP_ENOMEM` when all are in use. A directory returns `-PIP_EINVAL`. Pip-OS closes an image's files when it ends. `holo_open` takes its handle from the same 8.
- `file_read` checks the whole buffer first. It returns the bytes read, and 0 at the end of the file. `size` 0 returns 0. A refused read does not move the file position.
- `file_seek` sets the position of the next `file_read` on any open handle, to `offset` bytes from the start of the file. `offset` is 0 to the size of the file. At the size, the next `file_read` returns 0. A larger offset returns `-PIP_EINVAL`. A handle that is not open returns `-PIP_EBADF`. A refused call does not move the position. Draft.
- A handle from `holo_open` can go dead. `file_read` and `file_seek` then return `-PIP_ENODEV`. See [Dead handles](#dead-handles).
- `dir_list` checks the whole `out` range for `max` entries first. It writes at most `max` entries in directory order, starting at entry number `start`, and returns how many it wrote. It returns 0 past the end. `max` is 1 to 64. A file path returns `-PIP_EINVAL`.
- `dir_list` gives the 8.3 name, never the long name. An entry whose long name does not fit 8.3 shows its alias, such as `LONGFO~1`, and the file calls accept that name. Work files and hidden entries are listed too.

A missing card, a failed card or a file system error returns `-PIP_EIO`. A full card returns `-PIP_ENOSPC`. These apply to save and file calls alike.

```c
typedef struct __attribute__((packed)) pip_dirent {
    char     name[13];   /* 8.3 name, NUL terminated */
    uint8_t  flags;      /* bit 0: directory */
    uint16_t reserved;   /* 0 */
    uint32_t size;       /* bytes, 0 for a directory */
} pip_dirent_t;          /* 20 bytes */
```

## Holotapes

A holotape is a tape: the card a person puts in the holotape slot. This document also calls it the slot card. A tape holds items. An item is one file in the `ROBCO78` image format. A program is an item that holds code, and Pip-OS runs it. An item lives in one of two places:

- On the boot card, as `/PIPBOY/HOLO/<NAME>.HTP`.
- On the tape, as `<NAME>.HTP` in its root folder.

| Word | Meaning |
|---|---|
| Tape | The card in the holotape slot, with its file system. This document also calls it the slot card. |
| Item | One `NAME.HTP` file, on the tape or in `/PIPBOY/HOLO` on the boot card |
| Program | An item of kind 0 or 1. Pip-OS loads it and runs it. |
| Data item | An item of kind 2 to 5. An image reads it. Pip-OS never runs it. |

Call names, field names and constants keep the word they have: `holo_launch`, `PIP_EV_TAPE`, `.HTP`.

### Item kinds

The kind of an item is the `subtype` field of its image header. `holo_enumerate` gives it in `pip_holo_info_t.subtype`. [IMAGE_FORMAT.md](./IMAGE_FORMAT.md#item-kinds) has the layout of each kind.

```c
/* Kinds in pip_holo_info_t.subtype, beside 0 game, 1 utility and 2 program data */
#define PIP_HOLO_AUDIO  3   /* an audio item */
#define PIP_HOLO_TEXT   4   /* a text item */
#define PIP_HOLO_LABEL  5   /* the label of a tape */
```

| `subtype` | Name | Kind | `holo_launch` | `holo_open` | Who uses it |
|---|---|---|---|---|---|
| 0 | | Game, a program | Runs it | Opens it | Pip-OS runs it for the ROM |
| 1 | | Utility, a program | Runs it | Opens it | Pip-OS runs it for the ROM |
| 2 | | Program data | `-PIP_ENOEXEC` | Opens it | A program reads its own data from it |
| 3 | `PIP_HOLO_AUDIO` | Audio | `-PIP_ENOEXEC` | Opens it | A ROM plays it |
| 4 | `PIP_HOLO_TEXT` | Text | `-PIP_ENOEXEC` | Opens it | A ROM shows it |
| 5 | `PIP_HOLO_LABEL` | The label of a tape | `-PIP_ENOEXEC` | Opens it | A ROM reads it when a tape goes in |
| 6 to 255 | | A kind this version does not know | `-PIP_ENOEXEC` | Opens it | Nobody yet |

- `holo_enumerate` lists an item of any kind, with the value in `subtype`.
- A ROM shows kinds 0, 1, 3 and 4 in its list, and every kind it does not know. It hides kinds 2 and 5, which serve another item or the tape.
- A ROM that meets a kind it does not know lists the item, says that it needs a newer system, and neither runs nor plays it. So a later kind needs no new major version.
- The three constants are draft. Pip-OS lists an item whose `subtype` is 0 to 255 and lists no item with a higher value: its entry holds the kind in one byte.

### Players

Pip-OS plays and shows nothing by itself. It runs a program, and it hands the bytes of any item to the image that opens it. The code that plays or shows an item is its player. A player runs in one of three ways.

| Way | What it is | Lifecycle | Isolation |
|---|---|---|---|
| Service | Code of the ROM that runs whatever the ROM shows | Starts with the ROM and keeps its state | None. It is ROM code. |
| Page | A view of the ROM | Lives while the ROM shows it | None. It is ROM code. |
| Foreground program | An image that Pip-OS loads and runs inside `holo_launch`, in its own slot and heap | Holds the whole device until it ends. The mode selector, a pull of its tape or a fault ends it. | The [sandbox](#sandbox) |

| Kind | Way | What it uses of Pip-OS |
|---|---|---|
| Audio | Service | `holo_open`, `file_read`, `file_seek`, `sample`, `sample_queue` |
| Text | Page | `holo_open`, `file_read` |
| Game or utility | Foreground program. A game's player is the engine linked into the item. | The loader and the sandbox |
| A kind the ROM does not know | None | The listing alone |

These three ways are the whole set. A later kind picks one of them. The mode selector ends a foreground program and no other player, see [The mode selector and holotapes](#the-mode-selector-and-holotapes).

### The holotape slot

The Pip-Boy board has one holotape slot: an SD card in SPI mode, driven by RobCo-Core's [`holo.h`](../guide/api/holo.md). `PIPOS.CFG` turns it on with `[holotape] slot = on`. The default is `off`. With `off`, Pip-OS never touches the slot pins, `PIP_HW_TAPE` is clear, every item comes from the boot card and `holo_eject_event` returns 0. `PIP_HW_TAPE` in `hw_flags` is set when the setting is `on` and the slot driver started at boot.

The slot card is a FAT volume that the library can mount. Pip-OS mounts it as the library volume `tape` with `FS_MOUNT_RDONLY`, and ignores the lock tab. The driver's device is read-only too. The boot card stays the only writable volume. Pip-OS reads only the `NAME.HTP` files in the root folder of the slot card, under the name rule below. It skips dot names, hidden entries and system entries, as the library listing does.

`file_open`, `dir_list` and the save calls never reach the slot card. `holo_open` is the one call that opens a file there. A program from the tape saves to `/PIPBOY/SAVE` on the boot card, like any program. A data item cannot be launched, on the tape or on the boot card.

### Listing

`holo_enumerate` lists the items of the tape first, in directory order. Then it reads `/PIPBOY/HOLO` on the boot card in directory order and lists the items whose file name is not already listed. So a slot file shadows a boot card item with the same file name, compared without case. It shadows by name alone: a slot file `NAME.HTP` that fails the header checks hides the boot card item too, and neither is listed. `holo_launch` of that name returns `-PIP_ENOEXEC`. Pulling the slot card brings the boot card item back. A listed file is named `NAME.HTP` and its header passes the magic, version and size checks. It does not check the CRC. It writes at most `max` entries, 1 to 32, counting both places together, and returns the count. A missing folder gives 0 entries. Pip-OS checks the whole `max` entries of `out` before it reads a card. A file with a long name is listed under its 8.3 alias. A file too short for a header is skipped.

The slot never makes `holo_enumerate` fail. A slot that is empty, still settling, or holds a card it cannot use adds no entry and no error. A read error on the slot card during the listing drops every slot entry, and the call still lists the boot card, including the items those entries shadowed. That error also makes the card bad, as [Slot changes](#slot-changes) says, so later calls list none of its items either. A read error on the boot card returns `-PIP_EIO`.

| Listing and launch error | Cause |
|---|---|
| `-PIP_EINVAL` | A bad name, `max` outside 1 to 32, or `args` without a NUL in the first 100 bytes |
| `-PIP_EFAULT` | A NULL or bad pointer, or the program faulted |
| `-PIP_EIO` | A boot card read error in `holo_enumerate`, or a read error in `holo_launch`. The entries in `out` are then undefined. |
| `-PIP_ENODEV` | `holo_launch` only: the slot card was pulled while its program ran |
| `-PIP_ECANCELED` | `holo_launch` only: the mode selector ended the program. |
| `-PIP_ETIMEDOUT` | `holo_launch` only: the [hang rule](#hang-recovery) ended the program. |
| `-PIP_EPERM` | A program calls `holo_launch` |

A name is a plain 8.3 `NAME.HTP`: 1 to 8 characters from the file path set in [Files](#files), then `.HTP`. It is case-insensitive. A folder, `.`, `..`, a wildcard, a space or a longer name is a bad name. Names that start with `#` or `~` are ordinary items.

```c
typedef struct __attribute__((packed)) pip_holo_info {
    char     file[13];        /* 8.3 file name, for holo_launch */
    uint8_t  subtype;         /* the kind: 0 game, 1 utility, 2 program data, 3 to 5 PIP_HOLO_* */
    uint16_t flags;           /* PIP_HOLO_* */
    uint32_t size;            /* file size in bytes */
    uint32_t image_version;
    char     name[16];        /* from the image header */
    char     title[64];       /* from the META block, or empty */
    uint8_t  icon[128];       /* from the META block, or zero */
} pip_holo_info_t;            /* 232 bytes */

#define PIP_HOLO_SLOT  (1u << 0)  /* the item is on the tape */
```

Bits 1 to 15 of `flags` are 0.

### Launching

`holo_launch` takes a file name from `holo_enumerate`, without a folder, and an argument string of at most 99 bytes. It looks for the name on the slot card first, then on the boot card. It runs these steps:

1. Load and validate the file, with every step from [IMAGE_FORMAT.md](./IMAGE_FORMAT.md). A failure returns `-PIP_ENOENT` for a missing file, `-PIP_EIO` for a card error and `-PIP_ENOEXEC` for any other failed step. A name that the card resolves to a folder, or to a file listed under another name, counts as missing. An item of any kind but 0 and 1 fails validation: the loader validates for the program slot, and only a program has one. So `holo_launch` returns `-PIP_ENOEXEC` for a data item and for an item of a kind Pip-OS does not know. A slot card pulled before or during the load gives `-PIP_ENOENT` when the file can no longer be found and `-PIP_EIO` when a read failed midway. The call then does not try a boot card item of the same name. A read error on a slot card that stays in also returns `-PIP_EIO` and makes the card bad. A pull sets `REMOVED`, not `BAD`. While no slot volume is mounted, because the slot is empty, settling or holds a bad card, the name is looked up on the boot card only.
2. Stop the sound, empty the event queue, clear the back buffer, and give the program a fresh drawing state and a sample rate of 8000 Hz. Also give it the sound kind `PIP_SND_GAMES` and a trim of 100.
3. Run the program. The ROM waits inside `holo_launch`.
4. When the program ends, close its files, stop the sound, empty the event queue and restore the ROM's drawing state and its sample rate. Also restore the ROM's sound kind and drop the program's trim.

The image is loaded whole before it runs. Still, when the slot card is pulled while its program runs, Pip-OS ends the program no later than the program's next syscall of any kind after Pip-OS saw the card leave. A program that makes no syscall runs on. When Pip-OS ends the program, it prints `ev=holo_kill reason=eject pc=<pc>`, where `pc` is the program counter at the syscall where Pip-OS ended it, in the same format as for a fault. Then `holo_launch` returns `-PIP_ENODEV`. Step 4 runs as for any ended program. The slot does not affect a program launched from the boot card. A read error on the slot card does not end a running program from the tape either, since its image is in memory. Only a removal ends it.

A new position of the mode selector ends a program too. Pip-OS ends a program that still runs 1000 ms after the new position, at the program's next syscall. It prints `ev=holo_kill reason=mode pc=<pc>`, and `holo_launch` returns `-PIP_ECANCELED`. Step 4 runs as for any ended program. This holds for a program from the boot card and for one from the tape alike. [The mode selector and holotapes](#the-mode-selector-and-holotapes) has every rule.

`holo_launch` returns the program's exit status, 0 to 255, `-PIP_EFAULT` when Pip-OS killed it after a fault, or `-PIP_ENODEV` as above. It returns `-PIP_ECANCELED` when the mode selector ended the program, and `-PIP_ETIMEDOUT` when the [hang rule](#hang-recovery) ended it. The back buffer holds whatever the program drew, so the ROM redraws its screen.

Pip-OS checks for the pulled slot card and for the mode selector's time at the start of each syscall of the program, the card first. So when both are due at one syscall, `holo_launch` returns `-PIP_ENODEV`. The check comes before the call runs. A program whose time has passed and that then calls `exit` still gives `-PIP_ECANCELED`, whatever status it passed. A program that faults or ends by itself before such a syscall gives `-PIP_EFAULT` or its exit status.

The ROM's event queue is empty after step 4, and the events of the program's time went to the program, `PIP_EV_MODE` and `PIP_EV_SYSTEM` included. So after each `holo_launch` the ROM reads the state it needs, as [What an image reads at start](#what-an-image-reads-at-start) says.

While a program runs, every call sees it as the caller: its kind, its memory for pointer checks and its heap in `mem_info`. It has its own 8 file handles. The ROM's handles stay open but do not work for the program.

`holo_last_status` returns what the ROM's last `holo_launch` call returned, whatever it was, argument errors included. It returns `-PIP_ENOENT` when the ROM made no call since boot. A program's refused `holo_launch` does not change it.

### Opening an item

`holo_open` opens an item for reading and returns a file handle. A ROM and a program may call it. Draft.

| Item | Rule |
|---|---|
| Argument | `const char *name`: a file name by the name rule of [Listing](#listing), without a folder |
| Return | A file handle, 0 to 7, read only, with its position at byte 0 of the item's file |
| Where it looks | Where `holo_launch` looks: on the tape first while its volume is mounted, then on the boot card. A file of the tape shadows a boot card item of the same name. |
| What it checks | That the file is one `holo_enumerate` would list: validation steps 1 to 3 on the first `0x120` bytes. It checks no CRC, and it does not look at the kind. So it opens a program and an item of an unknown kind too. |
| The handle | It comes from the caller's 8 handles. `file_read` reads it, `file_seek` moves in it and `file_close` closes it, as for any file. |
| What the handle gives | The whole file, header included. A reader finds the payload with the data block of [IMAGE_FORMAT.md](./IMAGE_FORMAT.md#data-block). |

| `holo_open` error | Cause |
|---|---|
| `-PIP_EFAULT` | A NULL or bad pointer |
| `-PIP_EINVAL` | A bad name |
| `-PIP_ENOENT` | No such item in either place |
| `-PIP_ENOEXEC` | The file fails the checks above |
| `-PIP_ENOMEM` | No free handle |
| `-PIP_EIO` | A card error. A read error on a tape that stays in also makes the tape bad, as [Slot changes](#slot-changes) says. |

A slot file that fails the checks still shadows the boot card item of its name, as in the listing. `holo_open` of that name returns `-PIP_ENOEXEC`.

### Dead handles

A handle that `holo_open` returned for an item of the tape belongs to that tape. When the tape leaves, Pip-OS marks every such handle dead before it detaches the volume.

| Call on a dead handle | Result |
|---|---|
| `file_read` | `-PIP_ENODEV` |
| `file_seek` | `-PIP_ENODEV` |
| `file_close` | 0. It frees the handle. |

- A handle of a boot card item never goes dead.
- A dead handle stays dead when a tape goes in again. The image closes it and opens the item again.
- A read error with the tape still in returns `-PIP_EIO` and makes the tape bad, by the rule of [Slot changes](#slot-changes).

### Slot changes

`holo_eject_event` returns a mask of what happened on the slot since the caller's last call, and clears it. 0 means nothing happened. It has no error code.

```c
#define PIP_HOLO_EV_INSERTED  (1u << 0)  /* a card came in and its volume is mounted */
#define PIP_HOLO_EV_REMOVED   (1u << 1)  /* the card left */
#define PIP_HOLO_EV_BAD       (1u << 2)  /* the card in the slot cannot be used */
#define PIP_HOLO_EV_AT_BOOT   (1u << 3)  /* beside INSERTED or BAD: the card was in at boot */
```

| Bit | Name | Meaning |
|---|---|---|
| 0 | `PIP_HOLO_EV_INSERTED` | A card was inserted and its volume is mounted. A `holo_enumerate` made after this bit lists its items. |
| 1 | `PIP_HOLO_EV_REMOVED` | A card reported by `INSERTED` or `BAD` left |
| 2 | `PIP_HOLO_EV_BAD` | The card in the slot cannot be used. At insertion, `holo_attach()` returned an `SD_ERR_*` code other than `SD_ERR_AGAIN`, or the mount found no FAT volume. Later, a read error hit the mounted card while it stayed in. None of its items is listed, and Pip-OS does not try the card again until it leaves. |
| 3 | `PIP_HOLO_EV_AT_BOOT` | Set beside `INSERTED` or `BAD` in the one report of a card that was in the slot when Pip-OS started. Never set for a card that came in later. Draft. |
| 4 to 31 | | 0 |

- A card that is in at boot reports `INSERTED` or `BAD` once, after boot, with `PIP_HOLO_EV_AT_BOOT` beside it. The `PIP_EV_TAPE` event of that report carries the bit too. A ROM uses the bit to tell a tape that was in at power-on from one a person just put in.
- A card that leaves before Pip-OS reported `INSERTED` or `BAD` for it sets no bit, at whatever step it leaves: the debounce, `holo_attach()` returning `BLK_ERR_NOMEDIA`, or the mount. `REMOVED` is set only for a card that was reported.
- A read error on a mounted slot card that stays in sets `BAD`. The call that met the error still returns its own result: `-PIP_EIO` from `holo_launch`, or a list without slot entries from `holo_enumerate`.
- A mounted card pulled during a call, such as a load in `holo_launch` or a listing, sets `REMOVED` only, never `BAD`. Pip-OS tells the two cases apart with the slot's card detect. The call still returns its own result.
- Several changes between two calls set several bits, and their order is lost. A ROM that sees `REMOVED` with `INSERTED` enumerates again.
- A program that calls it gets 0, and the mask is not cleared: the bits wait for the ROM.
- With `PIP_HW_TAPE` clear it returns 0.

Each change also puts a `PIP_EV_TAPE` event in the ROM's event queue, so `wait_event` wakes. Its `value` holds the bits for that one change. The queue is emptied around `holo_launch` and can drop events, so the event is a hint and `holo_eject_event` is the truth. A running program never gets `PIP_EV_TAPE`.

A change is reported after the driver's 250 ms card detect debounce, `HOLO_SETTLE_MS`, and, for an insertion, after the mount. While `holo_attach()` returns `SD_ERR_AGAIN`, the card is still settling: Pip-OS tries again and sets no bit.

On a removal, Pip-OS detaches the `tape` volume with the library's `fs_eject()`. It needs no card and does no I/O, so the volume slot is free and the next card mounts. After a read error on a mounted slot card that stays in, the driver detaches the card, and Pip-OS detaches the `tape` volume the same way and reports `BAD`. The card stays bad until it leaves. See [Several volumes and removable media](../guide/api/storage.md#several-volumes-and-removable-media). Pip-OS does its slot work at least inside these calls: `sleep_ms`, `poll_event`, `wait_event`, `read_buttons`, `read_dial`, `file_read`, `holo_enumerate` and `holo_eject_event`. A ROM that makes none of them sees no slot change.

```mermaid
stateDiagram-v2
    [*] --> Empty
    Empty --> Settling: card detect low
    Settling --> Empty: card left in the debounce, the attach or the mount, no bit
    Settling --> Mounted: debounce over, mount ok / INSERTED
    Settling --> Bad: debounce over, card or mount refused / BAD
    Mounted --> Empty: card pulled / REMOVED
    Mounted --> Bad: read error, card still in / BAD
    Bad --> Empty: card pulled / REMOVED
```

### What a ROM does

1. At start, read `hw_flags`. With `PIP_HW_TAPE` clear, the list of items changes only when the ROM changes the boot card itself.
2. Call `holo_enumerate` and show the list. `PIP_HOLO_SLOT` tells which items sit on the slot.
3. On each `PIP_EV_TAPE`, and after each `holo_launch` returns, call `holo_eject_event`.
4. When it returns a non-zero mask, call `holo_enumerate` again. A ROM may show a message on `BAD` and drop it on `REMOVED`.

The loop also covers a read error. A `holo_launch` that returns `-PIP_EIO` for a program from the tape is followed by `holo_eject_event`, which returns `BAD`, and the ROM enumerates again without the items of the tape.

### Not specified

- No time bound between a card change and its report.
- No listing of the folders of the tape, and no access to a file there that is not an item. `file_open` and `dir_list` reach the boot card only.
- One slot. A second slot needs a new ABI version.

## Sandbox

Pip-OS runs every image in USR mode behind an identity map of 1 MiB sections.

| Memory | ROM | Program |
|---|---|---|
| Pip-OS kernel, back buffers | No access | No access |
| Peripherals (MMIO) | No access | No access |
| ROM slot | Read and write | Read only |
| ROM heap and stack | Read and write | No access |
| Program slot | No access | Read and write |
| Program heap and stack | No access | Read and write |

- Pip-OS checks the image's CRC before it runs it.
- An image that faults is ended. A fault is a bad memory access or an undefined instruction.
- When a program faults, control returns to the ROM and `holo_launch` returns `-PIP_EFAULT`. Pip-OS shows nothing on screen. The ROM decides what to show.
- When the ROM faults, Pip-OS shows the fault on screen and stops running the ROM.

The sandbox does not protect an image from itself: its code, heap and stack are all writable. It sets no limit on CPU time as such. An image that makes no call for `hang_ms` is ended, or the device restarts, as [Hang recovery](#hang-recovery) says. With `hang_ms = 0` the rule is off: such an image runs on, the mode selector cannot end it, and the hardware watchdog does not catch it, since the timer tick still kicks it.

The map depends on the cache and MMU setup proven by the framebuffer spike. Its behaviour on real BCM2837 hardware is pending hardware validation.

RobCo-Core provides the mechanism for both levels in [`umode.h`](../guide/api/umode.md): `umode_run()` runs a program in USR mode and returns on exit, fault or kill, the `svc #0` entry hands each call to a handler, `umode_range_ok()` checks pointers, and with the MMU on the task's regions are the only user-accessible memory. A watchdog built on `umode_request_kill()` can also limit CPU time. Pip-OS decides how it uses them: the syscall table, the regions per level and the policy are its own. The library's system-call path preserves more than this ABI asks: every register but r0, and the flags.

## SDK

Pip-OS ships an SDK in its `sdk/` folder.

| File | Use |
|---|---|
| `include/pipos/*.h` | Syscall numbers, structs, error codes, `pip_*` wrappers |
| `crt0.S` | Branch stub, `rimg` header, META area, BSS clear, call to `pip_main` |
| `rom.ld` | Links at `0x00400000` |
| `holotape.ld` | Links at `0x00800000` |
| `libpip.a` | Syscall wrappers and a small libc |
| `pipos-app.mk` | Make fragment: flags, link, `rimg.py seal` |

A ROM project, such as Deitrix, adds Pip-OS as its only submodule at `external/pip-os`. It reaches RobCo-Core through Pip-OS's own submodule, so both use the same RobCo-Core commit. Its Makefile looks like this:

```make
PIPOS_SDK := external/pip-os/sdk
IMAGE     := ROM1.ROM
KIND      := rom            # or holotape
NAME      := DEITRIX
SRCS      := src/main.c src/ui.c
include $(PIPOS_SDK)/pipos-app.mk
```

`pipos-app.mk` sets magic and subtype from `KIND`, builds with the RobCo-Core flags, links with `rom.ld` or `holotape.ld`, and calls `tools/rimg.py seal`. ROM and program code must not include RobCo-Core driver headers. It talks to hardware only through syscalls.

### Calls newer than the target ABI

A project states the lowest ABI it needs. The SDK headers hide every call newer than that ABI, so a project that uses one fails to compile. This is a rule for the headers in Pip-OS.

The target has major 1. The headers of 1.0 refuse a target of another major. Nothing is newer than 1.0, so they hide nothing.

The target promises one thing: the code calls nothing newer than the target. On a kernel whose ABI minor is at or above the target, no call the headers expose returns `-PIP_ENOSYS` for being unknown. The loader still accepts the image on an older kernel of the same major, as the [version rule](#pip-os-abi) says. There, a call added after that kernel's minor returns `-PIP_ENOSYS`. A program that must run on such a kernel reads `abi_version` in [`pipos_startup_t`](#entry-state) at start and handles `-PIP_ENOSYS`.

| Rule | Detail |
|---|---|
| The macro | `PIPOS_ABI_TARGET`. The build defines it to `(MAJOR << 16) \| MINOR` of the project's ABI, such as `0x00010000` for 1.0. Studio passes it with the `abi_define` field of `flags.json`, as [SDK_PACKAGE.md](./SDK_PACKAGE.md#flagsjson) says. |
| Not defined | The headers define it to the ABI they implement. A build that does not set it sees every call. A Makefile build sets it with the `ABI` variable of [pipos-app.mk](#the-target-abi-in-pipos-appmk). |
| Larger than the headers' ABI | A compile error that names both versions |
| Another major than the headers' ABI | A compile error that names both versions |
| What is hidden | The `pip_*` wrapper of each call added after the target, and its syscall number. With the headers of 1.0 the one target is 1.0, and nothing is hidden. A call that a later minor adds is visible only to a target of that minor or above. |
| What stays visible | Struct layouts, every field included, since a struct is the same size on every kernel of the major. Error codes. Constants that come with a newer call, because an image ignores bits and events it does not know. |
| A use of a hidden call | Fails at compile time, with an error that names the call and the ABI that added it |
| The image header | The startup code, compiled with the same define, writes the same value into `abi_version`. See [Startup code](./SDK_PACKAGE.md#startup-code). The loader checks only its major. |

### The target ABI in pipos-app.mk

`pipos-app.mk` takes the project's ABI in one optional variable, `ABI`. `pipos-app.mk` in Pip-OS reads it, and the Makefile of the SDK's example program sets it.

| Rule | Detail |
|---|---|
| The variable | `ABI := MAJOR.MINOR`, decimal, with the limits of `target.abi` in [STUDIO_PROJECT.md](./STUDIO_PROJECT.md#target), such as `ABI := 1.0`. No part has a leading zero, so the Makefile and the manifest spell one ABI the same way. |
| What it does | `pipos-app.mk` passes `-DPIPOS_ABI_TARGET=<abi>` to the compile of `crt0.S` and to the compile of every file of `SRCS`. `<abi>` is `0x` and 8 lower case hex digits, `(MAJOR << 16) \| MINOR`, such as `0x00010000`. |
| The library | `libpip.a` is never compiled with the define. It holds the wrapper of every call of the headers' ABI, and it is the same archive for every project and every target. |
| Not set | No define is passed. The headers use their own ABI. |
| A bad value | Make stops before it compiles anything, with a message that names `ABI`: a value that is not `MAJOR.MINOR`, a part with a leading zero, a part above 65535, or a major other than 1. |
| Larger than the headers' ABI | The compile error of the table above |
| A change of the value | Rebuilds the startup code and every source, as a change of `NAME` or of a flag does |

A project that also has a Studio manifest, `NAME.robco`, sets `ABI` to the value of `target.abi`, so that both builds write the same `abi_version`. See [A project that also builds with a Makefile](./STUDIO_PROJECT.md#a-project-that-also-builds-with-a-makefile).

## Other versions

| Pair | What happens |
|---|---|
| A ROM of another major | The loader refuses it at step 5 of the [validation](./IMAGE_FORMAT.md#validation), `RIMG_E_ABI`, with the name `abi`. Pip-OS runs no ROM, as for any ROM that fails validation. |
| A program of another major | `holo_launch` returns `-PIP_ENOEXEC`, as for any item that fails validation. `holo_enumerate` still lists the item: its checks are the magic, the version and the size, as [Listing](#listing) says, and not the ABI. |
| An image built for 1.0 on a later 1.x Pip-OS | It runs. It ignores an event type, a `PIP_EV_SYSTEM` code and a flag bit it does not know. |
| An image built for a later 1.x on a 1.0 Pip-OS | It loads. A call that a later minor adds returns `-PIP_ENOSYS`. |

The image tools of this library hold major 1 for `ROM1` and `ROBCO78`. See [Magics](./IMAGE_FORMAT.md#magics).

## Changes

| Version | Change |
|---|---|
| 1.0 | The first version. |

Pip-OS implements 1.0.
