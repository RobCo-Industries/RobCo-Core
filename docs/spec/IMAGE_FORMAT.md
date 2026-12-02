# Image format: rimg

Every loadable file in the suite uses one format, `rimg`. Stages, ROMs and holotape items all use it. A `rimg` file is a flat binary. The loader copies it to `load_addr` and jumps to byte 0. Stage images stay directly bootable by the firmware and by QEMU, because byte 0 is a branch. A data item is the exception. It holds no code, and no loader copies or runs it. See [Data items](#data-items).

## File layout

| File offset | Size | Content |
|---|---|---|
| `0x00` | `0x20` | Branch stub |
| `0x20` | `0x40` | `rimg_header_t` |
| `0x60` | `0xC0` | META block. Present only if `flags` bit 0 is set. |
| `0x60` or `0x120` | rest | Code and data |

Code follows whatever is present. Stage images have no META block, so their code starts at `0x60`. ROMs and program items have one, so their code starts at `0x120`. A data item has a data block and a payload where a program has code. See [Data items](#data-items).

`start.S` emits the stub and header for stages. It refuses to build with `flags` bit 0 set. `crt0.S` from the Pip-OS SDK emits the stub, the header with `flags` bit 0 set, and a zeroed META block for ROMs and program items.

The branch stub is a branch to the image's entry point, padded with zeros to `0x20`. The encoding is not fixed. Only word 0 runs.

All multi-byte fields are little-endian. Structures are packed with no padding. Every field has a fixed-width type.

## Header

`include/robco/rimg.h` holds these definitions.

```c
#include <stdint.h>

#define RIMG_HDR_OFFSET   0x20
#define RIMG_META_OFFSET  0x60
#define RIMG_HDR_VERSION  1
#define RIMG_HDR_SIZE     64
#define RIMG_META_SIZE    192
#define RIMG_FLAG_META    (1 << 0)

typedef struct __attribute__((packed)) rimg_header {
    char     magic[8];
    uint16_t hdr_version;
    uint16_t hdr_size;
    uint32_t flags;
    uint32_t load_addr;
    uint32_t file_size;
    uint32_t mem_size;
    uint32_t crc32;
    uint32_t abi_version;
    uint32_t image_version;
    uint32_t subtype;
    char     name[16];
    uint32_t reserved;
} rimg_header_t;

_Static_assert(sizeof(rimg_header_t) == 64, "rimg_header_t must be 64 bytes");
```

| Offset in header | File offset | Size | Field | Meaning |
|---|---|---|---|---|
| `0x00` | `0x20` | 8 | `magic` | Image kind. See magics. |
| `0x08` | `0x28` | 2 | `hdr_version` | `1` |
| `0x0A` | `0x2A` | 2 | `hdr_size` | `64` |
| `0x0C` | `0x2C` | 4 | `flags` | Bit 0: META block valid. Bits 1 to 31 must be 0. |
| `0x10` | `0x30` | 4 | `load_addr` | Address of byte 0 in memory. Also the entry point. Must equal the slot base. 0 for a data item. |
| `0x14` | `0x34` | 4 | `file_size` | Size of the file in bytes. |
| `0x18` | `0x38` | 4 | `mem_size` | Bytes used in memory from `load_addr`: file, BSS and stacks. At least `file_size`. Equal to `file_size` for a data item. |
| `0x1C` | `0x3C` | 4 | `crc32` | CRC of the whole file. See CRC. |
| `0x20` | `0x40` | 4 | `abi_version` | ABI the image was built for: `(major << 16) \| minor`. |
| `0x24` | `0x44` | 4 | `image_version` | Image's own version: `(major << 16) \| (minor << 8) \| patch`. Shown to users only. |
| `0x28` | `0x48` | 4 | `subtype` | Depends on the magic. See subtypes. |
| `0x2C` | `0x4C` | 16 | `name` | Short ASCII name. NUL-padded. May fill all 16 bytes with no NUL. |
| `0x3C` | `0x5C` | 4 | `reserved` | Must be 0. |
| | | 64 | | Total |

## META block

```c
typedef struct __attribute__((packed)) rimg_meta {
    char    title[64];
    uint8_t icon[128];
} rimg_meta_t;

_Static_assert(sizeof(rimg_meta_t) == 192, "rimg_meta_t must be 192 bytes");
```

| Offset in META | File offset | Size | Field | Meaning |
|---|---|---|---|---|
| `0x00` | `0x060` | 64 | `title` | Display title, ASCII, NUL-padded |
| `0x40` | `0x0A0` | 128 | `icon` | 32x32 pixels, 1 bit per pixel. 4 bytes per row, rows top to bottom. Bit 7 of each byte is the leftmost pixel. 1 is lit. |
| | | 192 | | Total |

## Magics

`rimg.h` defines them as `RIMG_MAGIC_BOOT`, `RIMG_MAGIC_ROM1` and `RIMG_MAGIC_ROBCO78`. `start.S` uses `RIMG_MAGIC_BOOT` unless the project's `robco_config.h` sets `ROBCO_IMG_MAGIC`.

| Magic bytes | Kind | Loaded by | ABI major |
|---|---|---|---|
| `"BOOT\0\0\0\0"` | Boot stage or OS | Firmware, RETROS-BIOS, MFBootAgent | 1, the `robco_bootinfo_t` version |
| `"ROM1\0\0\0\0"` | Pip-Boy ROM | Pip-OS | 1, the Pip-OS ABI major. See below. |
| `"ROBCO78\0"` | Holotape item | Pip-OS, UOS | 1, the Pip-OS ABI major. See below. |

Every magic has ABI major 1. The ABI major of a `ROM1` or `ROBCO78` image is the major of the Pip-OS ABI in [PIPOS_ABI.md](./PIPOS_ABI.md). That document defines ABI 1.0, so the rule gives 1: `abi_version = 0x00010000`. `rimg_validate()` in `src/lib/rimg.c`, `rimg_seal()`, `rimg_pack()`, `rimg_data()`, `tools/rimg.py` and the test vectors take major 1 for both magics, and they refuse another major with `abi`. A caller can ask for another major by name, with `abi_major` in `rimg_expect_t` or with `--abi-major`.

## Subtypes

| Magic | Value | `rimg.h` name | Meaning | Slot | File |
|---|---|---|---|---|---|
| BOOT | 0 | `RIMG_BOOT_UOS` | Operating system, UOS | `0x00400000`-`0x00FFFFFF` | `/ROBCO/UOS.SYS` |
| BOOT | 1 | | Reserved | | |
| BOOT | 2 | `RIMG_BOOT_MAINT` | Maintenance image | `0x00400000`-`0x00FFFFFF` | `/ROBCO/MAINT.SYS` |
| BOOT | 3 | `RIMG_BOOT_DIAG` | Diagnostics image | `0x00400000`-`0x00FFFFFF` | `/ROBCO/DIAG.SYS` |
| BOOT | 4 | `RIMG_BOOT_AGENT` | Boot agent, MFBootAgent | `0x00200000`-`0x003FFFFF` | `/ROBCO/MFBOOT.SYS`, `/ROBCO/MFBOOT.BAK` |
| BOOT | 5 | `RIMG_BOOT_BIOS` | BIOS, RETROS-BIOS | `0x00008000`-`0x000FFFFF` | `/RETROS.IMG` |
| BOOT | 6 | `RIMG_BOOT_PIPOS` | Pip-OS kernel | `0x00008000`-`0x003FFFFF` | `/PIPOS.IMG` |
| BOOT | 7 | `RIMG_BOOT_EXAMPLE` | Example or test image. The default in `start.S`. | `0x00008000`-`0x000FFFFF` | none, booted directly in tests |
| ROM1 | 0 | `RIMG_ROM1_SYSTEM` | System ROM, Deitrix | `0x00400000`-`0x007FFFFF` | `/PIPBOY/ROM1.ROM` |
| ROBCO78 | 0 | `RIMG_HOLO_GAME` | Game. A program. | `0x00800000`-`0x00BFFFFF` | `/PIPBOY/HOLO/*.HTP`, or `*.HTP` in the root of a holotape slot card |
| ROBCO78 | 1 | `RIMG_HOLO_UTILITY` | Utility. A program. | `0x00800000`-`0x00BFFFFF` | `/PIPBOY/HOLO/*.HTP`, or `*.HTP` in the root of a holotape slot card |
| ROBCO78 | 2 | `RIMG_HOLO_DATA` | Program data. A data item that a program opens for itself. | none | `/PIPBOY/HOLO/*.HTP`, or `*.HTP` in the root of a holotape slot card |
| ROBCO78 | 3 | `RIMG_HOLO_AUDIO` | Audio. A data item. | none | `/PIPBOY/HOLO/*.HTP`, or `*.HTP` in the root of a holotape slot card |
| ROBCO78 | 4 | `RIMG_HOLO_TEXT` | Text. A data item. | none | `/PIPBOY/HOLO/*.HTP`, `*.HTP` in the root of a holotape slot card, `/UOS/HOLO/*.HTP`, `/UOS/HOLO/*/*.HTP` |
| ROBCO78 | 5 | `RIMG_HOLO_LABEL` | The label of a tape. A data item. | none | `TAPE.HTP` in the root of a holotape slot card, `/UOS/HOLO/*/TAPE.HTP` |
| ROBCO78 | 6 to 255 | | Reserved for later kinds. See [Unknown kinds](#unknown-kinds). | none | |
| ROBCO78 | 256 and up | | Never valid. A listing entry holds the kind in one byte. | | |

Values not listed are reserved. A loader rejects them at the bounds step. For `ROBCO78` these are 6 and up. [Item kinds](#item-kinds) says what each kind is for.

The firmware loads subtypes 5 and 6, and tests load subtype 7 the same way. It checks nothing. These images do not check themselves either. `tools/rimg.py verify` checks them at build time.

## Tapes and items

A holotape is a tape: the card a person puts in the holotape slot of a Pip-Boy, with its file system. A tape holds items.

| Word | Meaning |
|---|---|
| Tape | The card in the holotape slot. [PIPOS_ABI.md](./PIPOS_ABI.md#holotapes) also calls it the slot card. |
| Item | One `NAME.HTP` file in the `ROBCO78` format. It sits in the root of a tape, or in a folder of a device's own card: `/PIPBOY/HOLO` on a Pip-Boy, `/UOS/HOLO` or a tape folder inside it on a terminal. |
| Stored tape | A folder right inside `/UOS/HOLO` on a terminal's own card. See [Stored tapes of a terminal](#stored-tapes-of-a-terminal). |
| Program | An item that holds code: kind 0 or 1. A loader copies it into its slot and runs it. |
| Data item | An item that holds data: kind 2, 3, 4 or 5. Nothing runs it. |

One file is one item. A tape with several audio items is an album, and a tape with several text items is a journal. A tape can mix kinds. A device lists at most 32 items, the items of the tape first, then those of its own card. A terminal counts by the limits of [Stored tapes of a terminal](#stored-tapes-of-a-terminal).

Names in code and file names keep the word they have: `RIMG_HOLO_*`, `holo_launch`, `.HTP`.

## Item kinds

The kind of an item is the `subtype` field of its header. A listing hands it out with each entry.

| Value | `rimg.h` name | Class | Who opens it | In a device's list |
|---|---|---|---|---|
| 0 | `RIMG_HOLO_GAME` | Program | The loader of Pip-OS | Shown |
| 1 | `RIMG_HOLO_UTILITY` | Program | The loader of Pip-OS | Shown |
| 2 | `RIMG_HOLO_DATA` | Program data | A program, with `holo_open` of the [Pip-OS ABI](./PIPOS_ABI.md#holotapes). It has no player. | Hidden |
| 3 | `RIMG_HOLO_AUDIO` | Audio | An audio player of the device | Shown |
| 4 | `RIMG_HOLO_TEXT` | Text | A text reader of the device, on a Pip-Boy and on a terminal | Shown |
| 5 | `RIMG_HOLO_LABEL` | The label of a tape | The device, when a tape goes in | Hidden |
| 6 to 255 | | Reserved for later kinds | Nobody yet | Shown as an unknown kind |
| 256 and up | | Never valid | | |

An item that a person can open is a visible item: kinds 0, 1, 3 and 4, and any kind the device does not know. Kinds 2 and 5 serve another item or the tape. A device hides them in its list and does not count them when it looks for the item to start.

A game is kind 0. Its engine is code linked into the item, and its data sits in the same image. A game that needs more data than its slot holds keeps it in a kind 2 item beside it on the same tape and reads it in parts.

## Data items

A data item is a `ROBCO78` image of kind 2, 3, 4 or 5. The four kinds share one layout.

State: `tools/rimg.py`, `src/lib/rimg.c` and `src/lib/rimg_seal.c` follow this section, and the vectors check them.

### Layout of a data item

| File offset | Size | Content |
|---|---|---|
| `0x000` | `0x20` | Stub. Word 0 is `0xEAFFFFFE`, a branch to itself. The rest is zero. |
| `0x020` | `0x40` | `rimg_header_t`, with the rules below |
| `0x060` | `0xC0` | META block, as for a program |
| `0x120` | `0x20` | Data block, `rimg_data_t` |
| `0x140` | rest | Payload |

### Header of a data item

| Field | Value |
|---|---|
| `magic` | `ROBCO78` |
| `flags` | 1 |
| `load_addr` | 0 |
| `file_size` | The file length, at most `0x7FFFFFFF` |
| `mem_size` | Equal to `file_size` |
| `crc32` | The CRC of the whole file, by the one rule of [CRC](#crc) |
| `abi_version` | The ABI the item's format follows. The major is the Pip-OS ABI major, as for a program. |
| `subtype` | 2, 3, 4 or 5 |
| `name`, `image_version`, `reserved` | As for a program |

### Data block

`include/robco/rimg.h` holds these definitions.

```c
#define RIMG_HOLO_AUDIO      3
#define RIMG_HOLO_TEXT       4
#define RIMG_HOLO_LABEL      5

#define RIMG_DATA_OFFSET     0x120
#define RIMG_DATA_SIZE       32
#define RIMG_DATA_END        0x140
#define RIMG_DATA_STUB       0xEAFFFFFE
#define RIMG_DATA_FILE_MAX   0x7FFFFFFF
#define RIMG_DATA_FLAG_LOOP  (1 << 0)
#define RIMG_TEXT_MAX        32768
#define RIMG_LABEL_MAX       2048
#define RIMG_LABEL_FILE      "TAPE.HTP"

typedef struct __attribute__((packed)) rimg_data {
    uint32_t data_offset;
    uint32_t data_size;
    uint16_t format;
    uint16_t flags;
    uint32_t rate;
    uint8_t  reserved[16];
} rimg_data_t;

_Static_assert(sizeof(rimg_data_t) == 32, "rimg_data_t must be 32 bytes");
```

| Offset in block | File offset | Size | Field | Meaning |
|---|---|---|---|---|
| `0x00` | `0x120` | 4 | `data_offset` | File offset of the payload. `0x140` in this version. A reader uses the field, never the constant. |
| `0x04` | `0x124` | 4 | `data_size` | Bytes of payload, 1 or more |
| `0x08` | `0x128` | 2 | `format` | Per kind. See [Payload by kind](#payload-by-kind). |
| `0x0A` | `0x12A` | 2 | `flags` | Per kind. For audio, bit 0, `RIMG_DATA_FLAG_LOOP`, means the track loops. The other kinds have no bit. |
| `0x0C` | `0x12C` | 4 | `rate` | Audio: 8000 or 37500, in hertz. The other kinds: 0. |
| `0x10` | `0x130` | 16 | `reserved` | A writer writes 0. A reader ignores it. |
| | | 32 | | Total |

### Payload by kind

Every kind has one format today, `format` 0.

| Kind | `format` 0 | Payload size |
|---|---|---|
| 2, program data | Untyped bytes. Only the program that opens the item knows them. | 1 byte and up |
| 3, audio | Raw unsigned 8-bit mono samples. 128 is silence. | One second and up: at least `rate` bytes |
| 4, text | ASCII text | 1 to 32768 bytes |
| 5, label | INI text | 1 to 2048 bytes |

### Rules that stay fixed

A later version of this format keeps these rules. So a tool or a device of today reads an item that a later tool wrote, or says plainly that it cannot.

1. The stub of a data item is `0xEAFFFFFE` in word 0, a branch to itself, and zeros up to `0x20`. It is harmless when something jumps to it, and it passes seal step 2.
2. Validation step 3 asks for at least `0x140` bytes and for a `file_size` of at most `0x7FFFFFFF`. So a read result and a file position stay positive in a signed 32-bit number.
3. Validation step 4 checks the structure of a data item and nothing else, as [Validation](#validation) says. A failure is `bounds`. A caller that validates for a slot gets `bounds` for every data item.
4. The validator does not judge `format`, `flags`, `rate`, `reserved` or the bytes of the payload. The player and the build tool do. So a validator of today accepts an item with a later format code, and the player says that the item needs a newer system.
5. A writer of this version puts the payload at `0x140` and ends the file with it. `data_offset` and `data_size` leave room for more fields before the payload and for more sections after it.
6. A reader finds the payload with `data_offset`, never with the constant `0x140`.
7. A reader ignores the `flags` bits it does not know. It refuses a `format` it does not know.
8. A writer writes 0 into `reserved`. A reader ignores it.

### Audio payload

The samples are raw unsigned 8-bit mono, with 128 for silence. The file holds no other header and no compression. 8000 Hz is the rate for a voice: nothing above 4 kHz comes through. 37500 Hz is the rate for music.

| Length | At 8000 Hz | At 37500 Hz |
|---|---|---|
| One minute | 480000 bytes | 2250000 bytes |
| One hour | 28.8 MB | 135 MB |

| Limit | Value | Why |
|---|---|---|
| Shortest payload | One second: `rate` bytes | A player reads in chunks of one second, and every chunk but the last is whole |
| Longest file | `0x7FFFFFFF` bytes, about 74 hours at 8000 Hz | File positions stay positive |
| Program slot | Does not apply | No loader copies a data item into memory |
| A looping item | Its last byte and its first byte differ by at most 16 | The joint then makes no click. No tool checks this rule. |

A player checks the fields of the data block before it plays. It may play without a CRC check, because the check reads the whole file first. The build tools check the CRC.

### Text payload

| Rule | Detail |
|---|---|
| Bytes | `0x20` to `0x7E`, tab `0x09` and line feed `0x0A`. A carriage return `0x0D` is accepted right before a line feed and nowhere else. |
| Title | The META title. The payload is the body alone, with no title line. |
| Size | 1 to 32768 bytes |
| Any other byte | The build tool refuses the payload |
| CRC | A reader reads the whole file, so it checks the CRC and refuses an item that fails |

The Pip-Boy and the terminal read the same kind 4 item.

## The label of a tape

A tape with several items can carry a label. The label says which item starts by itself, gives the tape a title and an icon, and sets the order of the list.

| Rule | Detail |
|---|---|
| Kind | 5, `RIMG_HOLO_LABEL` |
| File name | `TAPE.HTP`, in the root of the tape. The name is fixed, so a tape has at most one label. |
| A kind 5 item of another name | Ignored |
| A `TAPE.HTP` on a device's own card | Ignored. That card is no tape. A `TAPE.HTP` right inside a tape folder of a terminal is the label of a [stored tape](#stored-tapes-of-a-terminal). |
| Title and icon of the tape | The META title and the META icon of the label |
| Payload | INI text in the syntax of [`ini.h`](../guide/api/buses.md#configuration-files-inih), 1 to 2048 bytes |
| No label | Fine. A tape with one item needs none. |

```ini
version = 1

[tape]
start = INTRO.HTP

[items]
1 = INTRO.HTP
2 = SIDE_A.HTP
3 = SIDE_B.HTP
```

| Key | Value | Missing or bad |
|---|---|---|
| `version`, before any section | `1` | Another value, or no such key: a device uses the title and the icon of the label and ignores every other key |
| `start` in `[tape]` | The file name of the item that starts by itself | No item starts by itself. A name that matches no visible item of the tape counts as missing. |
| `1` to `31` in `[items]` | File names. A device lists the items of the tape in the order of these numbers. | Items that the section does not name follow in folder order, or on a stored tape in the order of [Stored tapes of a terminal](#stored-tapes-of-a-terminal). A name that matches no item is skipped. |
| Any other section or key | | Ignored, so a later version can add keys |

- A key of `[items]` is a decimal number from `1` to `31` with no leading zero.
- A file name is `NAME.HTP`: 1 to 8 characters from `A-Z`, `0-9` and ``! # $ % & ' ( ) - @ ^ _ ` { } ~``, then `.HTP`. Lower case letters are accepted, and names compare without case. Quote a name that starts with `#`.
- When a key repeats, its last value counts.
- A device that ignores the label loses the start, the title and the order, and nothing else.

A build tool refuses a label payload in three cases, each with `io`:

1. The payload does not parse as INI text.
2. `version` is `1`, and the value of `start` or of a key `1` to `31` of `[items]` is not a file name.
3. `version` is `1`, and two keys of `[items]` name the same file.

With another `version` the tool checks the syntax alone, since it cannot know what the keys mean.

The label and the items decide which item a device starts when the tape goes in:

| The tape holds | Start item |
|---|---|
| One visible item, of a kind the device knows | That item |
| Several visible items, and a label whose `start` names one of them | The named item |
| Several visible items and no `start` | None. The device shows the list. |
| Nothing the device can open | None |

Whether and when a device opens the start item by itself is the device's matter.

## Stored tapes of a terminal

A terminal shows a list of tapes, and each tape opens to a list of texts. Its own card stores them in `/UOS/HOLO`. A folder right inside `/UOS/HOLO` is a stored tape, and it holds the files the root of a tape would hold.

| Thing | Rule |
|---|---|
| A tape folder | A folder right inside `/UOS/HOLO`. Its name is 1 to 8 characters from `A-Z`, `0-9`, `_` and `-`, with no dot and no type, and it starts with a letter or a digit. That is the set that both the item names of a label and the file names of a card allow. Names compare without case. |
| A folder of another name | No tape folder. A terminal does not list it, and a tool does not judge its files. |
| An item of a stored tape | A `NAME.HTP` file right inside a tape folder. A terminal lists an item whose `NAME` is 1 to 8 characters from `A-Z`, `0-9`, `_` and `-`. A tool that builds a tape for a terminal keeps to that set. |
| The size of an item file | A terminal reads an item file of at most 65536 bytes. A larger one is a damaged item to it. |
| The label of a stored tape | `TAPE.HTP` right inside a tape folder, kind 5, with the payload rules of [The label of a tape](#the-label-of-a-tape). The terminal takes the title, the icon and the order of `[items]` from it. It ignores `start`: nothing starts by itself on a terminal. |
| A `TAPE.HTP` right inside `/UOS/HOLO` | Ignored |
| No label | Fine. The title of the tape is the name of its folder. |
| The order of a stored tape | The items that the keys of `[items]` name, in the order of the keys. Then the items that the section does not name, in the order of the byte values of their names in upper case. This replaces folder order for a stored tape, so a tool can predict the order. |
| A loose item | A kind 4 file right inside `/UOS/HOLO`. A terminal lists it as a tape of one item. |
| A folder inside a tape folder | A terminal does not read it, and a tool does not judge it |
| Kinds | A terminal reads kind 4. It hides kinds 2 and 5, as every device does. It lists an item of another kind in a tape folder, and cannot open it. |
| The order of the tapes | The order of the byte values of their names in upper case. The name of a tape folder counts as it is, and the name of a loose item without `.HTP`. A tape folder and a loose item of one name come in that order. |
| Limits | A terminal lists at most 32 tapes, loose items counted: the first 32 of the order of the tapes. It lists at most 32 items of one tape: the first 32 of the order of that tape. A hidden item does not count. |

The content of a tape folder, copied to the root of a card, is a tape that a Pip-Boy lists. `/PIPBOY/HOLO` stays flat: a Pip-Boy reads no folder inside it.

State: UOS reads tape folders, and `robco card check` of RobCo-Studio judges them.

## Unknown kinds

A device or a tool meets a kind from 6 to 255 that it does not know. It does this:

| Who | What it does with a kind it does not know |
|---|---|
| A listing, such as `holo_enumerate` of Pip-OS | Lists the item, with the value in `subtype`. A listing runs validation steps 1 to 3 alone. |
| A program loader | Refuses the item at the bounds step |
| A call that opens an item for reading, such as `holo_open` of Pip-OS | Opens it. Reading bytes harms nothing. |
| A device | Shows the item as an unknown kind and says that it needs a newer system. It neither runs nor plays it, by hand or by itself. |
| `tools/rimg.py info` and any other tool | Shows the header and the META block, and names the value |

So a later kind needs no new header version and no new ABI major.

## CRC

The `crc32` field holds CRC-32/ISO-HDLC, the same CRC as zlib `crc32()`.

| Parameter | Value |
|---|---|
| Width | 32 |
| Polynomial | `0x04C11DB7`, reflected form `0xEDB88320` |
| Init | `0xFFFFFFFF` |
| Reflect in and out | Yes |
| Final XOR | `0xFFFFFFFF` |
| Check value of `"123456789"` | `0xCBF43926` |

The CRC covers file bytes `[0, file_size)` with the four `crc32` bytes at file offset `0x3C` read as zero.

## Validation

A loader validates in this order. It stops at the first failure and reports that step's code. The loader reads the first `0x60` bytes for steps 1 to 5. It then reads the whole file into the slot and runs step 6. A program loader never passes step 4 with a data item, so those bytes are enough for it. A reader that validates a data item needs the first `0x140` bytes for step 4.

| Step | Check | Error |
|---|---|---|
| 0 | The file exists and opens. | `RIMG_E_NOFILE` |
| 0 | Every read succeeds. Applies to all steps. | `RIMG_E_IO` |
| 1 | `magic` matches a magic the loader accepts for this slot. | `RIMG_E_MAGIC` |
| 2 | `hdr_version == 1`, `hdr_size == 64`, unknown `flags` bits are 0, `reserved == 0`. `flags` bit 0 is set for `ROM1` and `ROBCO78` and clear for `BOOT`. | `RIMG_E_VERSION` |
| 3 | `file_size` equals the size in the FAT directory entry. It is at least `0x60`, or `0x120` if `flags` bit 0 is set, or `0x140` for a data item. For a data item it is also at most `0x7FFFFFFF`. | `RIMG_E_SIZE` |
| 4 | For a stage, a ROM or a program: `subtype` is valid for the magic and has a slot, `load_addr` equals the slot base, `mem_size >= file_size`, and `load_addr + mem_size` does not pass the slot end. For a data item whose caller gives no slot: `load_addr` is 0, `mem_size` equals `file_size`, `data_offset` is at least `0x140`, `data_size` is at least 1, and `data_offset + data_size` does not pass `file_size`. A data item whose caller gives a slot fails here, and so does a `ROBCO78` subtype of 6 or more. | `RIMG_E_BOUNDS` |
| 5 | `abi_version >> 16` equals the loader's ABI major for this magic. The minor is not checked. | `RIMG_E_ABI` |
| 6 | The CRC matches. | `RIMG_E_CRC` |

A data item is a `ROBCO78` image of subtype 2, 3, 4 or 5. A caller gives a slot with a `slot_size` other than 0 in `rimg_expect_t`, or with `--slot-base` and `--slot-size`. A program loader always gives its slot, so it refuses every data item with `bounds` and writes nothing. The sum `data_offset + data_size` is computed without a 32-bit wrap. Step 4 checks the structure of a data item and nothing else: [Rules that stay fixed](#rules-that-stay-fixed) says what it leaves to the player.

```c
typedef enum rimg_err {
    RIMG_OK        = 0,
    RIMG_E_NOFILE  = 1,
    RIMG_E_IO      = 2,
    RIMG_E_MAGIC   = 3,
    RIMG_E_VERSION = 4,
    RIMG_E_SIZE    = 5,
    RIMG_E_BOUNDS  = 6,
    RIMG_E_ABI     = 7,
    RIMG_E_CRC     = 8,
} rimg_err_t;
```

| Code | Value | `@RC` name |
|---|---|---|
| `RIMG_OK` | 0 | `ok` |
| `RIMG_E_NOFILE` | 1 | `nofile` |
| `RIMG_E_IO` | 2 | `io` |
| `RIMG_E_MAGIC` | 3 | `magic` |
| `RIMG_E_VERSION` | 4 | `version` |
| `RIMG_E_SIZE` | 5 | `size` |
| `RIMG_E_BOUNDS` | 6 | `bounds` |
| `RIMG_E_ABI` | 7 | `abi` |
| `RIMG_E_CRC` | 8 | `crc` |

`rimg_validate()` in `src/lib/rimg.c` runs steps 1 to 6 on an image already in memory. `rimg_expect_t` gives the accepted magic, the slot, the ABI major and the FAT size. Step 3 also fails when `file_size` is larger than the readable bytes. `rimg_strerror()` returns the `@RC` name. `tools/rimg.py verify` runs the same steps. `rimg_check_header()` holds the first `0x60` bytes alone. For a data item it runs the header part of step 4, `load_addr` and `mem_size`, and `rimg_validate()` adds the data block part.

A loader that fails at step 6 has already overwritten the slot. That is fine, because the slot belongs to the image being loaded.

The loader does not zero BSS. The image's own startup code does that.

An image can check its own CRC after start with `rimg_self_check()`. The CRC then holds only while the image has not written its `.data`. The firmware loads some images with no validation, so the header itself may be corrupt. `rimg_self_check()` first compares the header with the values the image was linked with, in step order: the magic (step 1), `hdr_version` and `hdr_size` (step 2), `file_size` against the linked size (step 3), and `load_addr` against the linked start (step 4). It reports the code of the first mismatch and scans nothing. Only then does it run step 6 over the linked size. RobCo-Core's startup code writes nothing into the file bytes: it saves the entry registers in BSS, after it zeroes BSS.

## Files on the SD card

The boot partition is FAT32. Names are 8.3 and upper case. Each name is 1 to 8 characters, then optionally a dot and 1 to 3 characters. The characters are `A-Z`, `0-9`, `_`, `-` and `~`, a deliberate subset of what FAT allows. A path has at most 8 components and 63 characters. The `path` rule of [BOOT.CFG](./BOOT_PROTOCOL.md#bootcfg) uses the same rule and accepts lower case letters, which it upper-cases.

| Chain | Path | Kind |
|---|---|---|
| Terminal | `/RETROS.IMG` | BOOT 5, loaded by firmware |
| Terminal | `/ROBCO/MFBOOT.SYS` | BOOT 4 |
| Terminal | `/ROBCO/MFBOOT.BAK` | BOOT 4, fallback copy |
| Terminal | `/ROBCO/BOOT.CFG` | Boot menu config, INI text |
| Terminal | `/ROBCO/UOS.SYS` | BOOT 0 |
| Terminal | `/ROBCO/MAINT.SYS` | BOOT 2 |
| Terminal | `/ROBCO/DIAG.SYS` | BOOT 3 |
| Terminal | `/ROBCO/MAINT.REQ` | Maintenance request, text, see [BOOT_PROTOCOL.md](./BOOT_PROTOCOL.md#maintenance-request) |
| Terminal | `/UOS/...` | UOS data files |
| Terminal | `/UOS/SYSUAF.DEF` | Default user file, copied by the maintenance image's restore users tool |
| Terminal | `/UOS/HOLO/*.HTP` | ROBCO78 4, text items for the terminal |
| Terminal | `/UOS/HOLO/NAME/*.HTP` | ROBCO78 4, the items of a [stored tape](#stored-tapes-of-a-terminal) |
| Terminal | `/UOS/HOLO/NAME/TAPE.HTP` | ROBCO78 5, the optional label of a stored tape |
| Pip-Boy | `/PIPOS.IMG` | BOOT 6, loaded by firmware |
| Pip-Boy | `/PIPBOY/PIPOS.CFG` | Pip-OS config, INI text |
| Pip-Boy | `/PIPBOY/ROM1.ROM` | ROM1 0 |
| Pip-Boy | `/PIPBOY/HOLO/*.HTP` | ROBCO78 0 to 4 |
| Holotape slot card | `/*.HTP` | ROBCO78 0 to 5, read-only, see [PIPOS_ABI.md](./PIPOS_ABI.md#holotapes). This card is the tape. |
| Holotape slot card | `/TAPE.HTP` | ROBCO78 5, the optional [label of the tape](#the-label-of-a-tape) |
| Pip-Boy | `/PIPBOY/SAVE/*.SAV` | Save files, not `rimg` |
| Both | `/bootcode.bin`, `/start.elf`, `/fixup.dat` | Firmware, fetched by `tools/fetch_firmware.sh` at a pinned release with pinned SHA-256 values, never committed |
| Both | `/config.txt` | See [BOARD_SUPPORT.md](./BOARD_SUPPORT.md). `tools/mkbootdir.sh` writes it with the firmware and the image into a boot directory. |

| Extension | Meaning |
|---|---|
| `.IMG` | Stage loaded by the firmware |
| `.SYS` | Stage or OS loaded by another stage |
| `.BAK` | Fallback copy of a `.SYS` file |
| `.ROM` | Pip-Boy ROM |
| `.HTP` | Holotape item |
| `.REQ` | Request file, read once by the next boot |

## tools/rimg.py

`tools/rimg.py` builds and checks images. It needs only the Python standard library.

### seal

```
rimg.py seal FILE [-o OUT] [--name NAME] [--image-version X.Y.Z] [--title TEXT] [--icon FILE] [--icon-format auto|raw|pbm]
```

The input is the raw binary from `objcopy`. The startup code already wrote the stub, magic, `hdr_version`, `hdr_size`, `load_addr`, `file_size`, `mem_size`, `abi_version` and `subtype`. `seal` writes the result in place, or to `OUT` with `-o`. It:

1. Checks that word 0 is an ARM `b` instruction, then checks the magic, `hdr_version` and `hdr_size`. It fails on anything else.
2. Sets `file_size` to the file length if the header holds 0. It fails if the header holds another non-zero value.
3. Sets `name` and `image_version` if given.
4. Sets the META title and icon if given. Both need `flags` bit 0 in the header, and `seal` fails without it. The title is ASCII, at most 64 bytes, NUL-padded. The icon file is a 32x32 PBM, plain (`P1`) or raw (`P4`), or 128 raw bytes in the META layout. `--icon-format` picks the format. The default, `auto`, reads a file of exactly 128 bytes as raw and any other length as PBM. A 32x32 PBM is never 128 bytes long, so a raw icon that starts with `P1` or `P4` stays raw. `raw` needs exactly 128 bytes. `pbm` rejects a 128-byte file. Errors name the format assumed and why. PBM 1 (black) is a lit pixel and 0 (white) is unlit. `P1` allows `#` comments anywhere, to the end of the line, and digits with or without whitespace between them. `P4` needs exactly 128 bytes after the single whitespace byte that ends the header. `seal` rejects other dimensions, a wrong pixel count and any other character. Without these options the META bytes stay as the startup code wrote them, blank for a zeroed block.
5. Computes and writes `crc32`.
6. Runs validation steps 1 to 6 on the result, with the default slot for the subtype. It fails and writes nothing if one fails.

`seal` exits 0 on success and 1 on a bad image.

`mk/robco.mk` seals every image it builds.

### pack

```
rimg.py pack PAYLOAD -o OUT --magic BOOT|ROM1|ROBCO78 --subtype N --load-addr A
             [--name NAME] [--image-version X.Y.Z] [--abi-version MAJOR.MINOR]
             [--mem-size N] [--entry OFFSET] [--meta | --no-meta]
             [--title TEXT] [--icon FILE] [--icon-format auto|raw|pbm]
```

Wraps a raw payload into a complete image, for tests and for builds that do not use `start.S`. The payload is code linked for `load_addr + 0x60`, or `load_addr + 0x120` with a META block. `pack`:

1. Writes word 0 as an ARM `b` to the payload start plus `--entry`, 0 by default. `--entry` must be a multiple of 4 and point at a whole word inside the payload. `pack` rejects any other value as a usage error. `verify` and the C validator do not check the branch, since the stub encoding is not fixed.
2. Writes the header: the magic, `hdr_version` 1, `hdr_size` 64, `load_addr`, `subtype`, `name`, `image_version` and `abi_version`. The ABI version defaults to the major of the magic with minor 0. `file_size` is the image length. `mem_size` defaults to it.
3. Adds the META block when the magic needs one, `ROM1` and `ROBCO78`, or as `--meta` and `--no-meta` say. The title is empty and the icon blank unless given, with the same rules as `seal`.
4. Seals the result as `seal` does, so validation steps 1 to 6 must pass. It writes nothing otherwise.

`pack` exits 0 on success, 64 on a usage error such as a bad `--entry`, and 1 on a bad input.

### data

```
rimg.py data PAYLOAD -o OUT --kind data|audio|text|label --name NAME [--title TEXT]
             [--icon FILE] [--icon-format auto|raw|pbm] [--image-version X.Y.Z]
             [--rate 8000|37500] [--loop]
```

Wraps a payload into a data item of kind 2, 3, 4 or 5, by the [data steps](#data-steps). It writes the stub, the header, the META block, the data block, the payload and the CRC. The name, the title and the icon follow the rules of `seal`.

`data` refuses a text with a byte outside the text set, an audio payload shorter than one second, and a label that breaks a rule of [The label of a tape](#the-label-of-a-tape). `--rate` and `--loop` go with `--kind audio` alone. Without `--rate` an audio item has the rate 8000.

`data` does not convert sound. The payload already holds raw unsigned 8-bit mono samples at the stated rate.

`data` exits 0 on success, 64 on a usage error and 1 on a bad input. It writes nothing unless every step passes.

### info

```
rimg.py info FILE
```

Prints every header field, one per line as `field=value`. Numbers are in hex with `0x`. `magic` and `name` print as text without the NUL padding. With `flags` bit 0 set it also prints `title=` with the META title and `icon=set` or `icon=blank`, blank meaning all 128 icon bytes are 0. For a `ROBCO78` file it then prints `kind=` with `game`, `utility`, `data`, `audio`, `text` or `label`, or `unknown` for any other subtype. For a data item of at least `0x140` bytes it then prints the data block as `data_offset=`, `data_size=`, `data_format=`, `data_flags=` and `data_rate=`, in hex. The last line is `crc_ok=1` or `crc_ok=0`. Exits 0 if the header parses.

### verify

```
rimg.py verify FILE [--fat-size N] [--slot-base A --slot-size N] [--magic BOOT|ROM1|ROBCO78] [--abi-major N]
```

Runs validation steps 1 to 6. Step 2 also checks that the META flag matches the magic.

- Step 1 accepts any of the three magics, or only `--magic`.
- Step 3 compares with `--fat-size`, or with the file's own size if absent.
- Step 4 uses the slot from the subtype table, or `--slot-base` and `--slot-size`. A data item passes step 4 only without these two options.
- Step 5 uses the ABI major from the magic table, or `--abi-major`.

Prints `ok` or the `@RC` error name. The exit code is the error code from the table above, so 0 on success. A file shorter than `0x60` bytes gives `io`. Bad usage exits 64.

`tools/rimg.py` replaces `mkbootimg.py` and `sign_payload.py` from MFBootAgent. Images carry no signature.

## Sealing and packing

Sealing fills in the fields that only exist once the image is linked and writes the CRC. Packing wraps a raw payload into a complete image, then seals it. Two implementations follow these rules:

| Implementation | State |
|---|---|
| `seal()` and `pack()` in `tools/rimg.py`, behind the `seal` and `pack` commands | Exists |
| `rimg_seal()` and `rimg_pack()` in C, beside `rimg_validate()` | Exists, in `src/lib/rimg_seal.c`, with the signatures of [C functions](#c-functions) |
| `data_item()` in `tools/rimg.py`, behind the `data` command | Exists |
| `rimg_data()` in C, beside `rimg_seal()` in `src/lib/rimg_seal.c` | Exists |

Both give the same bytes for the same inputs and fail with the same code at the same step. The [test vectors](#test-vectors) prove it. The code is a `rimg_err_t` value and its `@RC` name, as in [Validation](#validation).

An implementation writes nothing when a step fails. It returns the whole sealed file when every step passes.

### Inputs

| Input | Type | Rule | Code when broken |
|---|---|---|---|
| Image, for seal | Bytes | The raw output of `objcopy` | See the steps |
| Payload, for pack | Bytes | Code linked for `load_addr + 0x60`, or `load_addr + 0x120` with META | See the steps |
| `name` | Text or absent | ASCII, 0 to 16 bytes. Absent leaves the header's `name` as it is. | `version` when not ASCII or longer than 16 bytes, as for a bad `title`: both are header and META text |
| `image_version` | `X.Y.Z` or absent | Exactly three parts, each one or more of the ASCII digits `0` to `9`. X at most 65535, Y and Z at most 255. Stored as `(X << 16) \| (Y << 8) \| Z`. | A usage error, before any step |
| `title` | Text or absent | ASCII, 0 to 64 bytes, no NUL. Stored NUL-padded to 64 bytes. | `version` |
| `icon` | File bytes and a format, or absent | See [Icon decoding](#icon-decoding) | See there |
| `magic`, for pack | `BOOT`, `ROM1` or `ROBCO78` | | `magic` |
| `subtype`, `load_addr`, `mem_size`, for pack | Integers | Each from 0 to `0xFFFFFFFF`. `mem_size` absent means the file size. | `bounds`, at pack step 2 |
| `abi_version`, for pack | `MAJOR.MINOR` or absent | Two parts, each one or more of the ASCII digits `0` to `9`, each at most 65535. Absent means the ABI major of the magic, minor 0. | A usage error, before any step |
| `meta`, for pack | Yes, no or absent | Absent follows the magic: yes for `ROM1` and `ROBCO78`, no for `BOOT` | See the steps |
| `entry`, for pack | Integer | Byte offset into the payload. Default 0. | `size`, at pack step 4 |
| Payload, for data | Bytes | The payload of the item, by the rules of its kind | See the steps |
| `subtype`, for data | Integer | 2, 3, 4 or 5 | `bounds`, at data step 1 |
| `rate`, for data | Integer or absent | Audio alone: 8000 or 37500. Absent means 8000. | `bounds`, at data step 2 |
| `loop`, for data | Yes or no | Audio alone | `bounds`, at data step 2 |

A usage error is not a `rimg_err_t` code. `rimg.py` exits 64 for it. The C functions take `image_version` and `abi_version` as numbers, so the caller parses the text and reports the error itself.

### Icon decoding

The icon is decoded before any other step. The decoding follows the `--icon` rules of [seal](#seal). The codes are:

| Case | Code |
|---|---|
| Format `raw`, or `auto` with a 128-byte file: the file is not 128 bytes | `size` |
| Format `pbm` with a 128-byte file | `io` |
| The file does not start with `P1` or `P4`, or its header does not parse. [Numbers in a PBM header](#numbers-in-a-pbm-header) gives the form of the width and the height. | `io` |
| The PBM is not 32x32 | `size` |
| `P4`: the height is not followed by one whitespace byte | `io` |
| `P4`: not exactly 128 bytes after that byte | `size` |
| `P1`: a character other than `0`, `1`, whitespace or a comment | `io` |
| `P1`: not exactly 1024 pixels | `size` |

The result is the 128 bytes of the META icon layout.

The size is a limit that a reader holds before it reads a pixel. A reader compares the width and the height with 32 as soon as it has read the header, and refuses any other value with `size`. It takes no size to reserve from the header: the result is always 128 bytes. What a reader keeps of the pixel data is bounded by the length of the file it was given, never by a number of the header. `tools/rimg.py`, `src/lib/rimg_seal.c` and RobCo-Studio read the icon this way.

How a PBM file is read, part by part. `tools/rimg.py` and `src/lib/rimg_seal.c` both read it this way:

| Part | Rule |
|---|---|
| The first two bytes | `P1` or `P4`. Anything else is `io`. |
| The first token | A first token that is exactly `P4` makes the file a `P4` file. Any other first token, such as `P1`, `P1x` or `P4x`, makes it a `P1` file, and its pixel data then decides. |
| Whitespace in the header | Four bytes: a space, a tab, a carriage return and a line feed |
| The byte after the height, in `P4` | One whitespace byte of the header. The height ends at such a byte, at a `#` or at the end of the file, so a `#` or the end of the file there is `io`. |
| Whitespace in `P1` pixel data | The four bytes of the header and two more: a vertical tab, `0x0B`, and a form feed, `0x0C`. The pixel data has no tokens, so those two can do no harm there. |
| A comment in `P1` pixel data | From a `#` to the next carriage return or line feed, or to the end of the file |
| A pixel in `P1` | Each byte `0` or `1` is one pixel. Pixels need no whitespace between them. `1` is a lit pixel. |
| Any other byte in `P1` pixel data | `io`, wherever it stands, also after 1024 pixels. The count of pixels is judged only when every byte has passed. |

#### Numbers in a PBM header

A PBM header is three tokens: the magic, the width and the height. In the header, whitespace is a space, a tab, a carriage return or a line feed, and a `#` starts a comment that runs to the next carriage return or line feed. A token is the bytes up to the next whitespace byte or `#`.

The width and the height each have exactly this form:

| Rule | Detail |
|---|---|
| Bytes | The ASCII digits `0` to `9`, bytes `0x30` to `0x39`, and nothing else |
| Length | 1 to 9 digits. Leading zeros count toward the length. |
| Value | The decimal number. Leading zeros are allowed and ignored: `032` and `0032` are 32, and `0` and `00` are 0. |
| A token in any other form | The header does not parse: `io` |
| A token in this form whose value is not 32 | `size` |

Nine digits fit a 32-bit integer, so an implementation in C or Rust reads the value with no overflow check.

These forms are refused with `io`, each because of one byte outside the set or one digit too many:

| Token | Why |
|---|---|
| `+32` | A sign |
| `-32` | A sign. The code is `io`, not `size`: the token is no number in this form. |
| `3_2` | A digit separator |
| `0x20`, `32.0`, `1e1` | A letter or a dot |
| A digit outside ASCII, such as U+FF13 | Not a byte from `0x30` to `0x39` |
| `0000000032` | Ten digits |
| `32` with a vertical tab, `0x0B`, or a form feed, `0x0C`, before or after it | Those two bytes are not whitespace in the header, so they are part of the token |
| An empty token, at the end of the file | No digit |

State: `tools/rimg.py` and `src/lib/rimg_seal.c` both follow this section. `_pbm_header()` in `rimg.py` checks each token with `ascii_digits()`, the check that `parse_version()` uses for its parts, and with the limit of 9 digits. Only then does it read the value with `int()`. Before this, `rimg.py` read both tokens with `int()` alone and differed in five cases:

| Token | `rimg.py` before | This section, and both tools now |
|---|---|---|
| `+32` | Read as 32, and the icon is accepted | `io` |
| `3_2` | Read as 32, and the icon is accepted | `io` |
| `-32` | `size` | `io` |
| `0000000032` | Read as 32, and the icon is accepted | `io` |
| `32` with a vertical tab or a form feed before or after it | Read as 32, and the icon is accepted: `int()` drops those bytes | `io` |

These vectors in `tests/vectors/rimg/` check the rule. Each vector is a seal of a program item with an icon in the `P1` form, whose header is `P1`, a line feed, the width, a space, the height and a line feed:

1. Vector `seal_err_icon_num_plus`: width `+32`, height `32`. Expect `io`.
2. Vector `seal_err_icon_num_minus`: width `-32`, height `32`. Expect `io`.
3. Vector `seal_err_icon_num_sep`: width `3_2`, height `32`. Expect `io`.
4. Vector `seal_err_icon_num_long`: width `0000000032`, height `32`. Expect `io`.
5. Vector `seal_err_icon_num_vt`: width `32` followed by the byte `0x0B`, then a space, height `32`. Expect `io`.
6. Vector `seal_err_icon_num_height`: width `32`, height `+32`. Expect `io`. It shows that the rule holds for both tokens.
7. Vector `seal_holo_icon_num_zeros`: width `032`, height `000000032`, which has nine digits. Expect `ok`, with the output of the same seal with `32` and `32`.

Vectors 1 to 5 are the five rows of the table before them. Vector 6 repeats the first row for the height, and vector 7 is a form that both tools always read. So the table has five rows and the list has seven vectors.

A third reader exists: RobCo-Studio decodes the icon of a project itself before it seals. It must follow this section like the two tools. State: it reads a width or a height with the number parser of its language. A leading `+` and a number of ten digits with leading zeros pass.

### Seal steps

| Step | Action | Code on failure |
|---|---|---|
| 1 | The image is at least `0x60` bytes. | `io` |
| 2 | Bits 27 to 24 of word 0 are `1010`, an ARM `b` with any condition. | `magic` |
| 3 | `magic` is one of the three magics. | `magic` |
| 4 | `hdr_version` is 1 and `hdr_size` is 64. | `version` |
| 5 | If `file_size` is 0, set it to the image length. Else it must equal the image length. | `size` |
| 6 | If `name` is given: every byte is below `0x80` and it is at most 16 bytes. Write it NUL-padded to all 16 bytes of the field. | `version` |
| 7 | If `image_version` is given, write it. | |
| 8 | If `title` or `icon` is given, `flags` bit 0 is set. | `version` |
| 9 | If `title` or `icon` is given, the image is at least `0x120` bytes. | `size` |
| 10 | Write the title into META bytes `0x00` to `0x3F` if given. Write the icon into META bytes `0x40` to `0xBF` if given. The other part stays as it is. | `version` for a bad title |
| 11 | Compute the CRC over the whole image with the `crc32` field read as zero, and write it. | |
| 12 | Run [validation](#validation) steps 1 to 6 on the result. Step 1 accepts the three magics. Step 3 compares with the image length. Step 4 uses the slot of the subtype from [Subtypes](#subtypes). Step 5 uses the ABI major of the magic. Step 2 also checks that `flags` bit 0 is set for `ROM1` and `ROBCO78` and clear for `BOOT`. | That step's code |

Seal never changes the stub, `flags`, `load_addr`, `mem_size`, `abi_version`, `subtype`, `reserved` or the code bytes. Step 12 catches what the startup code got wrong: an image of subtype 2 from the startup code of a program fails there with `bounds`, because its `load_addr` is not 0. Seal takes a finished data item as its input like any image: it sets the name, the title, the icon and the CRC.

### Pack steps

| Step | Action | Code on failure |
|---|---|---|
| 1 | `magic` is one of the three magics. | `magic` |
| 2 | `subtype`, `load_addr` and, if given, `mem_size` are each from 0 to `0xFFFFFFFF`, checked in that order. | `bounds` |
| 3 | Resolve `meta`. Without META, a `title` or `icon` is refused. | `version` |
| 4 | `entry` is at least 0 and a multiple of 4, and `entry + 4` is at most the payload length. An empty payload always fails here. | `size` |
| 5 | The code offset is `0x60`, plus `0xC0` with META. The file size is the code offset plus the payload length. | |
| 6 | Start from that many zero bytes. Word 0 is `0xEA000000 \| (((code offset + entry - 8) >> 2) & 0x00FFFFFF)`, a `b` to the entry. A target more than 32 MiB away fails. | `version` |
| 7 | Write the header: the magic, `hdr_version` 1, `hdr_size` 64, `flags` 1 with META or 0 without, `load_addr`, `file_size`, `mem_size` or the file size, `crc32` 0, `abi_version`, `image_version` or 0, `subtype`, 16 NUL bytes of `name`, `reserved` 0. The META block stays zero. | |
| 8 | Copy the payload to the code offset. | |
| 9 | Seal the result with `name`, `title` and `icon` and no `image_version`, by the seal steps. | That step's code |

`rimg.py pack` on the command line checks `entry` before step 1 and exits 64, a usage error, where the function returns `size`. The C function returns `size`.

Seal never writes `abi_version`, and a Studio build does not pack. The startup code writes the project's target ABI into the header when it is compiled. See [Startup code](./SDK_PACKAGE.md#startup-code).

### Data steps

The icon is decoded first, as for seal and pack.

| Step | Action | Code on failure |
|---|---|---|
| 1 | `subtype` is 2, 3, 4 or 5. | `bounds` |
| 2 | For audio, `rate` is 8000 or 37500, and an absent `rate` is 8000. For another kind, `rate` is absent and `loop` is no. | `bounds` |
| 3 | The payload is 1 to `0x7FFFFEBF` bytes long, so `file_size` is at most `0x7FFFFFFF`. An audio payload is at least `rate` bytes. A text payload is at most 32768 bytes. A label payload is at most 2048 bytes. | `size` |
| 4 | A text payload holds only the bytes of [Text payload](#text-payload). A label payload passes the three checks of [The label of a tape](#the-label-of-a-tape). | `io` |
| 5 | The file size is `0x140` plus the payload length. Start from that many zero bytes. Word 0 is `0xEAFFFFFE`. | |
| 6 | Write the header: magic `ROBCO78`, `hdr_version` 1, `hdr_size` 64, `flags` 1, `load_addr` 0, `file_size`, `mem_size` equal to it, `crc32` 0, `abi_version` with the ABI major of the magic and minor 0, `image_version` or 0, `subtype`, 16 NUL bytes of `name`, `reserved` 0. The META block stays zero. | |
| 7 | Write the data block: `data_offset` `0x140`, `data_size` the payload length, `format` 0, `flags` 1 for an audio item that loops and 0 otherwise, `rate` for audio and 0 otherwise, `reserved` zero. | |
| 8 | Copy the payload to `0x140`. | |
| 9 | Seal the result with `name`, `title` and `icon` and no `image_version`, by the seal steps. | That step's code |

`rimg.py data` on the command line checks more before step 1: a `--kind` or a `--rate` outside its list, a missing `--name`, and `--rate` or `--loop` with a kind other than audio. It exits 64, a usage error, where the function returns `bounds`.

Pack is no way to build a data item: it writes a branch into code.

### C functions

`rimg_seal()` and `rimg_pack()` follow the steps above. Their declarations go into `include/robco/rimg.h`, beside `rimg_validate()`. Their code goes into a new file, `src/lib/rimg_seal.c`, beside `src/lib/rimg.c`, so a program that only validates links no sealing code. They touch no hardware. These are their declarations:

```c
/* Icon file formats, as rimg.py --icon-format. */
typedef enum rimg_icon_format {
    RIMG_ICON_AUTO = 0,     /* 128 bytes is raw, any other length is PBM */
    RIMG_ICON_RAW  = 1,     /* exactly 128 bytes in the META layout */
    RIMG_ICON_PBM  = 2,     /* a 32x32 PBM, P1 or P4 */
} rimg_icon_format_t;

/*
 * Seal inputs. A NULL pointer, or a has_ flag of 0, is an absent input.
 *   name           NUL-terminated text.
 *   image_version  (X << 16) | (Y << 8) | Z, already parsed by the caller.
 *   title          NUL-terminated text.
 *   icon           The icon file's bytes, icon_len of them. The function
 *                  decodes them by icon_format before any step.
 */
typedef struct rimg_seal_opts {
    const char        *name;
    int                has_image_version;
    uint32_t           image_version;
    const char        *title;
    const uint8_t     *icon;
    size_t             icon_len;
    rimg_icon_format_t icon_format;
} rimg_seal_opts_t;

/*
 * Pack inputs. seal holds name, image_version, title and icon. Pack writes
 * image_version into the header at step 7, 0 when absent, and seals with
 * the rest. The numbers are signed and 64 bits wide so that step 2 and
 * step 4 see a value out of range, as rimg.py does.
 *   magic        NUL-terminated: "BOOT", "ROM1" or "ROBCO78".
 *   abi_version  (MAJOR << 16) | MINOR. Absent: the ABI major of the magic, minor 0.
 *   meta         -1 follows the magic, 0 no META block, 1 a META block.
 */
typedef struct rimg_pack_opts {
    rimg_seal_opts_t seal;
    const char      *magic;
    int64_t          subtype;
    int64_t          load_addr;
    int              has_mem_size;
    int64_t          mem_size;
    int              has_abi_version;
    uint32_t         abi_version;
    int              meta;
    int64_t          entry;
} rimg_pack_opts_t;

/*
 * Seals the len bytes at image into out, which holds len bytes and does
 * not overlap image. Runs icon decoding, then seal steps 1 to 12.
 * Returns RIMG_OK, or the code of the first failed step. On a failure the
 * bytes of out are undefined and the caller writes no file.
 * A NULL image, opts or out returns RIMG_E_IO before any step.
 */
int rimg_seal(const void *image, size_t len, const rimg_seal_opts_t *opts, void *out);

/*
 * Packs payload_len bytes into out, which holds out_cap bytes and does not
 * overlap payload. Runs icon decoding, then pack steps 1 to 9, with the
 * size and capacity checks below at step 5.
 * Returns RIMG_OK and sets *out_len to the image length, or the code of
 * the first failed check. On a failure *out_len is 0 and the bytes of out
 * are undefined. A NULL opts, out or out_len, a NULL payload with a
 * non-zero payload_len, or a meta other than -1, 0 or 1, returns
 * RIMG_E_IO before any step. *out_len is 0 then too, if out_len is not NULL.
 */
int rimg_pack(const void *payload, size_t payload_len, const rimg_pack_opts_t *opts,
              void *out, size_t out_cap, size_t *out_len);
```

`rimg_data()` follows the [data steps](#data-steps). It lives in `src/lib/rimg_seal.c` too.

```c
/*
 * Data item inputs. seal holds name, image_version, title and icon, as for
 * pack. The numbers are signed and 64 bits wide so that steps 1 and 2 see
 * a value out of range.
 *   subtype   RIMG_HOLO_DATA, RIMG_HOLO_AUDIO, RIMG_HOLO_TEXT or RIMG_HOLO_LABEL.
 *   rate      Audio alone: 8000 or 37500. Absent: 8000.
 *   loop      Audio alone: a value other than 0 sets RIMG_DATA_FLAG_LOOP.
 */
typedef struct rimg_data_opts {
    rimg_seal_opts_t seal;
    int64_t          subtype;
    int              has_rate;
    int64_t          rate;
    int              loop;
} rimg_data_opts_t;

/*
 * Builds a data item from payload_len bytes into out, which holds out_cap
 * bytes and does not overlap payload. The item is payload_len + 0x140
 * bytes. Runs icon decoding, then data steps 1 to 9. At step 5 an out_cap
 * below the item length gives RIMG_E_IO.
 * Returns RIMG_OK and sets *out_len to the item length, or the code of the
 * first failed check. On a failure *out_len is 0 and the bytes of out are
 * undefined. A NULL opts, out or out_len, or a NULL payload with a non-zero
 * payload_len, returns RIMG_E_IO before any step. *out_len is 0 then too,
 * if out_len is not NULL.
 */
int rimg_data(const void *payload, size_t payload_len, const rimg_data_opts_t *opts,
              void *out, size_t out_cap, size_t *out_len);
```

`rimg_data()` writes an item of exactly `payload_len + 0x140` bytes. A buffer that is too small fails at step 5, after the checks of steps 1 to 4, so their codes come first. The C function reads the label with `ini_parse()` of `ini.h`. `rimg.py` holds a port of that parser, and the vectors keep the two alike.

An `icon_format` outside the enum returns `RIMG_E_IO`, as an unknown `--icon-format` does in `rimg.py`.

`rimg_pack()` writes an image of exactly this many bytes:

| META block, as resolved at step 3 | Image length |
|---|---|
| No | `payload_len + 0x60` |
| Yes | `payload_len + 0x120` |

Step 3 resolves `meta` from the options alone: 1 means yes, 0 means no, and -1 means yes for `ROM1` and `ROBCO78` and no for `BOOT`. A caller computes the length by this rule before it allocates. No call returns it. The other headers in `include/robco/` state sizes as rules and take no NULL buffer as a size query, so `rimg.h` does the same.

Step 5 runs two checks, in this order, after steps 1 to 4 pass:

1. `payload_len` is at most `0xFFFFFFFF` minus the code offset, so the length fits the 32-bit `file_size`. Else the code is `RIMG_E_SIZE`. The C function compares `payload_len` with that difference and never adds first, so the sum cannot wrap on a 32-bit target. `rimg.py` cannot build such a payload, and no vector covers this case.
2. `out_cap` is at least the image length. Else the code is `RIMG_E_IO`. A larger `out_cap` is fine: the function writes only the image length and reports it in `*out_len`.

So a buffer that is too small fails after the checks of steps 1 to 4, and their codes come first. `rimg_seal()` has no capacity check: `out` holds `len` bytes, and seal step 5 fails with `RIMG_E_SIZE` when `len` is above `0xFFFFFFFF`, since `file_size` cannot equal it.

Either function may write into `out` before a later step fails. The caller then treats `out` as garbage and writes no file.

Both functions decode the PBM themselves. A C host test then runs every vector as it stands: it reads the `icon` file named in `vectors.ini` and passes its bytes with its `icon_format`. The caller parses only `image_version` and `abi_version`, by the rules of [Inputs](#inputs). It maps the other keys straight to the options: `meta` `yes` to 1, `no` to 0 and absent to -1, a quoted empty `name` or `title` to an empty text, not NULL, and each number to its `int64_t` field. It sizes `out` by the rule above, or by the input length for seal, and compares `*out_len` bytes of `out` with `output`, or the code with `expect`.

## Test vectors

`tests/vectors/rimg/` holds the vectors that every sealer must reproduce byte for byte.

| File | Content |
|---|---|
| `vectors.ini` | One section per vector |
| `*.in` | The input of each vector: an image for seal, a payload for pack and for data |
| `*.out` | The expected output of each vector that succeeds |
| `icon_*` | Icon files that vectors name |
| `generate.py` | Writes every other file |

`vectors.ini` is INI text in the syntax of [`ini.h`](../guide/api/buses.md#configuration-files-inih), so a C host test reads it with the library's own parser. Each section is `[vector ID]`. Its keys:

| Key | Meaning |
|---|---|
| `op` | `seal`, `pack` or `data` |
| `input` | The input file, in the same folder |
| `magic`, `subtype`, `load_addr`, `mem_size`, `entry` | Pack inputs. Numbers are C literals, decimal or `0x` hex. A data vector has `subtype` alone of these. |
| `name`, `image_version`, `abi_version`, `title` | Inputs as text. A quoted empty value is an empty text, which is not the same as an absent key. |
| `meta` | `yes` or `no`. Absent follows the magic. |
| `icon`, `icon_format` | The icon file and its format. `icon_format` absent means `auto`. |
| `rate` | Data input: the rate of an audio item, a C literal. Absent is an input that is not given. |
| `loop` | Data input: `yes` sets the loop flag. Absent means no. |
| `expect` | `ok` or the `@RC` name of the code |
| `output` | The expected file. Present only when `expect` is `ok`. |

A key that is absent is an input that is not given. A vector that expects a failure expects that code and no output.

`generate.py` builds every input byte by byte and runs it through `tools/rimg.py`, which writes the outputs and the codes. `tests/tools/test_rimg_vectors.py` checks three things:

1. `tools/rimg.py` gives every expected output and code.
2. `generate.py` run again writes the same files, byte for byte.
3. The `seal`, `pack` and `data` commands give the same bytes as the functions for every vector that succeeds.

A change to `rimg.py` that changes a vector is a change to this spec. The vectors cover each code a sealer returns: `io`, `magic`, `version`, `size`, `bounds` and `abi`. Seal computes the CRC, so it never returns `crc`.

### Data item vectors

29 vectors with `op = data` check the [data steps](#data-steps). Each one names its kind in `subtype`.

`tools/rimg.py` and `rimg_data()` both give every one of them.

These build an item. Expect `ok`:

1. Vector `data_raw`: program data of one byte. The smallest data item, `0x141` bytes.
2. Vector `data_raw_full`: program data of 64 bytes with a name, an image version, a title and a `P1` icon. It shows that the header fields and the META block work as for a program.
3. Vector `data_audio_8000`: audio of 8000 bytes with no `rate`. The rate field holds 8000 and the flags field 0. One second is the shortest payload.
4. Vector `data_audio_hi_loop`: audio of 37500 bytes with `rate` 37500 and `loop`. The rate field holds 37500 and the flags field 1.
5. Vector `data_text`: a text with a tab, a line feed, a carriage return before a line feed, and no line end on its last line.
6. Vector `data_text_max`: a text of 32768 bytes, the largest one.
7. Vector `data_label`: the label of the example in [The label of a tape](#the-label-of-a-tape), with a title and a `P4` icon.
8. Vector `data_label_min`: a label that holds `version = 1` and nothing else.
9. Vector `data_label_later`: a label with `version = 2`, a `start` that is no file name and two keys that name one file. The tool checks its syntax alone.
10. Vector `data_label_max`: a label of 2048 bytes, the largest one.

These fail:

11. Vector `data_err_icon_first`: `subtype` 9 and a 16x16 icon. Expect `size`. The icon is decoded before step 1.
12. Vector `data_err_kind_program`: `subtype` 1. Expect `bounds`. A program is no data item.
13. Vector `data_err_kind_6`: `subtype` 6. Expect `bounds`.
14. Vector `data_err_rate`: audio with `rate` 44100. Expect `bounds`.
15. Vector `data_err_rate_text`: an empty text with `rate` 8000. Expect `bounds`. Step 2 comes before step 3.
16. Vector `data_err_loop_label`: a label with `loop`. Expect `bounds`.
17. Vector `data_err_empty`: program data of no byte. Expect `size`.
18. Vector `data_err_audio_short`: audio of 7999 bytes at 8000 Hz. Expect `size`.
19. Vector `data_err_audio_short_hi`: audio of 8000 bytes at 37500 Hz. Expect `size`. One second is `rate` bytes, not 8000.
20. Vector `data_err_text_long`: a text of 32769 bytes whose last byte is `0x80`. Expect `size`. Step 3 comes before step 4.
21. Vector `data_err_text_high`: a text with the bytes `0xC3 0xA9`. Expect `io`.
22. Vector `data_err_text_ctrl`: a text with the byte `0x07`. Expect `io`.
23. Vector `data_err_text_cr`: a text with a carriage return that no line feed follows. Expect `io`.
24. Vector `data_err_label_long`: a label of 2049 bytes. Expect `size`.
25. Vector `data_err_label_syntax`: a label with a line that is no section, no key and no comment. Expect `io`.
26. Vector `data_err_label_start`: a label whose `start` is `INTRO.TXT`. Expect `io`.
27. Vector `data_err_label_item`: a label whose key `1` names `TOOLONGNAME.HTP`. Expect `io`.
28. Vector `data_err_label_twice`: a label whose keys `1` and `2` name `SIDE_A.HTP` and `side_a.htp`. Expect `io`. Names compare without case.
29. Vector `data_err_name_17`: a name of 17 bytes. Expect `version`, the code of seal step 6.
