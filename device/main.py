#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

# Keep this trusted root outside application slots.
try:
    from ota.boot import start
    start()
except Exception as exc:
    print('OTA supervisor unavailable; use USB recovery:', repr(exc))
