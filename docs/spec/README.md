# Specifications

These files are the contracts for RobCo-Core and every repo built on it. Code follows them. A change to a contract changes the file first.

| File | Covers | Status |
|---|---|---|
| [BOARD_SUPPORT.md](./BOARD_SUPPORT.md) | Boards, runtime detection, UART, `config.txt`, startup sequence | stable |
| [MEMORY_MAP.md](./MEMORY_MAP.md) | Address ranges for both chains, lore vs real numbers | stable |
| [IMAGE_FORMAT.md](./IMAGE_FORMAT.md) | The `rimg` format, validation order, SD card files, `tools/rimg.py`, sealing and packing rules with test vectors, item kinds, data items, the label of a tape and the stored tapes of a terminal | stable |
| [BOOT_PROTOCOL.md](./BOOT_PROTOCOL.md) | Stage loading, firmware entry, handoff and launch, the one table of the state at entry, entry API, boot info, `@RC` markers and whose line each one is, failure handling | stable |
| [PIPOS_ABI.md](./PIPOS_ABI.md) | Pip-OS entry state, syscalls, display, saves, sandbox, SDK | draft |
| [TESTING.md](./TESTING.md) | Test layers, QEMU boot methods, `boot.json`, canary suite, SD images, CI, hardware checklists | stable |
| [STUDIO_PROJECT.md](./STUDIO_PROJECT.md) | The Studio project files, the manifest `NAME.robco` and `robco.lock`, with the path and name rules of a project | draft |
| [SDK_PACKAGE.md](./SDK_PACKAGE.md) | SDK packages, who each rule binds, the archive, the one definition of a name with plain names, portable names and the case rule, the limits, `sdk.json`, `flags.json` and the closed lists a tool accepts, the cache and what it records, the runner ROM and the key of a run, the firmware pins, the `templates` package, what the files of a template must hold and its one check, the SDK index, tool archives, version and hash rules, the package checker, and the licences of each package | draft |
| [SFX_MODEL.md](./SFX_MODEL.md) | Sound effect models, the synthesis that renders them, the checks and `tools/sfx_table.py` | draft |
| [STUDIO_CLI.md](./STUDIO_CLI.md) | The `robco` command: its commands and options, `robco --version`, output streams, JSON lines, exit codes, the closed table of error codes and the order of checks, `robco new` and what it leaves, the one list of steps of `update`, `build`, `run` and `test`, what one command leaves for the next, what a build writes and deletes, the simulator card, what ends a run, scenario files and the golden images that every board shares, and `robco card check` and `robco card boot`, which judge the card image of a suite release | draft |

Spots marked "pending hardware validation" may change after tests on real boards.

## What the code implements

Each table lists the parts of one document. "Implemented" means the code in this repo does it today. "Specified" means the document defines it and no code of this repo does it. Where another repository of the suite does it, the row says so.

A sentence that starts with "State" in these documents, and a row below that names another repository, says what the default branch of that repository does. They were read at RobCo-Studio `a4d4ac7`, Pip-OS `da00306` and RobCo-Reel `14734d3`. The states of the two card commands and of the stored tapes of a terminal were read later, at RobCo-Studio `1ea0411` and UOS `b45f0e5`. The state of rescue start in Deitrix was read at Deitrix `104b19f`. The states of the manifest's file name, of the checks of `robco new` and of the template's manifest were read at RobCo-Studio `2cd0936`, RobCo-Reel `c0eb647` and Deitrix `dc207bb`. The state of the files of a template was read at RobCo-Studio `163704d`. The marker tables of `BOOT_PROTOCOL.md` were compared with RETROS-BIOS `889dcfa`, MFBootAgent `12b67bf`, UOS `a27b016`, Pip-OS `aea67c6` and Deitrix `c7b987d`.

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
| Stored tapes of a terminal, folders inside `/UOS/HOLO` | Specified. UOS implements them, and `robco card check` of RobCo-Studio judges them. |
| `tools/rimg.py data`, the kind lines of `info`, and `rimg_data()` in C | Implemented |
| Data item test vectors in `tests/vectors/rimg/`, checked against `tools/rimg.py` and by `tests/host/test_rimg_seal.c` | Implemented |

