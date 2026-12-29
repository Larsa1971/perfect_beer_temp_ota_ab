#!/bin/sh
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

# Install only on a blank Pico with the recovery jumper fitted.
set -eu
cd "$(dirname "$0")/.."
port=${1:?Specify the USB serial port}
release=${2:?Specify the signed release directory}
umask 077
mkdir -p build
usb=$(mktemp -d build/install.XXXXXXXX)/usb
python3 tools/release.py provision --release "$release" --output "$usb" --secret device/secret.py
mpremote connect "$port" exec '
import os, machine, picographics
if machine.Pin(22, machine.Pin.IN, machine.Pin.PULL_UP).value():
    raise RuntimeError("Connect GP22 to GND")
for name in os.listdir("/"):
    if name != "lib" or os.listdir("/lib"):
        raise RuntimeError("Expected an empty filesystem")
'
for dir in ota slots ota-state; do
    mpremote connect "$port" fs cp -r "$usb/$dir" ":$dir"
done
for file in config_hw.py config.py secret.py trust.py boot.py main.py; do
    mpremote connect "$port" fs cp "$usb/$file" ":$file"
done
mpremote connect "$port" rtc --set
mpremote connect "$port" run tools/device_probe.py
