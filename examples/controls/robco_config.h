#ifndef ROBCO_CONFIG_H
#define ROBCO_CONFIG_H

/* Preprocessor macros only: this file is also forced into asm and the linker script. */

#define ROBCO_STAGE_NAME        "controls"

#define ROBCO_IMG_MAGIC         RIMG_MAGIC_BOOT
#define ROBCO_IMG_SUBTYPE       RIMG_BOOT_EXAMPLE
#define ROBCO_IMG_ABI_VERSION   (2 << 16)
#define ROBCO_IMG_VERSION       1
#define ROBCO_IMG_NAME          "controls"

/* First image slot, 0x00008000 to 0x000FFFFF. The link fails if the image does not fit. */
#ifndef ROBCO_SLOT_END
#define ROBCO_SLOT_END          0x00100000
#endif

/*
 * Encoder and push pins (BCM numbers): the GPIO rows of the table
 * "Pip-Boy controls" in docs/spec/BOARD_SUPPORT.md. Each line ties its
 * pin to ground through its contact and uses the internal pull-up.
 * Dial index is the order below.
 */
#define CONTROLS_PIN_LIST_A     23      /* dial 0 */
#define CONTROLS_PIN_LIST_B     24
#define CONTROLS_PIN_LIST_PUSH  16
#define CONTROLS_PIN_SUB_A      17      /* dial 1 */
#define CONTROLS_PIN_SUB_B      27
#define CONTROLS_PIN_TUNE_A     5       /* dial 2 */
#define CONTROLS_PIN_TUNE_B     6
#define CONTROLS_PIN_VOL_A      22      /* dial 3 */
#define CONTROLS_PIN_VOL_B      26

/*
 * The PCA9554 rows of the same table: the expander's I2C address, the
 * first of the five mode switch lines and the two buttons. Each line
 * reads 0 while its contact is closed.
 */
#define CONTROLS_XPAD_ADDR      0x20
#define CONTROLS_XPIN_MODE      0       /* lines 0 to 4 */
#define CONTROLS_MODE_POSITIONS 5
#define CONTROLS_XPIN_LIGHT     5
#define CONTROLS_XPIN_POWER     6

#endif
