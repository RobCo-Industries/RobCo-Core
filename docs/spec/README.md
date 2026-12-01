# Specifications

These files are the contracts for RobCo-Core and every repo built on it. Code follows them. A change to a contract changes the file first.

| File | Covers | Status |
|---|---|---|
| [BOARD_SUPPORT.md](./BOARD_SUPPORT.md) | Boards, runtime detection, UART, `config.txt`, startup sequence | stable |
| [MEMORY_MAP.md](./MEMORY_MAP.md) | Address ranges for both chains, lore vs real numbers | stable |
| [IMAGE_FORMAT.md](./IMAGE_FORMAT.md) | The `rimg` format, validation order, SD card files, `tools/rimg.py`, sealing and packing rules with test vectors, item kinds, data items and the label of a tape | stable |
| [BOOT_PROTOCOL.md](./BOOT_PROTOCOL.md) | Stage loading, register handoff, entry API, boot info, `@RC` markers, failure handling | stable |
| [PIPOS_ABI.md](./PIPOS_ABI.md) | Pip-OS entry state, syscalls, display, saves, sandbox, SDK | draft |
| [TESTING.md](./TESTING.md) | Test layers, QEMU boot methods, `boot.json`, canary suite, SD images, CI, hardware checklists | stable |
| [STUDIO_PROJECT.md](./STUDIO_PROJECT.md) | The Studio project files `robco.toml` and `robco.lock` | draft |
| [SDK_PACKAGE.md](./SDK_PACKAGE.md) | SDK packages, `sdk.json`, `flags.json`, the cache and what it records, the runner ROM and the key of a run, the firmware pins, the `templates` package, the SDK index, tool archives, version and hash rules | draft |
| [SFX_MODEL.md](./SFX_MODEL.md) | Sound effect models, the synthesis that renders them, the checks and `tools/sfx_table.py` | draft |
| [STUDIO_CLI.md](./STUDIO_CLI.md) | The `robco` command: its commands, output streams, JSON lines, exit codes and the order of checks, the one list of steps of `update`, `build`, `run` and `test`, the simulator card, what ends a run, scenario files and the golden images that every board shares | draft |

Spots marked "pending hardware validation" may change after tests on real boards.

## What the code implements

Each table lists the parts of one document. "Implemented" means the code in this repo does it today. "Specified" means the document defines it and no code does it yet.

### BOARD_SUPPORT.md

| Part | State |
|---|---|
| Startup sequence in `src/arch/start.S` | Implemented |
| MIDR detection, `board_get()` | Implemented |
| Mailbox board revision, ARM memory and UART clock | Implemented |
| PL011 console, pin mux and divisor | Implemented |
| `mmio_probe()` | Implemented |
| System timer, `timer_*()` | Implemented |
| Interrupt controller, `irq_*()` | Implemented |
| Periodic tick on timer channel 1, `tick_*()` | Implemented |
| GPIO functions, levels and pulls | Implemented |
| Reboot and halt through the PM watchdog | Implemented |
| Hardware RNG | Implemented |
| Framebuffer through the mailbox, `fb_*()` | Implemented |
| 8x16 font and screen console, `console_*()` | Implemented |
| `unsupported board` report on BCM2711: `ev=error code=unsupported_board`, then halt, in `src/board/board.c` | Implemented |
| Board name from the revision code | Specified |
| Mini UART driver, `uart_mini_*()`, used by the input script backend in QEMU | Implemented |
| Mini UART maintenance port on hardware | Specified |
| SD card on EMMC, `sd_*()`, with the pin routing for WiFi boards | Implemented, pending hardware validation |
| SD card on SDHOST | Specified |
| Default pins for I2C, SPI and audio | Implemented |
| Input from GPIO buttons, a dial and serial lines, `input_*()` | Implemented, pending hardware validation |
| PWM audio with a trace backend, `audio_*()` | Implemented, pending hardware validation |
| I2C, SPI, DS1307, DS1338 and DS3231 RTC | Implemented, pending hardware validation |
| Pip-Boy controls: the pin of each control, the mode selector's wiring and what Pip-OS reads from the expander | Specified here. Pip-OS implements it in its own repository, pending hardware validation. |

### MEMORY_MAP.md

| Part | State |
|---|---|
| Per-image `.stack` section and `mem_size` | Implemented |
| QEMU firmware stub range | Implemented |
| `__heap_start` and the heap allocator, `k_malloc()` | Implemented |
| Slot end checked at link time with `ROBCO_SLOT_END` | Implemented |
| Heap regions within the map, `robco_heap_slot()` and `robco_heap_high()` | Implemented |
| MMU with an identity map and memory types per region, `mmu_*()` | Implemented, pending hardware validation |
| Cache maintenance for buffers shared with the GPU, `cache_*()` | Implemented, pending hardware validation |
| Slot bounds checked by `rimg_validate()` and `tools/rimg.py` | Implemented |
| Handoff range: boot info at `0x00100000`, DTB or ATAGS copy at `0x00101000` | Implemented |

### IMAGE_FORMAT.md