### BOOT_PROTOCOL.md

| Part | State |
|---|---|
| `robco_main(void)`, `robco_boot_args()`, `board_get()` | Implemented |
| `ev=exception` marker | Implemented |
| Boot info block: `robco_bootinfo_t`, trust rule, `bootinfo_get()` | Implemented |
| Register handoff, `robco_handoff()`, including turning the MMU and caches off | Implemented |
| The table of the state at entry: firmware entry, the firmware stub, handoff and launch | Specified. The stub, handoff and launch columns were read from the code. The firmware column cannot be verified in code, and only `entry_mode=svc` on a Zero W 1.1 was seen on a board. |
| DTB and ATAGS copy, `bootinfo_copy_fw_blob()` | Implemented |
| Stage loading from the SD card with fallback, `loader_load_fallback()`, in `examples/chain1` | Implemented, pending hardware validation |
| `BOOT.CFG` | Specified |
| `mount`, `load`, `fallback`, `error`, `shell`, `halt` and `jump` markers and the RETROS-BIOS failure rows, in `examples/chain1` | Implemented |
| Emergency shell, a job of the stage that has one | Specified. RETROS-BIOS has one. |
| Other `@RC` events | Specified. Who prints each listed event was compared with the code of RETROS-BIOS, MFBootAgent, UOS, Pip-OS and Deitrix. The keys were compared for the rows that the "Must emit" table and the nightly run name. The stages print more events than the table lists. |
| The lines around a firmware entry, a handoff and a launch, in "Whose line a marker is" | Specified. Read from the same code. The `exception` line of a stage after its `jump` comes from `robco_handoff()` and `start.S` alone: no test produces it. |
| The three exchanges of "Console input a tool may rely on" | Specified. Read from RETROS-BIOS `889dcfa`, UOS `a27b016`, Pip-OS `7b34d77` and Deitrix `5210844`. No test sends the UOS login or the character `2` to Deitrix on the PL011. |

### PIPOS_ABI.md

| Part | State |
|---|---|
| Everything | Specified |
| Hiding calls newer than `PIPOS_ABI_TARGET` in the SDK headers | Specified |
| The `ABI` variable of `pipos-app.mk` | Specified |
| The four sound kinds, their levels and the calls `sound_kind`, `sound_level` and `sound_store` | Specified |
| `volume` as the master for a ROM and as a trim for a holotape | Specified |
| One gain per play, the square law of the four levels and a level change with no click | Specified |
| The stored levels in `/PIPBOY/PIPOS.SET` and the `ev=levels` marker | Specified |
| The `gain` field of a start line and the `op=gain` line of the audio trace | Implemented |
| The input contract, with `read_mode`, `read_dial` by dial, the long push and the click, `PIP_EV_MODE` and `PIP_EV_SYSTEM` | Specified |
| The system controls, with the volume wheel, the three screen states, the halt by the power button and `PIP_HW_CONTROLS` | Specified |
| A new position of the mode selector ends a holotape, and `holo_launch` returns `-PIP_ECANCELED` | Specified |
| The `[input]` keys of `PIPOS.CFG` and a target of major 1 in the SDK | Specified |
| Hang recovery: the hang rule, the restart by a long hold of the power button, the hardware watchdog behind `[watchdog] hardware`, the `[watchdog]` keys, `power_restart_ms` and `ev=reset` | Specified. Pip-OS implements it. |
| Rescue start: the rescue screen, its three rows and `PIP_START_DEFAULTS` of `start_flags` | Specified. Pip-OS implements it. Deitrix reads `PIP_START_DEFAULTS` and starts from its defaults. |
| The item kinds 3 to 5, `holo_open`, `file_seek`, dead handles and `PIP_HOLO_EV_AT_BOOT` | Specified |

