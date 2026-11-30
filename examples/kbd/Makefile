# A key matrix keyboard on the keyboard input backend, with the script
# backend. QEMU has no keypad scanner, so a test types with "kbd" lines.

ROBCO_CORE ?= ../..
IMAGE      := kbd
LINK_ADDR  := 0x8000
SRCS       := main.c
CONFIG_H   := robco_config.h

include $(ROBCO_CORE)/mk/robco.mk
