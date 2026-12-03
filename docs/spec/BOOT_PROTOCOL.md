# Boot protocol

## Chains

| Chain | Order |
|---|---|
| Terminal | Firmware → RETROS-BIOS → MFBootAgent → UOS, MAINT or DIAG |
| Pip-Boy | Firmware → Pip-OS → Deitrix ROM → holotapes |

The chains are separate. MFBootAgent never loads Pip-OS. Every stage also boots alone, straight from the firmware or QEMU, with no earlier stage.

## Finding, loading and entering the next stage

| Stage | Loads | Path | Slot base |
|---|---|---|---|
| RETROS-BIOS | MFBootAgent | `/ROBCO/MFBOOT.SYS`, then `/ROBCO/MFBOOT.BAK` | `0x00200000` |
| MFBootAgent | Entry chosen in the menu | From `/ROBCO/BOOT.CFG`. Default `/ROBCO/UOS.SYS`. | `0x00400000` |
| Pip-OS | Deitrix | `/PIPBOY/ROM1.ROM` | `0x00400000` |
| Pip-OS | Holotape, when Deitrix asks | `<NAME>.HTP` in the root of the holotape slot card, then `/PIPBOY/HOLO/<NAME>.HTP` | `0x00800000` |

Each loader:

1. Mounts the boot volume on the SD card through FatFs, by the rule in [Boot volume](#boot-volume).
2. Opens the file, reads it into the slot and validates it as described in [IMAGE_FORMAT.md](./IMAGE_FORMAT.md). A failed attempt emits `ev=error` with the code and the path. A switch to the backup file emits `ev=fallback`. Once an image has loaded and passed every check, the stage emits `ev=load` with its path, size and CRC.
3. Updates the boot info, as described below.
4. Prepares the CPU for the jump.
5. Enters the image at `load_addr`. Emits `ev=jump` right before. RETROS-BIOS and MFBootAgent enter it by a handoff, and Pip-OS by a launch. [State at entry](#state-at-entry) gives the state of each.

For a holotape, Pip-OS emits other events at steps 2 and 5: `ev=holo_error` for a failed attempt, no `ev=load`, and `ev=holo_start` right before it enters the tape. [Whose line a marker is](#whose-line-a-marker-is) lists the lines of every transfer.

`robco_handoff(entry, bi, fdt_or_atags)` in `src/arch/handoff.c` does steps 4 and 5 of a handoff, in this order:

1. Masks IRQ and FIQ on the CPU.
2. Disables FIQ routing and every IRQ source at the interrupt controller at base + `0xB200`: pending 1, pending 2 and basic. It does not touch the local controller of BCM2836 and BCM2837 at `0x40000000`.
3. Sets system timer compare channels 1 and 3, the channels the ARM side owns, to one tick before the current counter value, so they cannot match for about 71 minutes. Then it clears their match flags. The next stage takes no stale timer interrupt when it unmasks a timer source.
4. If the MMU or D-cache is on and the image links `mmu_disable()`, which any image that uses `mmu.h` or `cache.h` does, it calls it. `mmu_disable()` cleans and invalidates the whole D-cache on every supported CPU, then turns the MMU, D-cache and I-cache off. Otherwise it turns the MMU and D-cache off, and cleans the D-cache first only on ARM1176.
5. Invalidates the I-cache and the branch predictor.
6. Jumps to `entry` in SVC mode with IRQ and FIQ masked, and with r0 to r3 as the handoff column of [State at entry](#state-at-entry) gives them.

The caller may call `robco_handoff()` with the MMU and caches on or off when it turned them on with `mmu.h`. The next stage then starts with them off and every dirty line in memory. An image that turned the caches on by its own code, without linking `mmu.h` or `cache.h`, must clean them first on ARMv7 and later. The caller drains the UART with `uart_flush()` before the call: `robco_handoff()` does not touch the UART. The cache behaviour of the handoff is pending hardware validation.

Pip-OS enters ROMs and holotapes differently, in USR mode. That transfer is a launch, not a handoff.

### Firmware entry, handoff and launch

An image gets control in three ways. Every spec file uses these three names, and only for these three things.

| Kind | What it is | Where it happens | Does it return |
|---|---|---|---|
| Firmware entry | The firmware of the board loads an image at `0x8000` and jumps into it. No stage of the suite ran before it. The CPU mode depends on the board: SVC on BCM2835, HYP on BCM2836 and BCM2837. In the tests the firmware stub takes the place of the firmware. | The firmware into the first image of a chain, and into an image booted alone | Never |
| Handoff | A stage loads the next image and jumps into it through `robco_handoff()`, always in SVC mode. The stage that hands off ends there: nothing gives control back to it. | RETROS-BIOS into MFBootAgent. MFBootAgent into UOS, MAINT or DIAG. | Never |
| Launch | Pip-OS runs an image in USR mode. Pip-OS stays in charge: it serves the system calls of the image, and it runs on when the image ends. | Pip-OS into the ROM, at boot. Pip-OS into a holotape, when the ROM calls `holo_launch`. | Yes, when the image ends or Pip-OS kills it |

The terminal chain is one firmware entry, then only handoffs. The Pip-Boy chain is one firmware entry, into Pip-OS, then only launches.

The firmware entry is no handoff. An image that the firmware entered must not expect the state of a handoff: on BCM2836 and BCM2837 it starts in HYP mode and must leave it, as step 3 of the [startup sequence](./BOARD_SUPPORT.md#startup-sequence) does. `src/arch/start.S` runs first in every image that links RobCo-Core, so it accepts both kinds of entry. The marker `ev=handoff` is named after the trust rule it reports. An image that is no first stage prints it after a firmware entry too, with `trusted=0`.

A launch nests once. While a holotape runs, the ROM waits inside `holo_launch`, and a holotape launches nothing, by [Launching](./PIPOS_ABI.md#launching).

A restart of the board is none of the three. It ends every image, and the firmware then enters the first image again.

[Whose line a marker is](#whose-line-a-marker-is) says what each side prints around each of the three.

### State at entry

This table is the only place that says what an image finds when it gets control. Every other sentence of the specs that names one of these properties follows this table and links here.

The stub column is the firmware entry as the tests make it: `tests/fwstub/fwstub.S`, loaded by `boot()` of `tests/harness/boot.py`, by [Firmware stub plus loader](./TESTING.md#firmware-stub-plus-loader).

| Property | Firmware entry, on a board | Firmware entry, by the stub of the tests | Handoff, through `robco_handoff()` | Launch, by Pip-OS |
|---|---|---|---|---|
| Processor mode | SVC on BCM2835. HYP on BCM2836 and BCM2837. Not verified in code. | SVC on `raspi0` and `raspi1ap`. Non-secure HYP on `raspi2b` and `raspi3b`, or SVC there with `mode="svc"`. | SVC | USR |
| Interrupts | Not defined. `start.S` masks IRQ and FIQ itself at step 3. Not verified in code. | IRQ and FIQ masked in CPSR. On the SVC path of `raspi0`, `raspi1ap` and `raspi2b` that is the reset state of the CPU, which the stub leaves. | IRQ and FIQ masked in CPSR. FIQ routing and every IRQ source disabled at the interrupt controller at base + `0xB200`. The local controller of BCM2836 and BCM2837 is as the previous stage left it. | IRQ enabled. FIQ masked. |
| MMU and caches | Off. `start.S` does not turn them off, so an image relies on this. Not verified in code. | Off: the reset state of the CPU, which the stub leaves | MMU off. D-cache off. It is cleaned and invalidated first when the previous stage links `mmu.h` or `cache.h`, and cleaned on ARM1176 otherwise. I-cache and branch predictor invalidated. I-cache off when the previous stage used `mmu.h`. Pending hardware validation. | MMU on, with the map of [Sandbox](./PIPOS_ABI.md#sandbox). D-cache and I-cache on. |
| `r0` | `0`. Not verified in code. | `0` | `0` | Address of `pipos_startup_t` |
| `r1` | The machine type. Not verified in code. | The machine id of the board table: `0xC42` or `0xC43` | The `r1` that the stage that hands off got at its own entry | `0` |
| `r2` | Address of the ATAGS list, `0x100`, with no `.dtb` on the card. Address of the DTB with one. Not verified in code. | `0x100`, an ATAGS list with `ATAG_CORE`, `ATAG_MEM` and `ATAG_NONE` | `0x00101000`, the DTB or ATAGS copy, or `0` if there is none | `0` |
| `r3` | Not defined | Not defined. The stub as built leaves `0`. | `0x00100000`, the address of the boot info | `0` |
| Other registers | Not defined | Not defined | Not defined | `lr` is the exit trampoline. `r4` to `r12` are `0`. |
| Stack | None. The image sets its own stacks at step 5 of the startup sequence. | None, as on a board | None, as on a board. No image uses a stack of the previous stage. | `sp` is the top of the image's own region: `0x01800000` for the ROM, `0x02000000` for a holotape. The stack is 64 KiB. |
| Where the image sits | At `0x8000`, the file as it is on the card. The firmware checks nothing. Not verified in code. | At `0x8000`, the file byte for byte | At its `load_addr`, which equals the slot base: `0x00200000` or `0x00400000`. The loader validated it. | At its `load_addr`, which equals the slot base: `0x00400000` for the ROM, `0x00800000` for a holotape. Pip-OS validated it. |
| Entry point | `0x8000`, byte 0 of the image | `0x8000` | `load_addr`, byte 0 of the image | `load_addr`, byte 0 of the image |
| Boot info block | None. `r3` is not defined, and RAM at `0x00100000` can hold an old block after a restart. A first stage reads neither. | None. `r3` is `0`, so the [trust rule](#trust-rule) fails and the image cold-boots. | A sealed `robco_bootinfo_t` at `0x00100000`. The image trusts it by the trust rule. | None that the image can read. Pip-OS keeps its block in its own range. The image gets `pipos_startup_t`. |
| UART | Not relied on. The image sets up the PL011 itself, pins and divisor. Not verified in code. | Not set up | PL011 on, as the previous stage set it. Its FIFO is drained when that stage called `uart_flush()` before the handoff. | No access. The image prints through the `log` call. |
| Framebuffer | Not relied on. The image asks for its own through the mailbox. Not verified in code. | Not set up | Left on when a previous stage set one up. Its address is in the boot info, and caps bit 0 is set. | No access. The image draws through the system calls. |
| System timer | Not defined | The reset state | Compare channels 1 and 3 parked a full counter wrap ahead, their match flags cleared | No access. Pip-OS owns the timer. |
| Vector base | Not defined. The image sets it at step 6 of the startup sequence. | Not defined, as on a board | Still the one of the previous stage, until step 6 of the startup sequence | The one of Pip-OS. A fault of the image goes to Pip-OS. |
| Secondary cores | Held by the firmware outside the image on BCM2836 and BCM2837. Not verified in code. `start.S` parks a core that reaches the entry point all the same, at step 2. | Cores 1 to 3 parked in a `wfi` loop inside the stub. Core 0 alone enters the image. | As they were: `robco_handoff()` starts no core and moves none. Core 0 alone enters the image. | As they were. Core 0 alone runs the image. |

Where each column was read:

| Column | Read in | What stays open |
|---|---|---|
| Firmware entry, on a board | The firmware is not code of the suite, so no cell of this column can be verified in code. The cells follow what `start.S` and `bootinfo_copy_fw_blob()` accept. One run on a Zero W 1.1 printed `entry_mode=svc`, see [the Zero W result](../HARDWARE_VALIDATION.md#zero-w-11-exampleshello-2026-11-24). | Every cell marked "Not verified in code". HYP mode on BCM2836 and BCM2837, the state of the MMU and where the firmware holds the secondary cores were never seen on a board. |
| Firmware entry, by the stub | `tests/fwstub/fwstub.S`, `tests/fwstub/a64_shim.py`, `boot_args()` of `tests/harness/boot.py` | The reset state of the CPU is QEMU's, not the stub's code |
| Handoff | `src/arch/handoff.c` and `src/arch/start.S`. The three callers for `r2`, `r3` and `uart_flush()`: `examples/chain1/main.c`, `src/main.c` of RETROS-BIOS and `src/main.c` of MFBootAgent. | The cache cells are pending hardware validation. No handoff ran on a board. |
| Launch | `src/arch/umode_entry.S` and `src/arch/umode.c` of RobCo-Core. `kernel/rom.c`, `kernel/sys_holo.c`, `kernel/holo.h`, `kernel/main.c` and `sdk/include/pipos/abi.h` of Pip-OS. | The map on BCM2837 is pending hardware validation, as [Sandbox](./PIPOS_ABI.md#sandbox) says |

Three rules follow from the table:

1. An image that links RobCo-Core works after a firmware entry on a board, after one by the stub and after a handoff. `start.S` sets every cell that differs between the three.
2. The writer of an image that does not link `start.S` must do steps 2 to 6 of the [startup sequence](./BOARD_SUPPORT.md#startup-sequence) in the image's own start code: park the secondary cores, leave HYP mode, mask the interrupts, set the stacks and set the vector base.
3. The writer of an image must not rely on a cell that says "Not defined" or "Not relied on".

### Boot volume

Every stage picks the same FAT volume with `fs_mount_boot()`. A card with no partition table and a FAT boot sector at block 0 is one volume, the whole card. Otherwise the stage reads the four primary MBR entries. It tries the entries with a FAT type byte in slot order, then the other entries in slot order, since some tools write a wrong type byte. Extended entries and a GPT protective entry are never mounted, and a GPT card is not supported. A stage passes the files it loads as markers, such as `/ROBCO/MFBOOT.SYS` and `/ROBCO/MFBOOT.BAK` for RETROS-BIOS. It uses the first volume that mounts and holds a marker as a regular file of at least one byte. When no volume holds one, it uses the first volume that mounts, and the load reports the missing file. When nothing mounts, the stage fails with `code=io`.

`boot_part_lba` is the first block of the chosen volume, or 0 for a card with no partition table.

The Pi firmware has its own rule, and it runs before any RobCo code. It loads the first-stage image from a FAT volume it chooses itself, in practice the first partition. This is not verified on hardware here. So put the first-stage image on the first partition. The rule above only decides where the later stages look.

### BOOT.CFG

`/ROBCO/BOOT.CFG` is INI text in the syntax of [`ini.h`](../guide/api/buses.md#configuration-files-inih), which parses this example as it stands, section names with a space included. `tests/host/test_ini.c` reads the example from this file. MFBootAgent reads `[boot]` and the `[entry NAME]` sections. RETROS-BIOS reads `[bios]`. The maintenance image reads `[maint]`.

```
[boot]
default = UOS
timeout = 3

[entry UOS]
path = /ROBCO/UOS.SYS
cmdline =

[entry MAINT]
path = /ROBCO/MAINT.SYS

[entry DIAG]
path = /ROBCO/DIAG.SYS
```

#### The `[boot]` and `[entry NAME]` sections

| Section | Key | Value | Default |
|---|---|---|---|
| `[boot]` | `default` | The name of an entry | The first entry |
| `[boot]` | `timeout` | Seconds, 0 to 99 | None: the menu waits for a key |
| `[entry NAME]` | `path` | Absolute 8.3 path of the image, as the rules below state | None: the entry is dropped |
| `[entry NAME]` | `cmdline` | Up to 127 printable ASCII characters, copied to `cmdline` in the boot info | Empty |

| Limit | Value |
|---|---|
| Entries | 8 usable entries. A dropped section does not take a slot. |
| Entry name | 1 to 15 characters, each a letter, a digit, `_` or `-` |
| `path` | 63 characters, so it fits `boot_path` with its NUL. At most 8 components, each 8.3. |
| `cmdline` | 127 characters, so it fits `cmdline` with its NUL. The INI reader caps a value at 127 bytes, so a longer line makes the whole file bad. |
| File size | 4096 bytes. A longer file is a read error. |

Rules:

- A reader uses `ini_parse_sections()`, not `ini_parse()`. `ini_parse()` calls its handler only for keys, so it cannot see a section with no keys. Then `[entry UOS]` with no keys, followed by a second `[entry UOS]` with a path, would look like one section. `ini_parse_sections()` reports every section header in file order, empty ones and repeats included, before the keys under it.
- The handlers run for each line before the parse reaches a bad line. So the reader acts on the sections and keys only after the call returns `0`.
- Section names, key names and entry names are case-insensitive. The menu shows an entry name as written. Values keep their case.
- An entry header is `entry`, one or more spaces or tabs, then the name. `ini.h` trims the spaces around the whole header.
- Within one section, a key given twice takes its last value. `[boot]` given twice acts as one section.
- The reader takes each `[entry ...]` header in file order and gives it exactly one result, in this order of tests:
  1. `[entry]` with no name, or a name that breaks the limit: the section is dropped and counts as `bad`.
  2. A name that an earlier entry header used: the section is dropped and counts as `dup`. The earlier header keeps the name, even when it was dropped for a bad name rule or a missing or bad value. So the first of two headers with the same name always wins.
  3. No `path` key, or a `path` or `cmdline` that breaks the rules below: the section is dropped and counts as `bad`.
  4. The 8 slots are full: the section counts as `ignored`.
  5. Otherwise the entry takes the next slot. The menu lists the slots in file order.
- The `entries` key of the `config` marker is the number of filled slots. `dup` counts only step 2. `bad` counts steps 1 and 3, plus a bad `timeout`. The keys of a dropped or ignored section count nowhere else.
- An entry with no usable `path` is dropped and counts as `bad`. A bad `path` value counts as `bad` too.
- The rules below apply to the value after INI decoding, so a `\n` escape in a quoted value is a newline byte.
- A usable `path` follows the [boot partition name rule](./IMAGE_FORMAT.md#files-on-the-sd-card): `/`, then 1 to 8 components separated by `/`, 63 characters at most. Each component is a name of 1 to 8 characters, then optionally a dot and an extension of 1 to 3 characters. Each character is an ASCII letter, a digit, `_`, `-` or `~`. FAT allows more characters, such as `$` and `!`. This set is a deliberate subset. An empty component, a `/` at the end, `.` or `..` breaks the rule. A path that breaks the rule makes the entry dropped, counted as `bad`.
- Letters may be written in either case. FAT names are case-insensitive, so the stage upper-cases the path, then compares and stores it in that form. `boot_path` in the boot info and the `path` key of the markers hold the upper-case path. `path = /robco/uos.sys` loads `/ROBCO/UOS.SYS`.
- A usable `cmdline` holds only printable ASCII, 0x20 to 0x7E. A control byte, a byte above 0x7E or a newline from a `\n` escape makes it bad. The whole entry is then dropped and counts as `bad`. The stage does not boot the entry with an empty command line, because an operating image must not start with a changed command line.
- `timeout` follows the number rule of `delay_ms`: one or more ASCII digits and nothing else. A value above 99 becomes 99 and counts as `clamped`. A bad value counts as `bad`, and the menu waits as with no key.
- `timeout = 0` shows the menu, then boots the default entry at once. With no `timeout` key the menu waits for a key.
- A `default` that names no entry in a slot, or no `default` key, means the first slot. A `default` that names a dropped or ignored section counts the same way.
- Unknown keys, keys before the first section and keys in unknown sections count as `unknown`. MFBootAgent skips `[bios]` and `[maint]` without a count.
- A line that does not parse makes the whole file bad. A file that parses but leaves no entry with a usable path is bad too, also an empty file.
- A missing file, a read error or a bad file gives the menu with one entry, `UOS` at `/ROBCO/UOS.SYS`, and no timeout. The `config` marker reports each case.

#### Examples

An empty section takes its name first:

```
[entry UOS]

[entry UOS]
path = /ROBCO/UOS.SYS

[entry MAINT]
path = /ROBCO/MAINT.SYS
```

The first `[entry UOS]` has no `path`. It counts as `bad` and keeps the name `UOS`. The second counts as `dup`, although it has a path. The menu shows one entry, `MAINT`. The `config` marker has `entries=1 dup=1 bad=1`.

Dropped sections do not take slots:

```
[entry E1]
[entry E2]
[entry E3]
[entry E4]
[entry E5]
[entry E6]
[entry E7]
[entry E8]
[entry E9]
path = /ROBCO/UOS.SYS
```

`E1` to `E8` have no `path`. Each counts as `bad` and takes no slot. `E9` takes the first slot. The menu shows one entry, `E9`. The `config` marker has `entries=1 ignored=0 bad=8`.

#### The `[bios]` section

RETROS-BIOS reads only the `[bios]` section and ignores every other section. MFBootAgent ignores `[bios]`. This section is a draft.

```
[bios]
delay_ms = 1000
beep = on
scheme = green
```

| Key | Values | Default |
|---|---|---|
| `delay_ms` | Length of the key window in milliseconds, 0 to 10000 | `1000` |
| `beep` | `on`, `off`, `yes`, `no`, `true`, `false`, `1`, `0` | `on` |
| `scheme` | Screen colours: `green`, `amber`, `blue`, `white` | `green` |

Key names and the words of `beep` and `scheme` are case-insensitive.

A `delay_ms` value is one or more ASCII digits and nothing else. Leading zeros are fine. A sign, a space inside the number, a unit such as `ms` or any other character makes the value bad. A run of digits past 4294967295 saturates there. A value above 10000 is then clamped to 10000. So `delay_ms = 1000000000` gives 10000, and `delay_ms = 10ms` is bad. With `delay_ms = 0` there is no key window.

A bad value or an unknown key in `[bios]` is skipped and counted, and the key keeps its default. A line that does not parse as INI makes the whole file bad: every key takes its default. A missing file means the defaults too. The `config` marker reports each case.

#### The `[maint]` section

The [maintenance image](#maintenance-image) reads only the `[maint]` section and ignores every other section. MFBootAgent and RETROS-BIOS ignore `[maint]` without a count.

| Key | Values | Default |
|---|---|---|
| `restore_users` | `on`, `off` | `off` |

- The key name and the words are case-insensitive.
- `on` turns the restore users tool on. Any other value keeps it off.
- A value other than `on` or `off` is bad. It counts as `bad`, and the tool stays off.
- An unknown key in `[maint]` counts as `unknown` and is skipped.
- `[maint]` given twice acts as one section. A key given twice takes its last value.
- A missing file, a read error or a line that does not parse leaves the tool off. The `config` marker of the maintenance image reports each case.
- The shipped card leaves the key `off`.

## Registers at entry

The registers of a handoff, as `robco_handoff()` sets them:

| Register | Value |
|---|---|
| r0 | `0` |
| r1 | Machine type the firmware passed in r1 |
| r2 | Address of the DTB or ATAGS copy, `0x00101000`, or `0` if there is none |
| r3 | `0x00100000`, the boot info address |

These are the handoff cells of [State at entry](#state-at-entry). The same table has the registers of a firmware entry, where r3 is not defined, and of a launch.

## Entry API

Every image provides one C entry point:

```c
void robco_main(void);
```

`start.S` calls `robco_start()`. It detects the board, then calls `robco_main()`. If `robco_main()` returns, the image halts. See the startup sequence in [BOARD_SUPPORT.md](./BOARD_SUPPORT.md).

`robco_main()` takes no arguments. Code reads the entry state through accessors:

| Accessor | Header | Returns |
|---|---|---|
| `robco_boot_args()` | `robco/boot.h` | `robco_boot_args_t`: r0 to r3 at entry and the entry mode, CPSR bits [4:0], as `start.S` saved them. [State at entry](#state-at-entry) says what they hold after a firmware entry and after a handoff. |
| `board_get()` | `robco/board.h` | `robco_board_t`: MIDR, SoC, peripheral base, VC bus alias, board revision, ARM memory |
| `bootinfo_get()` | `robco/bootinfo.h` | `const robco_bootinfo_t *`, the trusted block, the block the image built with `bootinfo_build()`, or `NULL` |
| `bootinfo_inherited()` | `robco/bootinfo.h` | 1 if the block from the previous stage passed the trust rule |

The accessors return pointers to data the library owns. Callers must not write through them.

## Boot info

The boot info block lives at `0x00100000` in the terminal chain. Pip-OS keeps its own copy inside its own range. [State at entry](#state-at-entry) says which kind of entry gives an image a block. The struct is version 1.

All fields are little-endian. The struct is packed with no padding. Strings are ASCII and NUL-terminated within their arrays.

```c
#include <stdint.h>

#define ROBCO_BOOTINFO_ADDR     0x00100000u
#define ROBCO_BOOTINFO_MAGIC    0x524F4243u  /* "CBOR" in memory, reads "ROBC" as a word */
#define ROBCO_BOOTINFO_VERSION  1u
#define ROBCO_HANDOFF_FDT_ADDR  0x00101000u
#define ROBCO_HANDOFF_FDT_MAX   0x0001F000u

typedef struct __attribute__((packed)) robco_bootinfo {
    uint32_t magic;
    uint16_t version;
    uint16_t size;
    uint32_t crc32;
    uint32_t stage;
    uint32_t board_rev;
    uint32_t soc;
    uint32_t periph_base;
    uint32_t midr;
    uint32_t mem_base;
    uint32_t mem_size;
    uint32_t fw_r0;
    uint32_t fw_r1;
    uint32_t fw_r2;
    uint32_t fdt_addr;
    uint32_t fdt_size;
    uint32_t caps;
    uint32_t uart_type;
    uint32_t uart_clock;
    uint32_t uart_baud;
    uint32_t fb_addr;
    uint32_t fb_size;
    uint32_t fb_width;
    uint32_t fb_height;
    uint32_t fb_pitch;
    uint32_t fb_depth;
    uint32_t fb_order;
    uint16_t con_cols;
    uint16_t con_rows;
    uint16_t con_cx;
    uint16_t con_cy;
    uint32_t con_scheme;
    uint32_t boot_dev;
    uint32_t boot_part_lba;
    uint32_t boot_flags;
    char     boot_path[64];
    char     cmdline[128];
} robco_bootinfo_t;

_Static_assert(sizeof(robco_bootinfo_t) == 320, "robco_bootinfo_t must be 320 bytes");
```

| Offset | Size | Field | Meaning |
|---|---|---|---|
| `0x000` | 4 | `magic` | `0x524F4243` |
| `0x004` | 2 | `version` | `1` |
| `0x006` | 2 | `size` | `320`, the struct size |
| `0x008` | 4 | `crc32` | CRC-32/ISO-HDLC over `size` bytes with this field as 0 |
| `0x00C` | 4 | `stage` | Stage that wrote the block last. See stage ids. |
| `0x010` | 4 | `board_rev` | Raw value of mailbox tag `0x00010002` |
| `0x014` | 4 | `soc` | `0x2835`, `0x2836`, `0x2837` or `0x2711` |
| `0x018` | 4 | `periph_base` | Peripheral base from the detection table |
| `0x01C` | 4 | `midr` | Raw MIDR |
| `0x020` | 4 | `mem_base` | ARM memory base, mailbox tag `0x00010005` |
| `0x024` | 4 | `mem_size` | ARM memory size in bytes, same tag |
| `0x028` | 4 | `fw_r0` | r0 the firmware passed to the first stage |
| `0x02C` | 4 | `fw_r1` | r1 the firmware passed, the machine type |
| `0x030` | 4 | `fw_r2` | r2 the firmware passed, the original ATAGS or DTB address |
| `0x034` | 4 | `fdt_addr` | Address of the copy, `0x00101000`, or 0 |
| `0x038` | 4 | `fdt_size` | Size of the copy in bytes, or 0 |
| `0x03C` | 4 | `caps` | Capability bits. See below. |
| `0x040` | 4 | `uart_type` | Console UART: 0 none, 1 PL011, 2 mini UART |
| `0x044` | 4 | `uart_clock` | UART reference clock in Hz |
| `0x048` | 4 | `uart_baud` | Console baud rate, `115200` |
| `0x04C` | 4 | `fb_addr` | Framebuffer ARM physical address, bus alias cleared. 0 if none. |
| `0x050` | 4 | `fb_size` | Framebuffer size in bytes |
| `0x054` | 4 | `fb_width` | Width in pixels |
| `0x058` | 4 | `fb_height` | Height in pixels |
| `0x05C` | 4 | `fb_pitch` | Bytes per row |
| `0x060` | 4 | `fb_depth` | Bits per pixel |
| `0x064` | 4 | `fb_order` | Pixel order from the mailbox: 0 BGR, 1 RGB |
| `0x068` | 2 | `con_cols` | Text console columns |
| `0x06A` | 2 | `con_rows` | Text console rows |
| `0x06C` | 2 | `con_cx` | Cursor column, so the next stage continues the screen |
| `0x06E` | 2 | `con_cy` | Cursor row |
| `0x070` | 4 | `con_scheme` | Colour scheme: 0 green, 1 amber, 2 blue, 3 white |
| `0x074` | 4 | `boot_dev` | 0 unknown, 1 SD on EMMC, 2 SD on SDHOST |
| `0x078` | 4 | `boot_part_lba` | First LBA of the boot volume. 0 for a card with no partition table. |
| `0x07C` | 4 | `boot_flags` | Boot flag bits. See below. |
| `0x080` | 64 | `boot_path` | Path of the image loaded last, for example `/ROBCO/UOS.SYS` |
| `0x0C0` | 128 | `cmdline` | Command line from `BOOT.CFG`, may be empty |
| | 320 | | Total, `0x140` |

A later stage keeps the screen the earlier stage left on. It passes the `fb_*` fields to `fb_adopt()` and the `con_*` fields to `console_adopt()`, and does not call `fb_init()` again. If either call rejects the description, it falls back to `fb_init()` and `console_init()`. This behaviour is pending hardware validation.

### Stage ids

| Value | Stage | `@RC` name |
|---|---|---|
| 0 | None | |
| 1 | RETROS-BIOS | `bios` |
| 2 | MFBootAgent | `bootagent` |
| 3 | UOS | `uos` |
| 4 | Maintenance image | `maint` |
| 5 | Diagnostics image | `diag` |
| 6 | Pip-OS | `pipos` |
| 7 | Deitrix | `deitrix` |

### caps bits

| Bit | Meaning |
|---|---|
| 0 | Framebuffer valid |
| 1 | PL011 initialised |
| 2 | Mini UART initialised |
| 3 | SD card initialised |
| 4 | Local interrupt controller at `0x40000000` present |
| 5 to 31 | Reserved, 0 |

### boot_flags bits

| Bit | Meaning |
|---|---|
| 0 | The loader used a fallback file, such as `MFBOOT.BAK` |
| 1 | The user asked for maintenance mode. MFBootAgent sets it when a request file was found, the maintenance screen was opened or the image it starts is a maintenance image, subtype 2, this boot. |
| 2 | The writing stage cold-booted and built the block itself |
| 3 | Maintenance was asked by a request file. See [Maintenance request](#maintenance-request). Bit 1 is set too. MFBootAgent owns bits 1 and 3. |
| 4 to 31 | Reserved, 0 |

## Trust rule

A stage trusts the boot info only if all of these hold:

1. r3 at entry equals `0x00100000`.
2. `magic` is `0x524F4243`, `version` is 1 and `size` is 320.
3. The CRC matches.

`robco_start()` applies the trust rule before `robco_main()`, unless the project's `robco_config.h` sets `ROBCO_FIRST_STAGE` to 1. `bootinfo_inherited()` gives the result and `bootinfo_get()` the trusted block. A cold-booted image gets `NULL` from `bootinfo_get()` until it calls `bootinfo_build()`.

If any check fails, the stage cold-boots. It detects the board, queries the mailbox and builds a fresh block. It sets `boot_flags` bit 2. Then it continues as normal. This is why every stage can run alone.

RETROS-BIOS and Pip-OS are first stages. They always cold-boot and ignore r3. RAM can keep an old block across a watchdog reset, and a firmware entry does not define r3, by [State at entry](#state-at-entry).

A trusting stage still reads MIDR. If MIDR differs from `midr`, it cold-boots.

Before the jump, the loader sets `stage` to its own id, updates the fields it changed, and recomputes the CRC. `bootinfo_build(bi, stage)` does this and seals the block. `bootinfo_seal()` recomputes the CRC after a later change.

A stage passes on the state it did not set up itself. Hardware such as a framebuffer stays active across the handoff, by the UART and framebuffer rows of [State at entry](#state-at-entry), so its fields stay valid. The rule: a field that describes state this stage set up comes from this stage. Every other field is carried over from the trusted block. With no trusted block, the stage fills every field itself.

| Field group | Comes from this stage when |
|---|---|
| `stage`, `board_rev`, `soc`, `periph_base`, `midr`, `mem_base`, `mem_size`, caps bit 4 | Always |
| `fw_r0`, `fw_r1`, `fw_r2` | Cold boot only |
| `fdt_addr`, `fdt_size` | The stage copied the firmware blob |
| `uart_type`, `uart_clock`, `uart_baud`, caps bit 1 | The stage configured the PL011 |
| caps bit 2 | The stage initialised the mini UART |
| caps bit 3 | The stage initialised the SD card |
| `fb_*`, caps bit 0 | The stage called `fb_init()` or `fb_adopt()` with success |
| `con_cols`, `con_rows`, `con_cx`, `con_cy`, `con_scheme` | The stage's console is active |
| `boot_dev`, `boot_part_lba`, `boot_flags`, `boot_path`, `cmdline` | Cold boot only |
| Other caps bits | Never. They are reserved and 0. |

A stage that sets up a new framebuffer without a console clears `con_cols`, `con_rows`, `con_cx` and `con_cy`, since the old console drew on the old framebuffer. It keeps `con_scheme`. A loader that picks a boot device writes the `boot_*` fields after `bootinfo_build()` and calls `bootinfo_seal()`. `bootinfo_merge()` in `src/lib/bootinfo.c` holds the rule.

## DTB and ATAGS

The first stage copies what the firmware passed in r2 to `0x00101000`. [State at entry](#state-at-entry) has r2 of a firmware entry.

- If the word at r2 is `0xD00DFEED` in big-endian order, it is a DTB. The size is the big-endian `totalsize` at offset 4.
- Otherwise, if r2 points at an `ATAG_CORE` tag, `0x54410001`, it is an ATAGS list. The size runs to and includes the `ATAG_NONE` tag.
- Otherwise there is nothing to copy.

If the size is above `0x1F000`, the stage does not copy. It sets `fdt_addr` and `fdt_size` to 0 and passes r2 = 0. With no `.dtb` on the card, the firmware passes ATAGS.

Later stages pass `fdt_addr` on unchanged. No stage edits the copy.

`bootinfo_copy_fw_blob(dest, max)` applies these rules to the saved r2 and returns the size. `bootinfo_build()` records the copy in a cold-built block.

## Serial markers

Stages print machine-readable lines on the PL011 for tests. Each marker is one line.

```
marker = "@RC" SP "stage=" name SP "ev=" event *( SP key "=" value ) CRLF
name   = 1*( lower / DIGIT / "_" )
event  = 1*( lower / DIGIT / "_" )
key    = 1*( lower / DIGIT / "_" )
value  = 1*( VCHAR except SP )
```

- Numbers are hex with `0x`, or decimal for sizes, counts and clocks. Register values and addresses are always hex with 8 digits. `mem` in `boot` is hex too.
- `soc` is the lowercase SoC name: `bcm2835`, `bcm2836`, `bcm2837`. It is not the numeric `soc` field of the boot info.
- Paths are absolute and contain no spaces.
- Markers are always on. They are not behind a debug flag.
- An image never puts a marker on a line with other output of its own. Code may print `\n` before a marker to end a partial line.
- During a launch two images print on one port. A marker of `pipos` may then follow text that a ROM or a holotape left unfinished on the same line. So a reader finds a marker by `@RC ` anywhere in a line, as [When a run is over](./SDK_PACKAGE.md#when-a-run-is-over) defines it for a tool.
- The first marker of an image that a firmware entry or a handoff entered is `boot`. An image that a launch entered, a ROM or a holotape, prints no `boot`. See [Whose line a marker is](#whose-line-a-marker-is).

Example:

```
@RC stage=bios ev=error code=crc path=/ROBCO/MFBOOT.SYS
@RC stage=bios ev=fallback path=/ROBCO/MFBOOT.BAK from=/ROBCO/MFBOOT.SYS to=/ROBCO/MFBOOT.BAK reason=crc
@RC stage=bios ev=load path=/ROBCO/MFBOOT.BAK size=81920 crc=0x1c291ca3 addr=0x00200000 name=mfboot
@RC stage=bios ev=jump entry=0x00200000
```

A marker may carry more keys than the table of [Events](#events) lists, and a stage may print events that the table does not list. Readers ignore keys and events they do not know.

### Whose line a marker is

[Firmware entry, handoff and launch](#firmware-entry-handoff-and-launch) names the three ways an image gets control. Six rules say whose line a marker is. The second column says what each rule covers.

| Rule | Covers | Detail |
|---|---|---|
| Own name | Every line | An image prints under its own stage name. `stage=` never names the image that a line is about: `load`, `jump`, `rom_exit` and `holo_kill` carry the name of the image that loaded, entered or ended the other one. An image reports its own tools and commands itself. |
| First line | A firmware entry and a handoff | The first marker of the entered image is `boot`. On an unsupported board it is the `error` of [Events](#events) instead. An image that a launch entered prints no `boot`. |
| Load | A handoff and a launch | The image that loads another one prints how the load went. The loaded image prints none of those lines for itself. |
| No return | A handoff | `jump` is the last line of the stage that hands off, with one exception. That stage never runs its own code again, so every later line belongs to the entered image, under its own name. The exception is `exception` under the old name, when the entered image faults before step 6 of its [startup sequence](./BOARD_SUPPORT.md#startup-sequence), while the vector base still points into the old stage. |
| Return | A launch | Pip-OS prints under `stage=pipos` before, during and after a launch. Its `jump` and its `holo_start` are not last lines. It ends every launch that returns with one line of its own, which ends in a line feed. While a holotape runs, the ROM that called `holo_launch` prints nothing. |
| Restart | Every image | An image that restarts the board on purpose prints `reboot` as its last line. A watchdog that runs out restarts the board with no `reboot` line. After a restart the first image prints `boot` again. Pip-OS then prints `reset` right after it. |

The stages of [Stage ids](#stage-ids) each have one name. An image that is no stage chooses its own, and two such images may share one: the conformance ROM and the conformance tape of Pip-OS both print `stage=conform`.

These rules say what the images of the suite do. They do not bind the text that a holotape prints through `log`: see [Who may print a line](./SDK_PACKAGE.md#who-may-print-a-line).

The lines around each transfer. Lines of the same stage that this table does not name may come between the lines of one cell.

| Transfer | Kind | Before, and who prints | After, and who prints |
|---|---|---|---|
| The firmware into the first image of a chain, or into an image booted alone | Firmware entry | Nothing. The firmware prints no marker. | The image: `boot`. An image that is no first stage then prints `handoff`, with `trusted=0` unless RAM held an old block that passes the [trust rule](#trust-rule). |
| RETROS-BIOS into MFBootAgent, at boot or by `BOOT` in the shell | Handoff | `bios`: `load`, `bootinfo`, `jump` | `bootagent`: `boot`, `handoff` |
| MFBootAgent into UOS, MAINT or DIAG | Handoff | `bootagent`: `choose`, `load`, `bootinfo`, `jump` | `uos`, `maint` or `diag`: `boot`, `handoff` |
| Pip-OS into the ROM | Launch | `pipos`: `load`, `rom`, `jump` | `pipos`: `rom_exit` or `rom_kill`, then `ready rom=1` |
| Pip-OS into a holotape | Launch | `pipos`: `holo_start` | `pipos`: `holo_exit` or `holo_kill`. Then `holo_launch` returns and the ROM runs on. |

The runner ROM adds its own two lines around the launch of its tape: `run` before `holo_start`, and `done` after `holo_exit` or `holo_kill`. See [Runner markers](./SDK_PACKAGE.md#runner-markers).

What comes in place of those lines when a transfer does not start, or does not end by a return:

| Case | Lines |
|---|---|
| A load fails before a handoff | The loading stage prints `error` and no `jump`. It goes on as [Failure behaviour](#failure-behaviour) says. |
| The ROM fails to load | `pipos` prints `error`, `rom` and no `jump`, then `ready rom=0`. |
| `holo_launch` does not find the tape | No line |
| A holotape fails to load | `pipos` prints `holo_error` and no `holo_start` |
| Pip-OS cannot start the image it loaded | `pipos` prints `error code=umode` after `jump` or `holo_start`. The image ran no code. |
| The ROM asks for a restart or a halt | `pipos` prints `reboot` or `halt` as its last line. The launch of the ROM does not return. |
| The power button stays down past `power_restart_ms` | `pipos` prints `halt`, then `reboot source=hold` as its last line. `halt` comes at the power hold time, `reboot` at the restart time. This is the one case where a `halt` line is followed by a `reboot` line of the same boot. A button released before `power_restart_ms` gives `halt` alone, as the last line. See [A long hold of the power button](./PIPOS_ABI.md#a-long-hold-of-the-power-button). |
| The Restart row of the Pip-OS rescue screen | `pipos` prints `reboot source=rescue` as its last line. See [Rescue start](./PIPOS_ABI.md#rescue-start). |
| An image stops on a fault of its own | It prints `exception` or `panic` under its name. No transfer follows. |
| A watchdog restarts the board | No `reboot` line. `uos` and `pipos` arm a watchdog. The device watchdog of `uos` prints `wdog result=expired` before it restarts the board. The hang rule of `pipos` prints `hang` before it restarts the board, see [Hang recovery](./PIPOS_ABI.md#hang-recovery). A hardware watchdog prints nothing. |

A reader keeps every line. It learns from `boot` that an image started, and it never drops a line because a `jump` came before it. A `boot` that follows no `jump` of a handoff is the first line after a power-on or a restart.

The exception of the rule `No return` comes from the code alone: `robco_handoff()` leaves the vector base as it is, and `start.S` sets it at step 6. No test produces that line.

### Events

This table is the only place that says which stage prints an event. `Printed by` names each stage by its `@RC` name of [Stage ids](#stage-ids), and the runner ROM as `runner`. Every other section that names a marker follows this table and assigns no stage of its own.

Events that this table does not list belong to the stage that prints them. Its own repository describes them, and they may change with no change to this document. A reader outside that repository relies on the rows of this table and ignores every other event.

Where the keys or the values of an event differ by stage, the last column says so stage by stage.

| Event | Keys | Printed by | Meaning and values |
|---|---|---|---|
| `boot` | `midr soc base board_rev mem entry_mode` | `bios`, `bootagent`, `uos`, `maint`, `diag`, `pipos` | First marker of an image that a firmware entry or a handoff entered. `entry_mode` is the CPU mode at entry, by [State at entry](#state-at-entry): `svc` after a handoff, `svc` or `hyp` after a firmware entry, and `other` for any other mode. `bios`, `bootagent`, `maint` and `diag` add `version`, their own version. `uos` has `version entry_mode` only. It prints `midr soc base rev` in an event of its own, `board`. A ROM and a holotape print no `boot`. |
| `reset` | `rsts` | `pipos` | Why the board started, right after `boot`. `rsts` is the raw reset status of the chip, PM_RSTS, in hex. The meaning of each value is not specified yet. See [Why the device started](./PIPOS_ABI.md#why-the-device-started). |
| `handoff` | `trusted=0\|1` | `bootagent`, `uos`, `maint`, `diag` | Result of the trust rule. A first stage prints none. `maint` adds `flags`, the `boot_flags` it received, when `trusted=1`. `uos` always adds `prev flags`: the stage id and the `boot_flags` of the boot info, or `0` for both when `trusted=0`. |
| `mount` | `lba blocks` | `bios`, `bootagent`, `uos`, `maint`, `pipos` | The stage mounted its boot volume. For `bios` and `bootagent` that is the volume that holds the next image. `lba` is 0 for a card with no partition table. `bios` and `pipos` add `part`, the MBR slot 0 to 3 or `whole` for a card with no partition table. `uos` has `result`, then `lba`, or `why rc`, and no `blocks`. Its `result` is `ok`, `notree` for a volume with no `/UOS` folder, or `none`. |
| `card` | `rc`, then `sd`, `part` or `fs why` | `pipos` | The result of the card mount. `rc` is `ok`, `nocard`, `nopart` or `nomount`. |
| `load` | `path size crc addr name` | `bios`, `bootagent`, `pipos` | The stage loaded the next image, and the image passed every validation step. `size` is `file_size`, `crc` the header CRC, `addr` the load address, `name` the header name. Without `path`, the image was already in its slot and the stage only validated it. `bootagent` adds `subtype`, the subtype of the image. `pipos` prints it for the ROM, and no `load` for a holotape. |
| `fallback` | `path from to reason` | `bios` | The loader moves to the backup file `path`, the same as `to`. `from` is the primary file and `reason` the code it failed with. |
| `error` | `code path` | `bios`, `bootagent`, `maint`, `pipos`. Any image for `code=unsupported_board`. | A load or validation failed. The stage that tried it prints the line, since the image that failed never ran. `code` uses the names from [IMAGE_FORMAT.md](./IMAGE_FORMAT.md), or `io` when the card or the mount failed. `path` names the file the attempt was for. Other failures use their own `code`, such as `mmu`, with no `path`. `bootagent` adds `name`, the entry name, to a load error. When no volume mounts at its start, it prints `code=io path=/ROBCO/BOOT.CFG` with `what`, `sd` or `fat`, and `rc`. `bios` adds `what` to `code=io`: the self-test probe that failed, or `fat`. After a failed memory or timer probe it prints `code` alone. `maint` prints `code=io` with `what` and `rc` and no `path` when its card does not mount, and goes on. `pipos` also prints `code=umode rc`, with no `path`, when it cannot start a ROM or a holotape that it loaded. A holotape that fails to load gets `holo_error`, not `error`. On an unsupported board `robco_start()` of any image prints `code=unsupported_board midr` instead and halts. |
| `jump` | `entry` | `bios`, `bootagent`, `pipos` | The stage enters the next image at `entry`. For `bios` and `bootagent` it is a handoff, and their last line. `bootagent` adds `name`, the header name of that image. For `pipos` it is the launch of the ROM, and more lines of `pipos` follow. |
| `ready` | | `bootagent`, `uos`, `maint`, `diag`, `pipos` | The stage reached its main screen or prompt. `bootagent`, `maint` and `diag` print it with no key. `bootagent` prints it when the menu shows. `uos` has `screen card rtc banner`. `uos` prints one `ready` per boot, when the banner ends. `screen` is `login` when the login screen takes over, which needs a usable user database. Else it is `first`, and no login line follows. With `screen=login` the login is on the display when the banner is on top. When another screen covers the banner, the login takes over only once that screen closes. The nightly run waits for `screen=login`. `card` is `ok`, `none`, `notree`, `gone` or `unknown`. With `screen=first`, `rtc` is `1` when UOS could read the clock as the banner ended. With `screen=login`, `rtc` is `1` when a clock chip was detected at boot. `banner` is the ticks since the banner started. `pipos` prints it when the kernel reaches its main loop, and adds `rom`: `0` when the ROM did not load, else `1`. With `rom=1` the launch of the ROM is over. |
| `shell` | `reason` | `bios` | Stage entered its emergency shell. `reason` is the `code` of the error that caused it, or why the shell was asked for. A first stage adds `available`: `1` when the shell opens, `0` when it cannot run. See [First-stage emergency shell](#first-stage-emergency-shell). `examples/chain1` of RobCo-Core prints it too. |
| `halt` | | `uos`, `pipos` | The stage stops on purpose. `pipos` prints it as its last line, when the `power` call of the ROM asked or when the power button was held down. For the button it prints `control what=halt` right before it. One exception: when the power button is still down at `power_restart_ms`, `reboot source=hold` follows `halt`, see [A long hold of the power button](./PIPOS_ABI.md#a-long-hold-of-the-power-button). `uos` prints `idle` after it. The chain examples of RobCo-Core print it too. |
| `exception` | `type pc lr spsr dfsr dfar` | `bios`, `bootagent`, `uos`, `maint`, `diag`, `pipos`. Any other image that links RobCo-Core, under its own name. | CPU exception that the stage's own handler took. Right after a handoff that can be a fault of the entered image, by the rule `No return` of [Whose line a marker is](#whose-line-a-marker-is). `type` is `undef`, `svc`, `prefetch_abort`, `data_abort`, `irq`, `fiq` or `reset`. The stage halts after it. `uos` prints `panic` in its place for an undefined instruction and an abort, once its own handler is set. A fault of a ROM or a holotape is no `exception`: `pipos` prints `rom_kill` or `holo_kill`. |
| `panic` | `msg` | `pipos`, `uos` | Fatal software error. `msg` uses `_` for spaces. `uos` has `kind` and `reason` in place of `msg`, and `pc lr cpsr fsr far` between them after a CPU exception. |
| `rom` | `rc name version size crc` | `pipos` | The result of the load of the ROM. Pip-OS prints it after `load`, or after `error` when the load failed, and before `jump`. `rc` is `ok` or a code from [IMAGE_FORMAT.md](./IMAGE_FORMAT.md), `io` when the card or the mount failed. `name` is the header name, `version` the image version, `size` the `file_size` and `crc` the header CRC. When the load failed, `name` and `version` are `-`. |
| `rom_exit` | `status` | `pipos` | The ROM returned or called `exit`. `status` is its exit status, 0 to 255. |
| `rom_kill` | `reason pc` | `pipos` | Pip-OS killed the ROM after a fault. `reason` is `undef`, `prefetch_abort` or `data_abort` for a fault, `thumb_svc` for a system call made in Thumb state, or `killed` when Pip-OS stopped the ROM for another reason. `pc` is the address of the instruction. With `killed` it adds `code` before `pc`. A data abort adds `dfar dfsr` after `pc`, and a prefetch abort `ifar ifsr`. |
| `holo_start` | `name` | `pipos` | Pip-OS enters a holotape: the launch starts. `name` is the file name that `holo_launch` took, with no folder. |
| `holo_error` | `code name` | `pipos` | A holotape failed to load, and no launch starts. `code` uses the names from [IMAGE_FORMAT.md](./IMAGE_FORMAT.md). |
| `holo_exit` | `status` | `pipos` | The holotape returned or called `exit`. `status` is its exit status, 0 to 255. |
| `holo_kill` | `reason pc` | `pipos` | Pip-OS killed a holotape. `reason` and `pc` work as in `rom_kill`. `reason` is also `eject` when the slot card of a running tape was pulled. It is `mode` when the mode selector ended the tape, see [The mode selector and holotapes](./PIPOS_ABI.md#the-mode-selector-and-holotapes). Every `holo_kill` carries `pc`. For `eject` and `mode`, `pc` is the tape's program counter at the syscall where Pip-OS ended it, in the same format as for a fault. `reason` is `hang` when the tape made no progress for `hang_ms`, and `pc` is then where the tick found it. See [Hang recovery](./PIPOS_ABI.md#hang-recovery). |
| `hang` | `what ms` | `pipos` | The main context made no progress for `hang_ms`, and Pip-OS restarts the board. This is its last line, and no `reboot` follows. `what` is `rom`, `kernel` with no ROM running, or `tape` for a tape that did not end once told to. `ms` is the time since the last progress. The line is best effort: Pip-OS sends it with a sender that never waits on the serial port, so a port that takes no byte cuts it short or loses it. The restart happens in every case. See [Hang recovery](./PIPOS_ABI.md#hang-recovery). |
| `rescue` | `why` | `pipos` | Pip-OS shows its rescue screen. `why` is `control` when the push of the list knob was held at power-on, or `rom` when the ROM is missing or damaged. See [Rescue start](./PIPOS_ABI.md#rescue-start). |
| `run` | `tape key` | `runner` | The runner ROM is about to launch the tape `tape`. `key` is the key of this run. See [The key of a run](./SDK_PACKAGE.md#the-key-of-a-run). |
| `done` | `result rc key` | `runner` | The run is over. `result` says how, `rc` is what `holo_launch` returned and `key` repeats the key of `run`. With `result=config` it has `why` and no `key`. See [Runner markers](./SDK_PACKAGE.md#runner-markers). |
| `init` | `fb console tick hz` | `bios` | Return codes of the hardware set-up, and the tick rate |
| `input` | `serial mini script` | `bios`, `bootagent`, `uos`, `maint`, `diag`, `pipos` | Return codes of the input back ends. `bootagent`, `maint` and `diag` add `gpio` and keys of their own after it. `pipos` has `gpio serial mini script repeat`. `uos` has `serial script gpio`, and no `mini`. |
| `post` | `name result`, then probe keys | `bios` | One self-test probe. `result` is `ok`, `fail`, `absent` or `skipped`. A skipped probe has `after`, the probe that stopped the self test. See [First-stage self test](#first-stage-self-test). |
| `post_done` | `result ok fail absent skipped us` | `bios` | The self-test summary. `result` is `fail` when the self test stops the boot, else `ok`. The shell's `POST` command prints it with no `us`. |
| `config` | `result path`, then `applied clamped bad unknown`, or `why` | `bios`, `bootagent`, `uos`, `maint`, `pipos` | Reading `BOOT.CFG`. `result` is `ok`, `missing` or `bad`. With `bad`, `why` is `read`, with `rc`, or `syntax`, with `line`. `bootagent` has `result path`, then `entries ignored dup unknown bad clamped default_found nopath`, or `why`. Its `why` is also `empty`, for a file with no usable entry. `maint` reads the `[maint]` section, with the keys of [Maintenance image markers](#maintenance-image-markers). `uos` reads its own file and has no `path`: `result` is `ok`, `syntax`, `missing`, `skipped` when no card is in use, or `bad` with `why=read rc`. Its other keys are its own. `pipos` reads `/PIPBOY/PIPOS.CFG` and has `rc` in place of `result`: `rc key line` for each bad line, then one line with `rc path line` and the settings in use. |
| `settings` | `delay_ms beep scheme` | `bios` | The `[bios]` settings in use |
| `beep` | `state` | `bios` | The power-on beep. `state` is `played` or `failed`, with `rc`, `off`, or `skipped`, with `reason`, the result of the audio probe. |
| `key_window` | `ms` | `bios` | The key window starts |
| `shell_request` | `source` | `bios` | A key came in the key window, from `console`, `keyboard` or `maint`. A `kbd` line of the maintenance port counts as `keyboard`, since it goes through the keyboard's keymap. |
| `key_window_end` | `key` | `bios` | The key window ended. `key=1` when a key came. |
| `bootinfo` | `flags caps dev part_lba fdt_size` | `bios`, `bootagent` | The boot info as handed over, right before `jump`. `bootagent` has `flags caps dev part_lba path cmdline_len scheme cx cy`, and no `fdt_size`. |
| `idle` | | `bios`, `bootagent`, `uos` | The boot stopped and the stage waits in its idle loop. `uos` prints it after `halt` and after `panic`: it stopped, and only its maintenance port answers. |
| `reboot` | `source` | `bios`, `bootagent`, `uos`, `maint`, `diag`, `pipos` | The image restarts the board on purpose, and this is its last line. `bios` prints no `source`: its maintenance port or the shell's `REBOOT` asked. `pipos`: no `source` when the `power` call asked, `hold` when the power button stayed down past `power_restart_ms`, or `rescue` for the Restart row of its rescue screen. `bootagent`: `source` is `key` for the menu, `maint` for the maintenance port, or `screen` for the maintenance screen. `maint`: `tool` for the restart tool, or `maint` for the maintenance port. `diag`: `key` for the menu, or `maint` for the maintenance port. `uos`: `user` for its first screen, `shell` for a command, or `maint` for the maintenance port. |
| `shell_cmd` | `name rc` | `bios` | One shell line ended. `name` is the command in lower case, or `unknown`. `rc` is `0`, or a word that says why the command failed. |
| `diag` | `name result`, then test keys | `bios`, `diag` | One diagnostic ran. `result` is `ok`, `fail`, `absent` or `skipped`. |
| `diag_done` | `ok fail absent skipped` | `bios`, `diag` | The run of every diagnostic ended, with the count of each result |
| `video_pattern` | `width height` | `bios`, `diag` | The video diagnostic drew its test pattern. `diag` prints one per pattern and adds `name` before them. |
| `fault_hook` | `name` | `bios`, `diag` | Test builds only: the image carries a fault hook for tests. A shipped image never prints it. |
| `screen` | `fb console kept unknown scheme` | `bootagent`, `uos`, `maint`, `diag`. Every image for a dump. | The screen set-up. `kept=1` when the text of the previous stage stays on screen. `maint` and `diag` have `fb console path scheme cols rows`, with no `kept` and no `unknown`: `path` is `adopt` when the screen of the previous stage stays, else `init`. `uos` has `fb console scheme source`. The same name also starts a screen dump of any image, with other keys: `cols rows cx cy scheme`, then one line per row that starts with `\|`, then the event `screen_end`. `console_dump()` of RobCo-Core prints it when a test or a maintenance command asks. |
| `selfcheck` | `rc size` | `bios`, `bootagent`, `uos`, `maint`, `diag` | The result of `rimg_self_check()`. Information only. `uos` has no `size`. |
| `entries` | `count default timeout` | `bootagent` | The menu in use. `timeout` is `none` when the menu waits for a key. |
| `countdown` | `state`, then `seconds` | `bootagent`, `uos` | `bootagent`: `state=start` with `seconds` when the menu shows with a timeout above 0, `state=stopped` when a key stops it. `uos`: the countdown of `SET HALT` before a shutdown or a restart. It prints `state=start what s t`, where `what` is `shutdown` or `restart`, `s` the seconds left and `t` the tick. Then one line with `s` alone at each change. Then `state=end result t`, where `result` is `zero` when the count ran out, `skip` when a key ended it early, `cancel` when a key cancelled it, or `abort` when the job ended another way. |
| `select` | `index name` | `bootagent`, `maint`, `diag` | The selection moved in the menu of the stage. `index` counts from 1. |
| `choose` | `index name path via` | `bootagent` | An entry is to boot. `index` counts from 1. `via` is `key` or `timeout`, and a key sent through the maintenance port's `key` script command counts as `key`. The start action of the maintenance screen counts as `key` too. When that action uses the fixed path, `index` is `-1`, which no entry has. See [Start](#start). |
| `maint_req` | `result rc` | `bootagent`, `uos` | `bootagent`: the [maintenance request](#maintenance-request) check, once per boot in which the boot volume mounted. `result` is `none`, `found` or `clear_failed`. `rc` is `0`, or the file system code of the look that failed, with `none`, or of the delete that failed, with `clear_failed`. `uos`: a command wrote or cleared the request. It has `op result rc`: `op` is `write` or `clear`, `result` is `written`, `kept`, `removed`, `none` or `failed`, and `rc` is a word. |
| `maint_open` | `why` | `bootagent` | The maintenance screen opened. `why` is `key`, `button`, `port`, `flag` or `request`. A received `boot_flags` bit 1 opens the screen with `why=flag`. |
| `tool` | `name result`, then tool keys | `maint` | One tool ended. See [Maintenance image markers](#maintenance-image-markers). |
| `uaf` | | `uos` | A change of the UOS user file. `result` is `written` with `users`, the count, when UOS wrote the file. It is `refused` with `why user` when the change would leave no administrator. `why` is then `lastadmin`. |
| `login` | `user result`, or `state` | `uos` | Two forms. One line per login attempt, when it ended: `user result left steps ticks us maxstep_us`, where `result` is `ok` or `bad` and `left` is the count of tries left. One line per state of the login screen: `state`, which is `user`, `pass`, `hack` or `check`. `state=user` adds `given=yes` or `rc`, and `state=pass` adds `rc`. |
| `lockout` | `state`, then `s t why` | `uos` | Too many failed logins, or the hacking minigame, locked the terminal. `state=start s t why` when the lock starts, then one line with `s` alone each second, then `state=end t why`. `s` is the seconds left, `t` the tick and `why` is `login` or `hack`. |
| `cmd` | `state verb`, then `rc` | `uos` | A command, in two lines at least. `state` is `start` or `end`. `state=start verb src` when it starts, and `state=end verb rc sev files skipped failed steps maxticks` when it ended. Between them, `file op result` for each file it acted on, and `output verb` when its output went to a file. `output` is `written`, `kept`, `toobig` or `failed`. |
| `tui` | `menu sel` | `uos` | The menu screen changed |
| `hack` | | `uos` | A step of the hacking minigame. Its keys are not fixed yet. |
| `dev` | `name state` | `uos` | A device changed state |
| `wdog` | `result timeout_ms` | `uos`, `pipos` | The device watchdog. `result` is `on` or `off` when it starts, with `outputs`, the count of output devices it guards, and `rc`. `result=expired` means the loop stopped kicking it for `timeout_ms`, and the board restarts. `pipos` prints only `result=off timeout_ms=15999`, when the chip's watchdog behind `[watchdog] hardware` fails to start. Pip-OS then runs on without it, see [The hardware watchdog](./PIPOS_ABI.md#the-hardware-watchdog). |
| `holo` | | `uos`, `pipos` | `uos`: a holotape event. `pipos`: one line at boot with `count`, the number of holotapes in `/PIPBOY/HOLO`. |
| `keyboard` | `result rc attach` | `bios`, `bootagent`, `maint`, `diag`, `uos` | The stage started the matrix keyboard. `result` is `active` when the chip answered and took its registers, `absent` when nothing answered at `0x34`, `error` for any other failure, or `off` when a setting of the stage's own turned the keyboard off, with no transfer. `rc` is what `input_kbd_start()` returned and `attach` what the last `kbd_attach()` returned. See [Terminal keyboard](#terminal-keyboard). |

What a stage must emit. This table picks from `Printed by` and assigns nothing: every event of a row has that stage in `Printed by`. A stage emits each event of its row when the case of the event occurs. It may print the other events that `Printed by` gives it, and events that the table above does not list.

| Stage | Must emit |
|---|---|
| `bios` | `boot`, `init`, `input`, `post`, `post_done`, `mount`, `config`, `settings`, `beep`, `key_window`, `key_window_end`, `load`, `fallback`, `error`, `bootinfo`, `jump`, `shell`, `shell_cmd`, `diag`, `diag_done`, `idle` |
| `bootagent` | `boot`, `handoff`, `input`, `screen`, `selfcheck`, `mount`, `maint_req`, `maint_open`, `config`, `entries`, `ready` when the menu shows, `choose`, `load`, `error`, `bootinfo`, `jump`, `idle` |
| `uos`, `diag` | `boot`, `handoff`, `ready` |
| `maint` | `boot`, `handoff`, `config`, `ready`, `tool` |
| `pipos` | `boot`, `load`, `error`, `rom`, `jump` for the ROM, `rom_exit`, `rom_kill`, `ready`, `holo_start`, `holo_error`, `holo_exit`, `holo_kill` |
| `runner` | `run`, `done` |

Each stage of this table but `runner` also emits `exception` for a CPU exception that its handler takes, with the one case of the `exception` row: `uos` prints `panic` in its place once its own handler is set. `pipos` and `uos` emit `panic`. No other stage has a panic path. `runner` and `deitrix` are ROMs: they print no `exception`, and Pip-OS reports their faults with `rom_kill`.

A ROM and a holotape run in USR mode and print through the `log` syscall. They print no `boot` marker: a launch entered them, and an image in USR mode cannot read the values of one. Deitrix prints no marker today. Its lines are plain text that starts with `deitrix: `, and the name `deitrix` of [Stage ids](#stage-ids) stays reserved for it. A reader that waits for the ROM waits for the line `deitrix: ready`, which Deitrix prints once its first screen shows. A holotape can print the same text, as it can print any marker.

The text of a marker does not prove who printed it. On Pip-OS every ROM and every holotape prints through `log` on the same PL011 as the kernel, and `log` passes a line feed and `@`. So a holotape can print a line in the form of any marker, with any stage name. A reader that draws a conclusion a holotape must not be able to fake needs more than the text. [Who may print a line](./SDK_PACKAGE.md#who-may-print-a-line) lists what a tool may conclude from each line, and [The key of a run](./SDK_PACKAGE.md#the-key-of-a-run) is how the runner ROM marks its own.

The keys of the rows from `init` to `fault_hook` are a draft. So are the rows that `uos` alone prints, as [Third-stage markers](#third-stage-markers) says. [Console input a tool may rely on](#console-input-a-tool-may-rely-on) fixes a few of them: `ms` of `key_window`, `source` of `shell_request`, `key` of `key_window_end`, `reason` of `shell`, `name` and `rc` of `shell_cmd`, and of `login` the keys `state` and `rc` with `state=user` and `state=pass`, and `user` with `result=bad`.

`key_window` is always followed by `key_window_end`, also with `delay_ms = 0`. `shell_request` comes between them when a key came. `post` comes once per probe, in probe order, on every path, and `post_done` follows the last one.

### First-stage error codes

Besides the loader codes from [IMAGE_FORMAT.md](./IMAGE_FORMAT.md) and `io`, RETROS-BIOS uses two `error` codes of its own, with no `path`:

| `code=` | Screen | Cause |
|---|---|---|
| `memtest` | `E16` | The memory test found a fault |
| `timer` | `E17` | The system timer does not advance |

### First-stage self test

RETROS-BIOS runs nine probes in this order. This order is a draft.

| Probe | Passes when | `absent` when | Stops the boot |
|---|---|---|---|
| `memory` | The memory test of 256 KiB at `0x00400000` finds no fault | Never | Yes. Only the `timer` probe still runs. |
| `video` | The framebuffer and the console start | Never | No |
| `timer` | The system timer changes within a million reads | Never | Yes, and no later probe runs |
| `sd` | `sd_init()` succeeds and block 0 reads | No card answers | Yes, also when absent |
| `fat` | A volume mounts by the [boot volume](#boot-volume) rule | The `sd` probe did not pass | Yes, also when absent |
| `rng` | The hardware RNG gives a value | No peripheral base | No |
| `rtc` | A DS1307 or DS3231 answers and its time reads | No chip answers | No |
| `audio` | `audio_init()` returns 0 | `audio_init()` returns `AUDIO_ERR_NO_PWM` or `AUDIO_ERR_PIN` | No |
| `keyboard` | The keypad scanner answers at `0x34` and takes its registers. The probe starts the keyboard. | Nothing answers at `0x34` | No |

Memory runs first because everything after it needs memory. Video runs before the timer because the framebuffer and the mailbox do not wait on the timer. The timer runs before every probe that waits on it. After a stopped timer, every later probe is `skipped` with `after=timer`. After a failed memory test, every later probe but `timer` is `skipped` with `after=memory`. The timer probe still runs, because the shell may open after a failed memory test and the shell waits on the timer. After a failed memory test the `keyboard` probe is skipped like the others, and the stage starts the keyboard itself before it opens the shell. A later run of the self test from the shell reports the keyboard's state and does not start it again. A failed memory test gives `code=memtest`, a stopped timer `code=timer`, and a failed `sd` or `fat` probe `code=io` with `what=sd` or `what=fat`.

## Failure behaviour

| Stage | Failure | Action |
|---|---|---|
| RETROS-BIOS | `MFBOOT.SYS` fails any step | `ev=error`, `ev=fallback`, then try `MFBOOT.BAK` |
| RETROS-BIOS | `MFBOOT.BAK` also fails | `ev=error`, then the emergency shell |
| RETROS-BIOS | SD card or FAT mount fails | `ev=error code=io`, then the emergency shell |
| RETROS-BIOS | The memory test fails and the timer passed | `ev=error code=memtest`, a warning, then the emergency shell |
| RETROS-BIOS | The timer does not advance | `ev=error code=timer` or `code=memtest`, then the halted state |
| MFBootAgent | The chosen entry fails | `ev=error`. Shows the error under the menu and stays in the menu. The countdown does not start again. |
| MFBootAgent | `BOOT.CFG` missing, bad or with no usable entry | Menu with the default entry only |
| MFBootAgent | No card answers or no volume mounts | `ev=error code=io` with `what=sd` or `what=fat`, `BOOT HALTED` on screen, then `ev=idle`. The maintenance port keeps answering. |
| MFBootAgent | `/ROBCO/MAINT.REQ` exists and its delete fails | `ev=maint_req result=clear_failed`. Opens the maintenance screen once with a notice. See [Maintenance request](#maintenance-request). |
| Maintenance image | A tool fails | `ev=tool` with the result. The tool shows the error, writes nothing more and returns to the menu. |
| Maintenance image | Boot info not trusted | Cold-boots, starts its own screen and runs |
| UOS | Boot info not trusted | Cold-boots and runs |
| Pip-OS | `ROM1.ROM` fails any step | `ev=error`, then `ev=ready rom=0`. Pip-OS runs no ROM and stays in its main loop. It has no emergency shell. It shows the [rescue screen](./PIPOS_ABI.md#rescue-start): `ev=rescue why=rom` comes before `ev=ready rom=0`, and the screen offers a restart. |
| Pip-OS | The ROM, a holotape or Pip-OS itself makes no progress | See [Hang recovery](./PIPOS_ABI.md#hang-recovery). A holotape ends with `ev=holo_kill reason=hang`. Else `ev=hang`, then a restart. |
| Pip-OS | A holotape fails any step | `ev=holo_error`. `holo_launch` returns an error to the ROM. |
| Pip-OS | The ROM crashes | `ev=rom_kill`. Pip-OS shows the fault on screen and stops running the ROM, then `ev=ready rom=1`. |
| Pip-OS | A holotape crashes | `ev=holo_kill`. Control returns to the ROM. |
| Any | CPU exception in a stage | `ev=exception`, then halt. UOS prints `ev=panic` for an undefined instruction and an abort. |

After any of these stops RETROS-BIOS never jumps and never reboots by itself, so there is no reboot loop. [First-stage emergency shell](#first-stage-emergency-shell) says what it does instead.

A stage that has an emergency shell provides its own. Today only RETROS-BIOS has one. RobCo-Core has none: `loader_load_fallback()` returns the result and prints nothing, and the stage decides what to print and where to go. `examples/chain1`, built with `CHAIN1_SD`, follows the RETROS-BIOS rows above for its markers. Where RETROS-BIOS would enter its shell, it prints `ev=shell` with the reason, then `ev=halt`, and halts.

## Terminal keyboard

This section is a draft.

RETROS-BIOS, MFBootAgent, the maintenance image, the diagnostics image and UOS can each read the terminal's matrix keyboard. Each stage starts it itself: `i2c_init(100000)`, then `input_kbd_start()` with `kbd_terminal`. See [the input backend](../guide/api/kbd.md#the-input-backend).

A stage assumes nothing from the stage before, because every stage also boots alone:

| Thing | What the stage before may have left | What a stage does |
|---|---|---|
| The I2C bus | Off, or on at any rate | Calls `i2c_init()` itself. The call can run again. |
| The chip's registers | As after power-on, or set up | The attach writes its whole plan and reads it back |
| The FIFO and the flags | Keys typed while an image loaded | The attach empties the FIFO and clears the flags. Those keys are dropped. |
| A key still held | The chip knows it as down | The guard drops every chip event of the first 100 ms after the attach. The key's release then matches no press. |
| The caps lock | On or off, with the lamp to match | Starts with the lock off. The attach puts the lamp out. |
| Shift, Ctrl and the layer key | Held or not | Start as not held. A held one counts again from its next press. |

So a key held across a handoff types nothing into the next stage.

- The boot info carries nothing about the keyboard. Its format does not change.
- `BOOT.CFG` has no key for the keyboard, in no section. RETROS-BIOS, MFBootAgent, the maintenance image and the diagnostics image always look for the chip. A chip that does not answer never stops a boot. It costs one transfer that nobody answers.
- In those four images a held character key types one character. Named keys repeat after 500 ms, then every 150 ms.
- A stage that starts the keyboard prints `keyboard` once, when the start ran.
- The arrows are the layer key with I, J, K and L. `RETURN` is SELECT. `ESC` and `BACK` are BACK. See [the terminal's layout](../guide/api/kbd.md#the-terminals-layout).

## First-stage emergency shell

RETROS-BIOS has an emergency shell on the PL011 and on the screen console. This section fixes when it opens, its markers and the maintenance port. The command set, such as `HELP`, `INFO`, `POST`, `DIR`, `BOOT`, `CONTINUE`, `DIAG` and `REBOOT`, is the BIOS's own business: see the RETROS-BIOS user manual. The one exception is `CONTINUE` after a key in the key window, which [Console input a tool may rely on](#console-input-a-tool-may-rely-on) fixes. This section is a draft.

### When it opens

| Cause | `shell reason=` | Result |
|---|---|---|
| A key in the key window, on the console, the keyboard or the maintenance port | `key` | The shell opens. The boot waits in it. |
| `shell` on the maintenance port before the key window ends | `maint` | The shell opens at the end of the window, also with `delay_ms = 0` |
| A load error, or `code=io` from the `sd` or `fat` probe | The error `code` | The shell opens under the error lines |
| A failed memory test with a timer that passed | `memtest` | The stage shows a warning that results may be wrong, then opens the shell |
| A stopped timer | `timer` | No shell. The halted state. |
| A failed memory test and a stopped timer | `memtest` | No shell. The halted state. |

The shell needs the system timer: input waits, the SD card, the audio and most diagnostics wait on it. So the shell opens only when the `timer` probe passed. The marker carries `available=1` when the shell opens and `available=0` when it cannot.

In the halted state the stage shows the first error and `BOOT HALTED`, prints `shell available=0` and then `idle`, and waits. Its idle loop polls the maintenance port without waiting on the timer. The `reboot` command restarts the board through the watchdog.

### Leaving it

- `CONTINUE` goes on with the normal boot. It works only when a key or the maintenance port opened the shell. After a boot error there is nothing to continue, and it is refused.
- `CONTINUE` follows the rule of the power-on boot. When the last self test had a fatal result, a failed `memory`, `timer`, `sd` or `fat` probe, `CONTINUE` is refused and the shell stays open. This also holds after a `POST` run from the shell.
- `BOOT` loads and starts the second stage. It is the operator's choice, so it stays allowed after a fatal self test and after a boot error. After a failed memory test it shows the warning first. It uses the same load and handoff steps and markers as the boot. `BOOT` with a path loads only that file, so no `fallback` comes.
- `REBOOT` restarts the board through the watchdog.

A `POST` run from the shell applies the same rule as the boot. A stopped timer closes the shell and enters the halted state. A failed memory test with a timer that passed shows the warning, and the shell stays open.

### Shell markers

- The shell prints `shell` once, when it opens.
- Every line that is not blank ends with one `shell_cmd`. A `BOOT` that starts a second stage ends with `jump` instead. `REBOOT` prints its `shell_cmd`, then `reboot`.
- Markers a command prints, such as `post`, `diag`, `error` or `load`, come before its `shell_cmd`.
- `rc` in `shell_cmd` is `0`, or one of `usage`, `unknown`, `nofile`, `isdir`, `notdir`, `novol`, `io`, `outside`, `device`, `abort`, `refused`, `fail`, or the load error code for `BOOT`, or the self test error code for a refused `CONTINUE`.
- The diagnostics print one `diag` per test. `name` is `mem`, `sd`, `video`, `audio`, `timer`, `rng`, `rtc` or `input`. A run of every test ends with `diag_done`. The other keys of each test are the BIOS's own.

### Maintenance port

The maintenance port answers in every phase, also in the halted state. In QEMU it is the mini UART on the second serial port. On hardware the mini UART reaches no pin. Each line gets `ok` or `err <reason>`. The library's built-in script commands, such as `key` and `char`, work too.

| Command | Effect |
|---|---|
| `state` | One line: `phase=<init\|post\|keys\|load\|halted\|shell> error=<code\|none> shell_requested=<0\|1> post=<ok\|fail>` |
| `dump` | The screen text. `err no screen` without a framebuffer. |
| `shell` | Asks for the shell at the end of the key window. Refused when the shell is open, past the key window, and in the halted state. |
| `paging on`, `paging off` | Turns the shell's pager on or off. It is on at boot. Tests turn it off. |
| `reboot` | Prints `reboot` and restarts the board through the watchdog |

The shell reads its lines from the PL011 console and from the matrix keyboard. A `key` or `char` line of the maintenance port types nothing into it. A `kbd` line does. A script still drives it by writing the command line to the console.

## Second stage

MFBootAgent is the second stage of the terminal chain. This section fixes what it does besides the menu.

### Screen

MFBootAgent keeps the screen of the previous stage, as [Boot info](#boot-info) states. It passes the inherited fields to `fb_adopt()`, through `bootinfo_fb_info()`, and to `console_adopt()`. It does not call `fb_init()` first. It calls `fb_init()` and `console_init()` only when the block is not trusted, has caps bit 0 clear, or either adopt call fails. The `screen` marker reports `kept=1` when both adopt calls succeed.

### Boot volume markers

MFBootAgent passes `/ROBCO/BOOT.CFG` and `/ROBCO/UOS.SYS` to `fs_mount_boot()`. The first volume that holds either file is the boot volume. It does not use `boot_part_lba` from the boot info to choose: every stage applies the [boot volume](#boot-volume) rule itself.

### Loading an entry

MFBootAgent loads the chosen entry into the slot at `0x00400000` and expects magic `BOOT` with ABI major 1. It loads only operating images: subtype 0 UOS, 2 maintenance or 3 diagnostics.

MFBootAgent checks the subtype itself. It runs this check at step 4, the bounds step of [IMAGE_FORMAT.md](./IMAGE_FORMAT.md), after the header checks of steps 1 to 3 and before the ABI and CRC steps. It trusts nothing else in the image before this check passes. Any subtype other than 0, 2 or 3 fails with `code=bounds`, a boot agent included. The code is `bounds` because the image is not allowed in this slot. The screen says it is not an operating image.

The library's `loader_load()` does not make this check for the caller. With a caller slot it checks only that the subtype has some slot, then checks the bounds against the caller's slot. So a `BOOT` image with subtype 4 to 7, linked at `0x00400000`, passes `loader_load()`. A second stage that only calls `loader_load()` does not meet this rule.

A failed load prints `error` and shows the error under the menu. The menu stays, so the user can pick another entry or reboot. The stage never jumps to an image that failed a step and never reboots by itself.

### Boot info

Before the jump MFBootAgent unmounts the volume and calls `bootinfo_build()` with stage id 2. Then it writes:

| Field | Value |
|---|---|
| `boot_dev` | 1, SD on EMMC |
| `boot_part_lba` | First block of its boot volume |
| `boot_path` | `path` of the chosen entry |
| `cmdline` | `cmdline` of the chosen entry, or empty |
| `boot_flags` | Bit 0 cleared, since it loaded no fallback file. Bit 1 set when any of these holds this boot, clear otherwise: a [maintenance request](#maintenance-request) was found, the maintenance screen was opened, or the image it starts is a maintenance image, subtype 2. So `MAINT.SYS` always receives bit 1, whatever road started it. Bit 3 set when a request was found this boot, clear otherwise. The agent sets or clears bits 1 and 3 whatever it received. The other bits stay as received. |

It then calls `bootinfo_seal()` and jumps with r2 set to the firmware blob copy, or 0 when there is none.

## Maintenance request

A maintenance request asks the next boot to open the maintenance screen of MFBootAgent. It survives a reset because it is a file on the card. UOS writes it for its command `SET HALT RESTART /MAINTENANCE`.

### The file

- The request is the file `/ROBCO/MAINT.REQ` on the boot volume. Its presence is the request. Only a regular file counts. A folder of that name is no request, and the agent leaves it alone.
- Its content is one optional line of at most 63 printable ASCII bytes, 0x20 to 0x7E, for a person to read, such as who asked. A line may end with CR, LF or CRLF.
- A reader ignores a longer content or a byte outside that range, and still honours the file. An empty file is a valid request.
- Nothing else carries a request. No register, no boot info field and no command line does.

### Writer

Any operating image may write the request. The writer:

1. Leaves `/ROBCO/MAINT.REQ` as it is when it exists.
2. Otherwise creates it with `fs_open()`, writes the line, if any, with `fs_write()`, and calls `fs_sync()`.
3. Restarts the terminal through the watchdog.

The writer does not use `fs_write_file_atomic()`. That call can leave the complete file under a `~` or `#` work name after a power cut, and the reader checks the plain name only. The presence of the file is the request and its content is only a note, so a torn write is still a valid request. A power cut during the create leaves no file, and the person asks again, or a file, and the agent honours it.

UOS writes the request this way. Who may ask is UOS's own rule: its command `SET HALT RESTART /MAINTENANCE` needs the `OPER` privilege. See the UOS command reference.

### Reader

MFBootAgent reads the request once per boot. RETROS-BIOS never looks at it. The agent:

1. Mounts the boot volume, by the rule in [Boot volume markers](#boot-volume-markers). When nothing mounts, it halts as the [failure table](#failure-behaviour) states and prints no `maint_req`.
2. Right after the mount, before it reads `BOOT.CFG`, before the menu shows and before the countdown starts, looks for `/ROBCO/MAINT.REQ` by its plain name, with `fs_stat()`. It runs no recovery of work names. With no file, or with a folder of that name, it prints `maint_req result=none rc=0` and goes on as before. When the look fails with any other code, it cannot tell whether a request is there. It then prints `maint_req result=none rc=<code>`, with the code `fs_stat()` returned, and goes on as with no file: it reads nothing, deletes nothing, opens no screen and sets no bit for a request. A request that could not be seen is not honoured, and the marker says why.
3. Reads the line, if any, and keeps it for the screen. A read that fails, also for a file that is too long to read, shows no line. The file is still a request, and the next step still deletes it.
4. Deletes the file with `fs_unlink()`. Delete first makes the request one-shot: a fault later cannot make the terminal start in maintenance for ever.
5. Prints `maint_req result=found rc=0` when the delete worked, or `maint_req result=clear_failed rc=<code>` when it failed.
6. Sets `boot_flags` bits 1 and 3 for the next image. They say what was asked, not what was started: they stay set whatever entry the person picks. An image other than the maintenance image ignores them. Without a request, bit 1 is still set when the maintenance screen opens or a maintenance image starts, as [Boot info](#boot-info) states. Bit 3 is then clear.
7. Shows the menu with no countdown, then opens the maintenance screen and prints `maint_open why=request`. The screen shows the request line, if any. No image boots without a key.

The agent can delete this one file. It mounts the boot volume with write support, and it writes nothing else on the card.

A request and a held BACK button together count as a request: the marker says `why=request`.

### Buttons held when a screen opens at start

A person may still hold a button, or have pressed and released one, when a screen opens by itself at the start. That press was not meant for the screen. So such a screen does not act on it. The rule holds for the agent's maintenance screen when it opens with `why=request` or `why=flag`, and for the menu of the maintenance image, through its whole run. It covers the six GPIO buttons alike, and not BACK alone.

| Event | What the screen does |
|---|---|
| A button event that was already in the input queue when the screen opened: a press, a repeat or a release | Drops it |
| A repeat or the release of a button that was down when the screen opened | Drops it. The release ends the hold. |
| The first press of that button after its release | Acts on it |
| A new press of a held button whose release never came, since a full queue can lose one | Acts on it |
| A button that was not down and not queued | Acts on it |
| A key from the console or from the maintenance port | Always acts on it. Nobody holds those by accident. |

The screen judges each event as it takes it and drains nothing in one go. A maintenance screen that a person opens, with `why=key`, `why=button` or `why=port`, does not apply the rule: there the press is the request. The normal menu does not apply it either. A BACK held at power-on with no request opens the screen with `why=button`.

### Failure cases

| Case | Marker | What the person sees |
|---|---|---|
| No file, or a folder named `MAINT.REQ` | `maint_req result=none rc=0` | The normal menu and countdown |
| The look for the file fails with another code, such as an I/O error | `maint_req result=none rc=<code>` | The normal menu and countdown. The request, if there is one, stays on the card for a later start. |
| No volume mounts | `error code=io`, `idle`. No `maint_req`. | `BOOT HALTED` |
| An empty file, or a content that is too long or not printable | `maint_req result=found rc=0`, `maint_open why=request` | The maintenance screen, with no request line |
| The delete fails, for a locked or read-only card or an I/O error | `maint_req result=clear_failed rc=<code>`, `maint_open why=request` | The maintenance screen, with a notice that the request could not be cleared and comes back at each start until the file is removed |
| The person closes the screen and picks an entry | `choose`, `load`, `jump` as usual | The chosen image starts. Bits 1 and 3 are set in its boot info. |
| The person starts the maintenance image and the file is missing or bad | `choose`, then `error` with the load code and `name` | The load error under the menu, as for any entry |

The agent never loops on its own. Honouring a request means opening the maintenance screen, where a person decides. With a delete that keeps failing, every start opens the screen again with the notice.

```mermaid
sequenceDiagram
    participant U as UOS
    participant C as SD card
    participant B as RETROS-BIOS
    participant A as MFBootAgent
    U->>C: Create /ROBCO/MAINT.REQ, sync
    U->>U: Restart through the watchdog
    B->>C: Load /ROBCO/MFBOOT.SYS
    B->>A: Jump
    A->>C: Mount the boot volume
    A->>C: Read /ROBCO/MAINT.REQ
    A->>C: Delete /ROBCO/MAINT.REQ
    A->>A: maint_req result=found, set boot_flags bits 1 and 3
    A->>A: Open the maintenance screen, maint_open why=request
```

### Compatibility

- An agent that predates the request ignores the file. The file then stays on the card, harmless, until a newer agent or a person removes it.
- An operating image that predates bit 3 ignores it.
- `boot_flags` bit 1 keeps its meaning.

## Maintenance image

`/ROBCO/MAINT.SYS` is the tool a person at the terminal uses when UOS cannot be used. It is an operating image: magic `BOOT`, subtype 2, loaded into the OS slot at `0x00400000`. It is built in the MFBootAgent repository, like `DIAG.SYS`. Its stage id is 4 and its marker name `maint`.

### Authority

The image needs no login. Physical presence at the terminal, with its card, is the authority, as for the BIOS shell. Anyone who can hold a button at power-on reaches this image. So the one tool that changes accounts, restore users, is off unless `BOOT.CFG` turns it on with `[maint] restore_users = on`. A terminal on show must not hand its accounts to a passer-by. A person who can edit `BOOT.CFG` on a computer already holds the card, so the setting gives away nothing new.

### Start

- The boot entry `MAINT` starts it from the menu. The agent sets `boot_flags` bit 1 whenever it starts a maintenance image, from the menu, the maintenance screen or the maintenance port. So this image receives bit 1 whenever the agent started it and it trusts the boot info. Booted alone, it gets no boot info and no bit. Bit 3 is set only when a request file was found this boot. The agent's maintenance screen offers it with any `BOOT.CFG`: it uses the `MAINT` entry when `BOOT.CFG` has one, and `/ROBCO/MAINT.SYS` when it has none, the fallback menu included. A damaged `BOOT.CFG` is a case where a person needs this image. A missing or bad file is the usual load failure.
- The screen finds the `MAINT` entry by its name, compared without case by the ASCII letters, as every entry name of `BOOT.CFG` is: `maint` and `Maint` match. It takes the first such entry among the entries of the menu. An entry that the config rules dropped, as `bad` or as a `dup`, is in no menu and is not found. The whole entry is used: its name as written, its path and its command line.
- The screen's start action prints `choose` like a key on the menu, with `via=key`. With a `MAINT` entry, `index` and `name` are those of the entry. With the fixed path the line is exactly `choose index=-1 name=MAINT path=/ROBCO/MAINT.SYS via=key`, and the command line is empty. `-1` is an index that no entry can have, so a reader can tell the fixed path from an entry.
- From the menu the name plays no part. Any entry whose image has subtype 2 is a maintenance image and gets bit 1.
- It applies the [trust rule](#trust-rule). With a trusted block it adopts the agent's screen, as `DIAG.SYS` does. Alone, or with a block it does not trust, it starts its own screen.
- It mounts the boot volume, reads the `[maint]` section of `BOOT.CFG`, then shows its menu and prints `ready`. A boot volume that does not mount does not halt the image: the menu shows, and each tool that needs the card reports it.
- It is driven by the console keys, the six buttons, the matrix keyboard and the maintenance port, with a menu like `DIAG.SYS`. It applies the rule of [Buttons held when a screen opens at start](#buttons-held-when-a-screen-opens-at-start) from the moment its menu shows.
- It may show whether it was started by a request, from bits 1 and 3 of a trusted block. It acts on neither bit.

### Tools

Version 1 has these tools and no other.

| Tool | Reads | Writes |
|---|---|---|
| Check card | Every folder and every file of the boot volume, each file whole | Nothing. Reports each error with its path, and the free space. |
| Check images | Every file of `/ROBCO` whose name ends in `.SYS`, `.BAK` or `.IMG`, in any case, validated with the steps of [IMAGE_FORMAT.md](./IMAGE_FORMAT.md) | Nothing. Shows the result per file. |
| View file | One text file, shown in a pager. It offers the files of [The files view file offers](#the-files-view-file-offers). It does not parse them. | Nothing |
| Set clock | The real-time clock that the library's [RTC driver](../guide/api/buses.md#real-time-clock-and-software-clock-rtch) found | The time on the clock, in UTC. With no clock, the tool says so. |
| Restore users | `/UOS/SYSUAF.DEF` | `/UOS/SYSUAF.DAT`. Off unless `[maint] restore_users = on`. |
| Restart | Nothing | Nothing. Restarts the terminal through the watchdog. |

Restore users is the way back in when every password is lost. It copies bytes and knows nothing of the format. It:

1. Reads the setting again. When `BOOT.CFG` reads and `restore_users` is not `on`, or when there is no `BOOT.CFG`, it shows that the setting disables it and does nothing: `result=off`. When `BOOT.CFG` is there and cannot be read, or holds a bad line, it cannot tell and does nothing: `result=fail why=config`. It never treats a file it could not read as a setting.
2. Checks that `/UOS/SYSUAF.DEF` is a regular file, is not empty and holds at most 1 MiB. A missing file is `result=absent`. An empty one, a larger one and one that cannot be looked at are `result=fail`. It says so and changes nothing.
3. Asks a question that names both files and takes an explicit yes. ENTER, SELECT, `y` and `Y` are yes. Any other key press is no, `result=refused`. A release and a repeat are no answer.
4. Writes a temporary file, then renames it over `/UOS/SYSUAF.DAT`, with `fs_write_file_atomic()`. A power cut leaves the old or the new file whole. The image runs no recovery itself beyond what `fs_write_file_atomic()` does. After an interrupted restore, UOS's read of `/UOS/SYSUAF.DAT` recovers the file, because UOS reads its system files through the library's `fs_atomic_recover()`.

#### The files view file offers

| Order | Name shown | Path | Offered |
|---|---|---|---|
| 1 | `BOOT.CFG` | `/ROBCO/BOOT.CFG` | Always, also when the file is missing |
| 2 | `UOS.CFG` | `/UOS/UOS.CFG` | Always |
| 3 | `DEVICES.CFG` | `/UOS/DEVICES.CFG` | Always |
| 4 and on | `<user>/TERMINAL.CFG` | `/UOS/HOME/<user>/TERMINAL.CFG` | One per user folder that holds the file, in the order the folder lists them |

`TERMINAL.CFG` is a file of each user, so the tool lists the folders of `/UOS/HOME`:

| Rule | Detail |
|---|---|
| A user folder | An entry of `/UOS/HOME` that is a folder, whose name does not start with `.`, that has no hidden and no system attribute, and that is no work name of `fs_write_file_atomic()` |
| The limit | The first 16 user folders. A 17th is not listed, and the screen says that the list is cut. |
| A user without the file, or with a folder of that name | Not offered |
| A user whose file cannot be looked at, for any reason but a missing file | Offered, and the tool fails: the tool could not tell |
| A path longer than the library's path limit | Not offered |
| No `/UOS/HOME` | The three fixed files, with a note |
| A `/UOS/HOME` that does not read | The three fixed files and what was read, with the error. The tool fails whatever the person viewed. |

The tool reads at most 16,384 bytes of a file and says when it cut one. It shows a byte outside `0x20` to `0x7E` as a dot.

### Writes

- Every tool that writes says what it will write before it does, and writes nothing without a yes.
- Check card, check images and view file never write. A write guard in front of the card counts and refuses any write while they run, as in `DIAG.SYS`. A count above 0 fails the tool.

### Maintenance image markers

[Events](#events) says which events the image prints and with which keys. Every line of the image carries `stage=maint`. This section gives the order of its lines and the keys of its `config` and its `tool`.

The image prints `boot`, `handoff`, `config` and `ready` in this order, then one `tool` per tool result. `config` comes before `ready`, as in the second stage. Between them it may print the other events that [Events](#events) gives it, such as `screen`, `input`, `selfcheck` and `mount`.

| Event | Keys | Meaning |
|---|---|---|
| `config` | `result path`, then `why` for a failure, then `restore_users`, then `bad unknown` | Reading `[maint]`. `result` is `ok`, `missing` or `bad`. `restore_users` is `on` or `off`, and is always there: `off` with `missing` and with `bad`. `why` is `read` with `rc`, or `syntax` with `line`. |
| `tool` | `name result`, then tool keys | One tool ended. `name` is `check_card`, `check_images`, `view_file`, `set_clock`, `restore_users` or `restart`. `result` is a word of the table below. The read-only tools add `writes`, the guard's count, as their last key. |

The five result words. A reader acts on `name` and `result`, and on `why` where it needs the reason:

| `result` | Meaning | Examples |
|---|---|---|
| `ok` | The tool did its work and found nothing wrong | A card with no error. A file shown. The clock set and read back. The user file restored. |
| `fail` | The tool met an error, or found one. It also means "could not tell". | A read error on the card. A bad image. A write that failed. A count of writes above 0 in a read-only tool. |
| `absent` | What the tool works on is not there, and nothing says it should be | No card in the slot. No image file in `/ROBCO`. The file to view is missing. No clock chip answers. No `/UOS/SYSUAF.DEF`. |
| `off` | A setting disables the tool | Restore users without `restore_users = on` |
| `refused` | The person said no, or left the tool before it did anything | A no to a question. A file chooser that was cancelled. |

One rule separates `absent` from `fail`: only the answer "no such file", or "no such device" for the clock and the card, means not there. Any other error means that the tool could not tell, and that is a failure with its code. It is the rule of `maint_req result=none rc=<code>` in [Reader](#reader).

The `why` words and what goes with them:

| Tool | `why` | `result` | With |
|---|---|---|---|
| Any tool that needs the card | `sd` | `absent` with no card, else `fail` | `rc` |
| Any tool that needs the card | `mount` | `fail` | `rc` |
| `check_card`, `check_images` | `stopped` | `fail` | The person stopped the walk |
| `view_file` | `missing` | `absent` | `path` |
| `view_file` | `isdir`, `read` | `fail` | `path`, and `rc` with `read` |
| `view_file` | `cancel` | `refused` | |
| `set_clock` | `i2c`, `probe`, `set`, `readback` | `fail` | `rc`, when a call failed |
| `set_clock` | `cancel`, `no` | `refused` | |
| `restore_users` | `setting` | `off` | |
| `restore_users` | `config` | `fail` | `rc` for a read error, `line` for a bad line |
| `restore_users` | `missing` | `absent` | |
| `restore_users` | `empty`, `large`, `stat`, `read`, `write` | `fail` | `rc`, when a call failed |
| `restore_users` | `no` | `refused` | |

A tool may add keys of its own after these, such as counts and sizes. A reader ignores a key it does not know. Two rules hold for every value and every line:

| Rule | Detail |
|---|---|
| A value that is free text, such as a path | Bytes from `0x21` to `0x7E` stay as they are, but `%` and `=`. Every other byte, a space included, is written as `%` and two upper case hex digits, so a space is `%20`. An empty text is `%00`. So a value never holds a space, and a marker still splits at spaces. |
| A value that is too long | It is cut after a whole character or escape and ends with a lone `%` |
| A line that would be too long | A key that does not fit is left out whole. The key `keys_cut=1` then ends the tool keys, and no later key follows it but `writes`. |

The image ends in one of two ways, and prints both lines itself:

| Cause | The image prints |
|---|---|
| The restart tool | `tool name=restart result=ok`, then `reboot source=tool` |
| `reboot` on the maintenance port | `reboot source=maint`, with no `tool` line |

MFBootAgent handed off to the image, and a handoff never returns, by the rule `No return` of [Whose line a marker is](#whose-line-a-marker-is). So no `reboot` line of this image carries `stage=bootagent`.

### Out of scope

Version 1 does not edit a config file, format the card, repair a file system, change one user's password or use the network.

### What each project does

- MFBootAgent reads and clears the request as [Reader](#reader) states, sets `boot_flags` bit 1 whenever it starts a maintenance image, skips `[maint]` in `BOOT.CFG` without a count, lets its maintenance screen start the maintenance image, and builds `MAINT.SYS`.
- UOS writes the request as [Writer](#writer) states, with a plain create, for `SET HALT RESTART /MAINTENANCE`, and ships `/UOS/SYSUAF.DEF` on its card image.
- RETROS-BIOS does nothing.

## Third-stage markers

UOS prints its markers as `stage=uos`. Its events in this document are the rows of [Events](#events) with `uos` in `Printed by`. It prints them today: its code prints 66 event names, and 42 of them are outside the table, by the first sentence after the heading of [Events](#events). The keys of the rows that `uos` alone prints, and of its `config`, are a draft until a release freezes them. The one exception is what [Console input a tool may rely on](#console-input-a-tool-may-rely-on) fixes of `login`: `state` and `rc` with `state=user` and `state=pass`, and `user` with `result=bad`. Its `handoff` adds `prev flags` to the key of its row. Its `boot`, `mount`, `panic` and `halt` differ from the other stages, as their rows say.

## Console input a tool may rely on

A tool that boots a card in QEMU writes to the PL011 and reads the answer. This section fixes three such exchanges, and it is the whole input contract of the serial line. Every other key, command and line on the input side stays the stage's own matter, and may change with no change to this document.

The tool reads the lines of an image as [Serial markers](#serial-markers) says. Each image reads the PL011 through the input parser of RobCo-Core. A line end is CR, LF, or CR then LF, and each of them ends one line.

State: RETROS-BIOS, UOS, and Pip-OS with Deitrix do these three exchanges today. The rows below were read from their default branches.

### The key window of RETROS-BIOS

| Step | What |
|---|---|
| The tool waits for | `@RC stage=bios ev=key_window` with `ms` above 0 |
| It sends | One printable ASCII byte, `0x20` to `0x7E`, at once |
| It reads | `shell_request source=console`, then `key_window_end key=1`, then `shell reason=key` |
| It sends | `CONTINUE`, then a line end. The shell takes the name in any case. |
| It reads | `shell_cmd name=continue rc=0`, then the boot as if no key had come: `load`, `bootinfo` and `jump`, or the `error` and `fallback` lines of a failed load |

- The byte must arrive while the window is open. The window lasts `ms` milliseconds, the `delay_ms` of the [`[bios]` section](#the-bios-section). That is 1000 on the card that RETROS-BIOS ships, and it can be as short as 1. So a tool sends the byte as soon as it reads `key_window`.
- With `ms=0` no key on the console counts. `key_window_end key=0` follows at once, unless the maintenance port asked for the shell first: that request prints `shell_request source=maint` and `key_window_end key=1`, as [When it opens](#when-it-opens) says. This section speaks of a run with no such request.
- A byte that comes too late opens no shell. The stage prints `key_window_end key=0`, no `shell_request` and no `shell`, and goes on with the boot. That line tells a late byte from a fault.
- The tool sends `CONTINUE` after it reads `shell`. The shell prints its prompt before it reads a line.
- The fixed keys are `ms` of `key_window`, `source` of `shell_request`, `key` of `key_window_end`, `reason` of `shell`, and `name` and `rc` of `shell_cmd`.
- Free: other keys on these markers, such as `available` of `shell`. The text lines of the shell, its prompt and its echo. Other lines between the markers. The time between them.

### A refused login of UOS

| Step | What |
|---|---|
| The tool waits for | `@RC stage=uos ev=login state=user rc=0` |
| It sends | A user name that is no user of the card, then a line end |
| It waits for | `login state=pass rc=0` |
| It sends | Any password, then a line end |
| It reads | One `login` line with `user=<NAME>` and `result=bad` |

- The name is 1 to 16 characters, each an upper-case letter `A` to `Z` or a digit. `user=` then gives the name as sent. UOS writes a typed name in upper case and every other character as `?`, and the login screen takes no 17th character.
- The password is 1 to 32 printable ASCII bytes, `0x20` to `0x7E`.
- An unknown user and a wrong password give the same `login` line.
- The tool sends one attempt. The `[login]` section of `UOS.CFG` sets `retries`, 3 on the card that UOS ships, and a failure count starts at 0 at each boot. So one attempt locks nothing unless `retries` is 1. With `retries = 1` the same `login` line comes, then `lockout state=start` when `lockout_s` of that section is above 0.
- The login screen opens only after `ready screen=login`. With `screen=first`, no login line follows and this exchange does not apply.
- The fixed keys are `state` and `rc` of the two `login` lines the tool waits for, with the values `user`, `pass` and `rc=0`, and `user` and `result` of the line it reads, with the value `bad`. Every other key and value of a `login` line stays a draft, as [Third-stage markers](#third-stage-markers) says.
- Free: `login state=check` before the line and `login state=user` after it. The text lines `USERNAME:` and `PASSWORD:`, the masked echo and the message. The time the check takes.

### The mode selector of Pip-OS with Deitrix

| Step | What |
|---|---|
| The tool waits for | `deitrix: start tab=<NAME>`, then `deitrix: ready` |
| It sends | The character `2`, with no line end |
| It reads | One line `deitrix: tab=INV` |

- Pip-OS takes the characters `1` to `5` on the PL011 as the positions 0 to 4 of the [mode selector](./PIPOS_ABI.md#mode-selector). `2` is position 1, `PIP_MODE_INV`. Deitrix shows the tab of that position and prints the line once the frame is on screen.
- The line comes only when the tab changes. When the start line already names `INV`, `2` gives no line. Deitrix starts on the tab the selector gives, or, with no position, on the tab it saved last on the card. So a tool reads the start line first.
- In standby Deitrix takes no position. A tool sends no other input before `2`.
- Fixed: the prefix `deitrix: start tab=` and the name after it, and the prefix `deitrix: tab=` and the name `INV` for this position.
- Free: the rest of the start line. Other `deitrix:` lines and `@RC` lines of `pipos` between them. The time to the line.