Pip-OS, in its own repository, implements ABI 1.0. Its controls have run in QEMU only. A row above says "Specified" because no code of this repository does that part. The image code and `tools/rimg.py` of this repository take ABI major 1 for `ROM1` and `ROBCO78` images, see [Magics](./IMAGE_FORMAT.md#magics).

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
| Nightly run, `.github/workflows/nightly.yml` and `tools/nightly/` | Implemented. The job `studio`, which runs RobCo-Studio's `robco card check` and `robco card boot` on the cards, has not run on GitHub yet. `tools/nightly/studio_cards.py` passed on the cards of a green night on a Mac. |
| `boot.json` and its writer in the harness, `tests/harness/bootjson.py` | Implemented |
| The closed forms of `boot.json`: the names, the arguments and who holds them | Specified. The checker holds them. RobCo-Studio does not hold them yet. |

### STUDIO_PROJECT.md

| Part | State |
|---|---|
| The manifest, and `robco.lock` as `robco build` reads and writes it | Specified. RobCo-Studio implements it. |
| The manifest's file name `NAME.robco`, `project: many` and `manifest: file` | Specified. RobCo-Studio implements it in `robco build`, `robco new` and the window. |
| `robco update` | Specified |
| Plain names in the paths of a manifest and in the files a pattern matches, the spelling rule for folders and for the icon, device names refused as a project name, `target.abi` with no leading zero | Specified. RobCo-Studio holds none of the four yet. Of the path rules it holds 1, 2, 3, 5 and 7. |

### SDK_PACKAGE.md

| Part | State |
|---|---|
| The `pipos` package, `sdk.json` and `flags.json` | Specified. Pip-OS builds the package. RobCo-Studio installs it and builds against it. |
| The licences of `pipos`: the list and the two `LicenseRef-` texts | Specified. Pip-OS still writes MIT alone, so no `pipos` package is published yet. |
| The closed lists of `flags.json` | Specified. RobCo-Studio holds them at every build, not at an install. The checker holds them. |
| The runner ROM, `RUNNER.CFG`, the key of a run and the runner's markers | Specified. Pip-OS builds the runner. |
| The `templates` package, `templates.json` and the `holotape-c` template | Specified. RobCo-Reel builds the package. RobCo-Studio installs it and reads it in `robco new`. Both use `template.robco` in a template. |
| What the files of a template must hold, and `flags.json` and `boot.json` read at an install | Specified. RobCo-Studio reads every file of a template at an install and in `robco new`: the tokens, `template.robco` and the icon it names. It reads no scenario file and no golden image. An install asks that a `pipos` package lists `flags.json` and `boot.json`, and reads neither. The checker holds all four rows of what a template must hold. |
| The package checker, `tools/sdk_check.py` | Implemented, with its tests in `tests/tools/`. Pip-OS runs it through its RobCo-Core submodule. RobCo-Reel runs it through `tools/sdk_package.py check` of Pip-OS, at the RobCo-Core commit that its Pip-OS pins. The State lines of the spec name the rules it does not hold yet. |
| The index | Specified. RobCo-Studio reads a local or an `https` index. No public index exists. |

### STUDIO_CLI.md

| Part | State |
|---|---|
| `robco --version`, `robco sdk list`, `robco sdk install`, `robco new` and `robco build` | Specified. RobCo-Studio implements them. |
| `robco update`, `robco run` and `robco test` | Specified |
| `robco card check` and `robco card boot` | Specified. RobCo-Studio implements them. |
| The tape folders of a terminal card in `robco card check` | Specified. RobCo-Studio implements it. |
| `--kernel-card` of `robco run` | Specified |
| The code `project: path`, and the cache checks in every command | Specified. RobCo-Studio checks that the cache path is absolute in every command. It has no `project: path`. |
| What `robco new` leaves: the checks of the current folder, its path, an entry that differs from `NAME` only in case, and the files of the template read before it writes | Specified. RobCo-Studio makes all nine checks, 1 to 9, in that order. It reads no scenario file and no golden image of a template, since it has no `robco test` yet. |
| The environment of a program the tool starts: one closed table per system, for `gcc`, `objcopy` and QEMU | Specified. RobCo-Studio passes the environment of the person on to `gcc` and `objcopy` today. The rows for QEMU are not verified on a real start. |
| The size of a golden image: 640 by 480, checked on the header before anything is inflated | Specified. The checker holds it. RobCo-Studio reads no golden image. |

### SFX_MODEL.md

| Part | State |
|---|---|
| The model format, the synthesis, the checks and the commands in `tools/sfx_table.py` | Implemented |
