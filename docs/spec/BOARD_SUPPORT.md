# Board support

RobCo-Core builds one AArch32 image per stage. The same image runs on every supported board. It detects the board at runtime. There is no compile-time board selection and no `BCM=` variable.

## Supported boards

| Board | SoC | CPU | Status |
|---|---|---|---|
| Pi Zero, Zero W, Pi 1 A+/B+ | BCM2835 | ARM1176JZF-S | Supported. Hardware checklist. Boot, detection, mailbox and PL011 validated on a Zero W 1.1 on 2026-11-24, see [the Zero W result](../HARDWARE_VALIDATION.md#zero-w-11-exampleshello-2026-11-24). |
| Pi 2 B v1.1 | BCM2836 | Cortex-A7 | Supported in QEMU only. |
| Pi 2 B v1.2, Pi 3 B/B+, Zero 2 W | BCM2837 | Cortex-A53 | Supported. Hardware checklist. |
| Pi 4 B | BCM2711 | Cortex-A72 | Not supported. Table entry only. |

All code runs in AArch32. The build targets ARMv6 with `-mcpu=arm1176jzf-s -marm -mfloat-abi=soft -mgeneral-regs-only -mno-unaligned-access`. The same code runs on ARMv7 and ARMv8 in AArch32 state.

## Detection table

`board_get()` in `include/robco/board.h` detects the board on its first call and caches the result. It reads MIDR with `mrc p15, 0, rX, c0, c0, 0`. The part number is MIDR bits [15:4]. `robco_board_t` holds the SoC as a `robco_soc_t` value and as a name such as `bcm2835`. The `soc` column is the number the boot info stores.

| MIDR part | SoC | `soc` value | Peripheral base | Interrupt controller | VC bus alias |
|---|---|---|---|---|---|
| `0xB76` | BCM2835 | `0x2835` | `0x20000000` | bcm2835-ic at base + `0xB200` | `0x40000000`, pending hardware validation |
| `0xC07` | BCM2836 | `0x2836` | `0x3F000000` | bcm2835-ic, plus local controller at `0x40000000` | `0xC0000000`, pending hardware validation |
| `0xD03` | BCM2837 | `0x2837` | `0x3F000000` | bcm2835-ic, plus local controller at `0x40000000` | `0xC0000000`, pending hardware validation |
| `0xD08` | BCM2711 | `0x2711` | `0xFE000000` | GIC-400 | Not used |
| other | unknown | `0` | none | none | none |

`robco_start()` calls `robco_main()` only on BCM2835, BCM2836 and BCM2837. On BCM2711 it brings up the PL011 at base `0xFE000000`, prints `@RC stage=<name> ev=error code=unsupported_board midr=0x...` and halts. On an unknown part it halts in a `wfi` loop without output, because it does not know where the UART is. No project code runs on either board.

The VC bus alias is the value the VideoCore adds to ARM physical addresses. Drivers OR it into addresses they give to the mailbox. They clear it from addresses they get back, such as the framebuffer address.

Peripheral offsets used by RobCo-Core, relative to the base:

| Offset | Block |
|---|---|
| `0x00003000` | System timer |
| `0x0000B200` | Interrupt controller |
| `0x0000B880` | Mailbox |
| `0x00100000` | Power management and watchdog |
| `0x00200000` | GPIO |
| `0x00101000` | Clock manager, PWM clock |
| `0x00201000` | PL011 UART |
| `0x00204000` | SPI0 |
| `0x0020C000` | PWM |
| `0x00215000` | AUX, mini UART |
| `0x00300000` | EMMC |
| `0x00804000` | BSC1, I2C |

## Board revision

The exact board comes from the property mailbox, channel 8, tag `0x00010002` "get board revision". RobCo-Core stores the raw value in `robco_bootinfo_t.board_rev`. `board_model_name()` decodes new-style revision codes, where bit 23 is set, for the board name. Old-style codes map through a lookup table. Bit 24, the warranty bit of old-style codes, is ignored. An unknown code gives `Raspberry Pi (unknown model)`. A Zero W 1.1 reported `0x009000c1` on hardware, the code the host tests map to `Raspberry Pi Zero W`. Code never uses the revision to pick a peripheral base. MIDR decides that.

Other mailbox tags used at boot:

| Tag | Use |
|---|---|
| `0x00010002` | Board revision |
| `0x00010005` | ARM memory base and size |
| `0x00030002` | Clock rate. Clock id 2 is the UART clock. Clock id 4 is the core clock. |

## UART policy

The PL011 is the console on every board.

| Setting | Value |
|---|---|
| Port | PL011 at base + `0x201000` |
| Pins | GPIO14 TXD, GPIO15 RXD, function ALT0 |
| Format | 115200 baud, 8 data bits, no parity, 1 stop bit, no flow control |
| FIFO | Enabled |
| Clock | From mailbox tag `0x00030002`, clock id 2 |

The driver muxes GPIO14/15 itself. It does not rely on the firmware. On BCM2835 to BCM2837 it also clears the pulls with the GPPUD and GPPUDCLK0 sequence. The waits in that sequence count loop iterations and do not read the system timer, so the console comes up even when the timer is stopped.

The driver computes the divisor from the mailbox clock. It never hardcodes a clock. QEMU reports 3 MHz. Current firmware reports 48 MHz.

```c
div64 = (clock_hz * 4 + baud / 2) / baud;  /* clock / (16 * baud), in 1/64 units, rounded */
IBRD  = div64 >> 6;
FBRD  = div64 & 0x3F;
```

| Clock | IBRD | FBRD |
|---|---|---|
| 48 000 000 Hz | 26 | 3 |
| 3 000 000 Hz | 1 | 40 |

If the mailbox clock query fails, the driver uses 48 MHz.

On Pi 3 and Zero 2 W, Bluetooth normally owns the PL011. `uart_init()` does not depend on the firmware for this. It muxes GPIO14/15 to the PL011 (ALT0) itself and takes the UART clock from the mailbox. Without a DTB the firmware applies no overlay, so nothing else changes the pins. Whether this is enough on these boards is pending hardware validation. On a Zero W 1.1, which also has Bluetooth, the PL011 sent and received at 115200 with no `dtoverlay` on 2026-11-24, see [the Zero W result](../HARDWARE_VALIDATION.md#zero-w-11-exampleshello-2026-11-24).

`dtoverlay=disable-bt` is not a fallback under this policy. The card holds no `.dtb` file and no `overlays/` folder (see [below](#no-dtb-on-the-card)), and without them the firmware ignores `dtoverlay=`. If the PL011 stays silent on a board, the options are:

- Use the mini UART as the console on that board. Its divisor depends on the core clock, which the firmware can change, so this needs a fixed core clock in `config.txt`.
- Put the board's `.dtb` and the `disable-bt` overlay on the card and add `dtoverlay=disable-bt`. The firmware then passes a DTB in r2 instead of ATAGS. The library accepts both: `bootinfo_copy_fw_blob()` copies either one. This breaks the "no .dtb" rule, so the result goes into this file first.

The mini UART is the second channel. Stages use it as the maintenance and test port. Its baud divisor comes from the core clock, clock id 4, which the firmware can change. That is why it is not the console. On hardware the mini UART pins on the 40-pin header are GPIO14/15, which the PL011 already uses. So on hardware the mini UART is not routed to any pin, and the maintenance port exists only in QEMU. The input script backend uses it there. In QEMU the second `-serial` option is the mini UART.

## Pins

The library muxes these pins itself when you call the driver. It never touches a pin you do not use.

| Pins | Function | Set by |
|---|---|---|
| GPIO 14, 15 | PL011 TXD, RXD at ALT0 | `uart_init()` |
| GPIO 2, 3 | I2C SDA, SCL at ALT0. The board has fixed 1.8 kOhm pull-ups. | `i2c_init()` |
| GPIO 7, 8, 9, 10, 11 | SPI0 CE1, CE0, MISO, MOSI, SCLK at ALT0 | `spi_init()` |
| GPIO 34 to 39, 48 to 53 | SD card routing, see below | `sd_init()` |
| GPIO 7, 12, 13, 20, 21 | Holotape slot: CS as a plain output, card detect, write protect, `HOLO_BUS`, `HOLO_PWR`. GPIO 9's pull-down off. | `holo_init()` with `HOLO_CONFIG_DEFAULT` |
| Audio pins, per board below | PWM | `audio_init()` with the PWM backend |

| Board | Audio channel 1 | Audio channel 2 |
|---|---|---|
| Pi Zero, Zero W, Zero 2 W | GPIO 18 at ALT5 | None, mono |
| Pi 1, Pi 2 | GPIO 40 at ALT0 | GPIO 45 at ALT0 |
| Pi 3 | GPIO 40 at ALT0 | GPIO 41 at ALT0 |

The Zero is told apart from the board revision: a new-style code with type `0x09`, `0x0c` or `0x12`. `ROBCO_AUDIO_PIN0` and `audio_set_pins()` override the table.

`uart_mini_init()` muxes no pin. The mini UART can only use GPIO 14 and 15 at ALT5 on the header, which the PL011 already holds.

`examples/input/robco_config.h` uses this mapping. It is an example, not a library default. Each button ties its pin to ground and uses the internal pull-up.

| Input | Pin | Input | Pin |
|---|---|---|---|
| UP | GPIO 5 | BACK | GPIO 27 |
| DOWN | GPIO 6 | Dial A | GPIO 23 |
| LEFT | GPIO 17 | Dial B | GPIO 24 |
| RIGHT | GPIO 22 | Dial push | GPIO 16 |
| SELECT | GPIO 26 | | |

It avoids the pins above, GPIO 0 and 1 (ID EEPROM), GPIO 12 and 13 and GPIO 18 to 21.

### SPI display

`TFT_CONFIG_DEFAULT` in `tft.h` wires an ILI9341 panel this way. It is a default that any `tft_config_t` can change. It is not validated on hardware. The default SPI clock is 10 MHz, the fastest write clock in the ILI9341 data sheet. The divider rounds it down to 9.62 MHz with a 250 MHz core clock. Faster rates up to 64 MHz are accepted but are outside the data sheet and not validated.

| Panel pin | Pin |
|---|---|
| SCK, SDI, SDO | GPIO 11, 10, 9: SPI0 at ALT0 |
| CS | GPIO 8, CE0 |
| D/C | GPIO 25 |
| RESET | GPIO 4 |
| LED | 3.3 V. No backlight GPIO by default. |

GPIO 24, the usual reset pin in panel guides, is Dial B in the input mapping above. GPIO 4, 19 and 25 are the only header pins that the tables above leave free, so GPIO 4 and 25 take DC and reset. CE1, GPIO 7, stays free for a second SPI device. The Pip-Boy HAT puts its holotape slot there, see [Holotape slot](../guide/api/holo.md).

### I2C GPIO expanders

`gpiox.h` drives PCA9554 chips at `0x20` to `0x27` and PCA9554A chips at `0x38` to `0x3F`, up to four at once. They share the I2C bus on GPIO 2 and 3 with the clock chip. Each adds eight pins. The driver is tested only against QEMU's model, not on hardware.

### Matrix keyboard

`kbd.h` drives one TI TCA8418 keypad scanner at the fixed address `0x34`, on the I2C bus of GPIO 2 and 3. It shares that bus with the expanders and the clock chip. `0x34` is outside both expander ranges and is not the clock's `0x68`.

- The keyboard takes no pin of the SoC. The chip's interrupt output is not wired. The input backend reads the chip every 10 ms from the main loop.
- The terminal's keyboard has 65 keys on a matrix of 8 rows and 9 columns. Column 9 stays out of the matrix and drives the caps lock lamp: an LED and a resistor from 3.3 V to the pin, lit when the pin is low. `src/lib/kbd_terminal.c` holds the layout. See [The terminal's layout](../guide/api/kbd.md#the-terminals-layout).
- A plain matrix shows a fourth key when three pressed keys form a rectangle. The terminal's matrix has one diode per key against that, anode on the row side. The data sheet, SCPS215G, does not mention diodes, so this is not proven.
- Feed the chip from 3.3 V. Do not pull the bus up to 5 V, as [the I2C master](../guide/api/buses.md#i2c-master-i2ch) says for this bus.
- The driver is tested against a host model of the chip and never ran on hardware. Two things stay open until a board runs the checklist: whether the chip keeps its register pointer across the STOP that `i2c.h` sends inside a register read, and what the chip does with a key that is down when its registers are written. See [Matrix keyboard](../HARDWARE_VALIDATION.md#matrix-keyboard) in the hardware checklist.

### Terminal knobs

The terminal has two knobs beside its screen: one sets the volume and one sets the screen brightness. Each knob is a rotary encoder with two signals, A and B. The knobs are no part of the key matrix and take nothing from the keypad scanner. This table is the terminal's wiring, not a library default.

| Knob | Signal | Pin |
|---|---|---|
| Volume knob | A | GPIO 23 |
| Volume knob | B | GPIO 24 |
| Brightness knob | A | GPIO 16 |
| Brightness knob | B | GPIO 19 |

- The library reads no knob by itself. A stage of the terminal chain adds the two dials only when its configuration turns the knobs on. Software cannot probe an encoder, and a project may use these four pins for something else.
- A stage adds them with two calls of `input_gpio_add_dial()`, both with `INPUT_GPIO_NO_PIN` as the push and both before `input_gpio_start()`. The volume knob comes first, so it is dial 0 and the brightness knob is dial 1.
- Each contact ties its line to ground, and the backend turns on the internal pull-ups. If a knob's part has a push switch, it stays unwired.
- The knobs sit on the SoC's own pins for the reason [Pip-Boy controls](#pip-boy-controls) gives for its encoders.
- The volume knob uses the pins of the dial in the input example above. `examples/input` reads it with no change.
- Line A of the brightness knob is on the dial push pin of the input example. A terminal with knobs has no dial push. GPIO 19 is in no other table of this page.
- A board with these knobs does not carry the Pip-Boy controls, which use the same pins.
- In QEMU the script line `dial <i> <n>` turns a knob. QEMU models no contact and no pull-up.
- Nothing here is validated on hardware. See [the knob rows](../HARDWARE_VALIDATION.md#buttons-and-encoder) of the hardware checklist.

### Pip-Boy controls

The Pip-Boy board has seven controls: a mode selector with five positions, a list knob with a push, a submenu wheel, a radio tuner, a volume wheel, a flashlight button and a power button. [PIPOS_ABI.md](./PIPOS_ABI.md#input) says what each one does, from ABI 2.0. This table is their wiring. It is the wiring of that board, not a library default.

`examples/controls` reads every control of this table in QEMU: the four encoders and the list push on these GPIO, and the mode selector and the two buttons on the expander. Pip-OS reads every control of this table too, on the same pins and bits, in QEMU. Nothing here is validated on hardware.

| Control | Signal | Pin |
|---|---|---|
| List knob | A | GPIO 23 |
| List knob | B | GPIO 24 |
| List knob | Push | GPIO 16 |
| Submenu wheel | A | GPIO 17 |
| Submenu wheel | B | GPIO 27 |
| Radio tuner | A | GPIO 5 |
| Radio tuner | B | GPIO 6 |
| Volume wheel | A | GPIO 22 |
| Volume wheel | B | GPIO 26 |
| Mode selector | Position 0, STAT | Expander bit 0 |
| Mode selector | Position 1, INV | Expander bit 1 |
| Mode selector | Position 2, DATA | Expander bit 2 |
| Mode selector | Position 3, MAP | Expander bit 3 |
| Mode selector | Position 4, RADIO | Expander bit 4 |
| Flashlight button | Press | Expander bit 5 |
| Power button | Press | Expander bit 6 |
| Spare | | Expander bit 7 |

- The nine GPIO are the pins of the input example above, and no other. The input example stays as it is: `examples/input` uses six buttons and one dial. The terminal's volume knob sits on the pins of that dial, see [Terminal knobs](#terminal-knobs). A board has one of the two wirings, never both.
- The four encoders and the list push sit on the SoC's own pins, because the tick samples those at 100 Hz, which an encoder needs. Each line ties its pin to ground through the contact of its part and uses the internal pull-up, as in the input example.
- The expander is one PCA9554 or one TCA9554 at the I2C address `0x20`, driven by `gpiox.h`, on the bus of GPIO 2 and 3. The Pip-Boy board fits a TCA9554. It is the twin of the PCA9554 and has the same registers, so `gpiox.h`, which names the PCA9554, drives both the same way. The clock chip at `0x68` shares that bus. All eight bits are inputs.
- Pip-OS reads the expander's port from its main loop, once every 20 ms. That is too slow for an encoder and fast enough for a switch and a button.
- A bit of the expander reads 0 when the contact on its line is closed and 1 when it is open.
- The flashlight button and the power button each tie their line to ground, and each line has a pull-up to 3.3 V. A press counts after two equal reads, 40 ms. Pip-OS ignores a button that reads 0 at the first read after boot until it has read 1 once.
- Bit 7 is spare. It has a pull-up, and Pip-OS ignores it.

#### Mode selector wiring

The mode selector is a rotary switch with one pole and five positions. The pole goes to ground. Each position has its own line to one bit of the expander, bits 0 to 4, and each line has a pull-up to 3.3 V. So while the selector rests in a position, the bit of that position reads 0 and the four others read 1.

The selector has one line for each position and not a binary code on three lines. With a code, a broken wire or a knob between two stops reads as a position, the wrong one. With one line each they read as no position, and Pip-OS keeps the last one.

| Bits 0 to 4 | When | What Pip-OS reads |
|---|---|---|
| One bit 0 and four bits 1, the same in three reads in a row | The selector rests in a position | That position. Three reads take 60 ms. |
| One bit 0 and four bits 1 at the first read after boot | The selector rests in a position at power-on | That position, at once. So the ROM starts with it. |
| One bit 0 and four bits 1 for fewer than three reads in a row | Contact bounce, or a position the selector passes without resting | No position. Pip-OS keeps the last one. |
| All five bits 1 | The selector is between two positions, with a switch that opens one contact before it closes the next | No position. Pip-OS keeps the last one. |
| All five bits 1 | The wire from the pole to ground is broken | No position, wherever the selector rests. Pip-OS keeps the last one. With none since boot, it knows no position. |
| All five bits 1 | The line of one position is broken, and the selector rests there | No position. Pip-OS keeps the one before. The four other positions still read. |
| Two bits or more 0 | The selector is between two positions, with a switch that closes the next contact before it opens the last. Also two lines shorted together. | No position. Pip-OS keeps the last one. |
| No answer at boot | No expander, or a dead bus | No selector and no button. Pip-OS leaves `PIP_HW_CONTROLS` clear, knows no position and does not try the expander again until the next power-on. |
| No answer later, in five reads in a row | A lost chip or a bus fault | Pip-OS keeps the last position and drops a button press in progress. It tries the expander again once a second and reads it as before when it answers. |

"Pip-OS knows no position" means that `read_mode` returns `-PIP_ENODEV`, as [Mode selector](./PIPOS_ABI.md#mode-selector) says.

### SD card pin routing

On boards with WiFi (Pi 3, Zero W, Zero 2 W) the firmware routes the card to the SDHOST controller on GPIO 48 to 53 and the EMMC controller to the WiFi chip on GPIO 34 to 39. `sd_init()` drives the card through EMMC. It sets GPIO 34 to 39 to input when any of them is at ALT3, and GPIO 48 to 53 to ALT3 when any of them is not. WiFi stops working after this. On a Zero W 1.1, `sd_init()` brought up an SDHC card through EMMC and read it on 2026-11-24, see [the sdraw result](../HARDWARE_VALIDATION.md#zero-w-11-examplessdraw-2026-11-24). So that board needs no SDHOST driver to read the card. The pin states before and after were not captured. The routing is pending hardware validation on the Pi 3 and the Zero 2 W.

## config.txt

Each chain ships one `config.txt` at the root of the FAT boot partition. Only the `kernel=` line differs.

Terminal chain:

```
kernel=RETROS.IMG
arm_64bit=0
enable_uart=1
disable_splash=1
boot_delay=0
gpu_mem=64
hdmi_force_hotplug=1
disable_overscan=1
framebuffer_width=640
framebuffer_height=480
framebuffer_depth=32
```

Pip-Boy chain:

```
kernel=PIPOS.IMG
arm_64bit=0
enable_uart=1
disable_splash=1
boot_delay=0
gpu_mem=64
hdmi_force_hotplug=1
disable_overscan=1
framebuffer_width=640
framebuffer_height=480
framebuffer_depth=32
```

`arm_64bit=0` makes the firmware load the image at `0x8000` in AArch32 state. That is a firmware entry, and [State at entry](./BOOT_PROTOCOL.md#state-at-entry) gives its state. The framebuffer lines set the default mode. Stages still ask for 640x480x32 through the mailbox.

`tools/mkbootdir.sh <image.img> <target-dir> [--kernel-name NAME]` writes a boot directory with these settings, the image and the firmware files from `tools/fetch_firmware.sh`. It first verifies the image with `tools/rimg.py` and fails if the image is invalid, if it is not linked at 0x8000, or if `python3` (or `PYTHON`) is missing. Copy its files to the card's boot partition.

## No .dtb on the card

The card holds no `.dtb` file and no `overlays/` folder.

Without a DTB the firmware passes an ATAGS list in r2, at `0x100`. It applies no overlays and patches nothing. The registers of the firmware entry then have the same meaning on every board, and they match what the firmware stub of the tests gives. The CPU mode still differs by board: SVC on BCM2835, HYP on BCM2836 and BCM2837, by [State at entry](./BOOT_PROTOCOL.md#state-at-entry). We do not parse device trees, so a DTB would only add firmware behaviour we cannot test.

## Pi 4

BCM2711 has a row in the detection table so that the code does not design it out. Its peripheral base and GIC differ, and it needs its own firmware files. A stage that detects part `0xD08` prints the `unsupported_board` error marker and halts. Nothing else supports BCM2711.

## Startup sequence

Every image that links RobCo-Core starts in `src/arch/start.S`. A ROM and a holotape do not: they start in the `crt0.S` of the Pip-OS SDK, after a launch. The order is fixed. The same code runs after a firmware entry and after a handoff, so it relies on no cell of [State at entry](./BOOT_PROTOCOL.md#state-at-entry) that differs between the two: steps 2, 3, 5 and 6 set the state themselves.

| Step | Action | Reason |
|---|---|---|
| 1 | Save r0 to r3 in r4 to r7 and the entry mode, CPSR bits [4:0], in r8. | They carry the registers of a firmware entry or of a handoff. Later steps clobber r0 to r3. |
| 2 | Read MIDR. If the part is not `0xB76`, read MPIDR and park every core whose bits [1:0] are not 0. | A secondary core may reach the entry point: QEMU starts every core there for an ELF passed with `-kernel`. After a firmware entry and after a handoff core 0 alone arrives. See the ARM1176 trap below. |
| 3 | If the entry mode is HYP, clear HCR, HCPTR and HSTR, then drop to SVC with `msr SPSR_hyp`, `msr ELR_hyp`, `eret`. Then force SVC with IRQ and FIQ masked, with `cpsid if`. | A firmware entry is in HYP mode on BCM2836 and BCM2837: Pi 2, Pi 3 and Zero 2 W. A handoff is always in SVC mode, and this step then only masks the interrupts again. HYP has its own banked registers and exception model. `cps` cannot leave HYP, so `eret` is the only way out. The HYP trap registers reset to unknown values, and a set HCPTR.TCP10 would make step 7 fault. |
| 4 | If the part is not `0xB76`, set SCTLR.CP15BEN, bit 5. | ARMv7 and later need it for the CP15 barrier forms that `mmio.h` uses. Its reset value is not guaranteed on ARMv8 AArch32. ARM1176 has no such bit. |
| 5 | Set sp for IRQ, FIQ, ABT, UND and SVC from the image's own `.stack` section. End in SVC. | Exceptions need a valid stack before VBAR points at handlers. Each image owns its stacks, so no stage depends on another stage's memory. No firmware entry and no handoff gives an image a stack. |
| 6 | Clear SCTLR.V, then write VBAR. | Low vectors plus VBAR put the vector table inside the image. |
| 7 | Enable cp10 and cp11 in CPACR, flush the prefetch buffer, then set FPEXC.EN. | The current flags emit no VFP code. Enabling access costs nothing and avoids an undefined-instruction trap if a later component uses VFP. |
| 8 | Zero BSS from `__bss_start` to `__bss_end`. Then store the saved r0 to r3 and entry mode in `robco_boot_args_store`. | C code expects zeroed statics. A loader does not zero BSS for the image. The store sits in `.bss`, outside the bytes that the image CRC covers. The values wait in r4 to r8 until the clear is done, so the clear cannot erase them. |
| 9 | Call `robco_start()`. It detects the board with `board_get()`, then calls `robco_main()` on a supported SoC. On any other SoC it halts, as the detection table describes. | One C entry point per image. See [BOOT_PROTOCOL.md](./BOOT_PROTOCOL.md). |
| 10 | If `robco_main` returns, mask IRQ and FIQ and park in a `wfi` loop. | There is nowhere to return to. |

### ARM1176 MPIDR trap

ARM1176 has no MPIDR. Reading `c0, c0, 5` on it returns MIDR, `0x410FB767` on QEMU `raspi0`. Its bits [1:0] are `3`. Code that parks "every core whose MPIDR is not 0" parks the only core on a Pi Zero or Pi 1. So step 2 checks the MIDR part first and skips the MPIDR read on ARM1176. On QEMU `raspi2b` the same read returns `0x80000F00`, a real MPIDR with bit 31 set.

### Probing registers

`mmio_probe(addr)` reads a register and returns an error instead of crashing if the read data-aborts. Code uses it for blocks that QEMU may not model. Reading PWM on QEMU `raspi0` data-aborts, for example.