| Part | State |
|---|---|
| Branch stub and `rimg_header_t` emitted by `start.S` | Implemented |
| Magic and subtype constants in `rimg.h` | Implemented |
| META block | Implemented |
| CRC-32 function, `crc32()` | Implemented |
| Image CRC check, validation, `rimg_err_t`, `rimg_validate()` | Implemented |
| `tools/rimg.py` `seal`, `info` and `verify` | Implemented |
| Sealing every image in `mk/robco.mk` | Implemented |
| Firmware download with pinned hashes, `tools/fetch_firmware.sh`, and boot directory, `tools/mkbootdir.sh` | Implemented |
| Filling the META block in `tools/rimg.py` | Implemented |
| Loading images from the SD card, `loader_load()` | Implemented, pending hardware validation |
| Sealing and packing rules in `tools/rimg.py` | Implemented |
| The form of a number in a PBM header | Implemented in `tools/rimg.py` and in C, checked by seven vectors |
| Seal and pack test vectors in `tests/vectors/rimg/`, checked against `tools/rimg.py` | Implemented |
| `rimg_seal()` and `rimg_pack()` in C, checked against every vector by `tests/host/test_rimg_seal.c` | Implemented |
| Item kinds 2 to 5, the data item layout and the data block, `rimg_data_t` | Implemented |
| Validation steps 3 and 4 for a data item | Implemented |
| The label of a tape and the rule for unknown kinds | Implemented |
| `tools/rimg.py data`, the kind lines of `info`, and `rimg_data()` in C | Implemented |
| Data item test vectors in `tests/vectors/rimg/`, checked against `tools/rimg.py` and by `tests/host/test_rimg_seal.c` | Implemented |

### BOOT_PROTOCOL.md

| Part | State |
|---|---|
| `robco_main(void)`, `robco_boot_args()`, `board_get()` | Implemented |
| `ev=exception` marker | Implemented |
| Boot info block: `robco_bootinfo_t`, trust rule, `bootinfo_get()` | Implemented |
| Register handoff, `robco_handoff()`, including turning the MMU and caches off | Implemented |
| DTB and ATAGS copy, `bootinfo_copy_fw_blob()` | Implemented |
| Stage loading from the SD card with fallback, `loader_load_fallback()`, in `examples/chain1` | Implemented, pending hardware validation |
| `BOOT.CFG` | Specified |
| `mount`, `load`, `fallback`, `error`, `shell`, `halt` and `jump` markers and the RETROS-BIOS failure rows, in `examples/chain1` | Implemented |
| Emergency shell, a job of each stage | Specified |
| Other `@RC` events | Specified |

### PIPOS_ABI.md

| Part | State |
|---|---|
| Everything | Specified |
| Hiding calls newer than `PIPOS_ABI_TARGET` in the SDK headers | Specified |
| The `ABI` variable of `pipos-app.mk` | Specified |
| ABI 1.6: the four sound kinds, their levels and the calls `sound_kind`, `sound_level` and `sound_store` | Specified |
| ABI 1.6: `volume` as the master for a ROM and as a trim for a holotape | Specified |
| ABI 1.6: one gain per play, the square law of the four levels and a level change with no click | Specified |
| ABI 1.6: the stored levels in `/PIPBOY/PIPOS.SET` and the `ev=levels` marker | Specified |
| ABI 1.6: the `gain` field of a start line and the `op=gain` line of the audio trace | Implemented |
| ABI 2.0: the input contract, with `read_mode`, `read_dial` by dial, the long push and the click, `PIP_EV_MODE` and `PIP_EV_SYSTEM` | Specified |
| ABI 2.0: the system controls, with the volume wheel, the three screen states, the halt by the power button and `PIP_HW_CONTROLS` | Specified |
| ABI 2.0: a new position of the mode selector ends a holotape, and `holo_launch` returns `-PIP_ECANCELED` | Specified |
| ABI 2.0: the `[input]` keys of `PIPOS.CFG` and a target of major 2 in the SDK | Specified |
| ABI 2.0: the item kinds 3 to 5, `holo_open`, `file_seek`, dead handles and `PIP_HOLO_EV_AT_BOOT` | Specified |

Pip-OS, in its own repository, implements ABI 2.0. Its controls have run in QEMU only. A row above says "Specified" because no code of this repository does that part. The image code and `tools/rimg.py` of this repository take ABI major 2 for `ROM1` and `ROBCO78` images, see [Magics](./IMAGE_FORMAT.md#magics).

### TESTING.md

| Part | State |
|---|---|
| Canary suite | Implemented |
| Firmware stub and `boot()` | Implemented |
| `sdimage.py` | Implemented |
| Serial tests in `tests/target/` | Implemented |
| Host tests for klibc, CRC-32, the allocator, `rimg_validate()`, the stage loader, the boot info, the tick conversion, partitions, the file system, input, audio, date and time and INI | Implemented |
| Tool tests, including the file system against mtools | Implemented |
| Input tests over the console and script backends | Implemented |
| Target tests with an SD image, the RTC model and the SPI flash | Implemented |
| Unit tests for `tools/rimg.py` | Implemented |
| Two-stage chain boot in QEMU, also from an SD image with fallback | Implemented |
| Console grid dump and a screendump golden | Implemented |
| Fault tests: bad magic, bad CRC, out-of-slot images and a missing next stage in the chain, an undefined instruction in `hello`, MMU faults | Implemented |
| Game logic and UI host tests, file fault tests | Specified |
| `expect.py`, `screen.py`, `inputs.py` | Specified |
| Reusable workflow for sibling repos | Implemented |
| Nightly run, `.github/workflows/nightly.yml` and `tools/nightly/` | Implemented |
| `boot.json` and its writer in the harness, `tests/harness/bootjson.py` | Implemented |

### STUDIO_PROJECT.md

| Part | State |
|---|---|
| Everything. No tool reads or writes these files yet. | Specified |

### SDK_PACKAGE.md

| Part | State |
|---|---|
| Everything. No package or index is built yet. | Specified |
| The runner ROM, `RUNNER.CFG`, the key of a run and the runner's markers | Specified |
| The `templates` package, `templates.json` and the `holotape-c` template | Specified |

### STUDIO_CLI.md

| Part | State |
|---|---|
| Everything. No code in this repo implements it. | Specified |

### SFX_MODEL.md

| Part | State |
|---|---|
| The model format, the synthesis, the checks and the commands in `tools/sfx_table.py` | Implemented |
