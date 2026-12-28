#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

# v15 checks every *_PIN against recovery during rollback.
RECOVERY_GPIO = 22
ONEWIRE_PIN = 28
I2C_SCL_PIN = 27
I2C_SDA_PIN = 26
COMPRESSOR_LOW_PIN = 11
COMPRESSOR_HIGH_PIN = 0
BACKLIGHT_PIN = 20
LED_RED_PIN = 6
LED_GREEN_PIN = 7
LED_BLUE_PIN = 8
BUTTON_A_PIN = 12
BUTTON_B_PIN = 13
BUTTON_X_PIN = 14
BUTTON_Y_PIN = 15
I2C_BUS = 1
I2C_FREQ = 400000
INA260_ADDR = 0x40
