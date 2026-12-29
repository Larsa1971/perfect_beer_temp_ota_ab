#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Reserve the display framebuffer before importing the controller."""
import gc
from picographics import PicoGraphics, DISPLAY_PICO_DISPLAY_2

gc.collect()
display = PicoGraphics(display=DISPLAY_PICO_DISPLAY_2, rotate=0)
