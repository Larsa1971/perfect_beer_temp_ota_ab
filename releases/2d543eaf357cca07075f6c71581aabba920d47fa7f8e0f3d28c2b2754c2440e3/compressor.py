#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""LOW and HIGH are mutually exclusive, active-high outputs."""
import app_config as cfg

def decide(mode, temp, boost, ready):
    if temp is None or not (-55 <= temp <= 125) or temp == 85:
        return 'OFF'
    if mode == 'HIGH':
        return 'OFF' if temp <= cfg.HIGH_TEMP_MIN else 'HIGH'
    if mode == 'LOW':
        if temp <= cfg.LOW_TEMP_MIN:
            return 'OFF'
        return 'HIGH' if boost and temp >= cfg.HIGH_TEMP_MAX else 'LOW'
    return 'LOW' if ready and temp >= cfg.LOW_TEMP_MAX else 'OFF'

class Drive:
    def __init__(self, low, high, clock):
        self.low, self.high, self.clock = low, high, clock
        self.mode = 'OFF'
        self.stopped = clock.ticks_ms()
        self.stop()

    def stop(self):
        try:
            self.low.value(0)
        finally:
            self.high.value(0)
        if self.mode != 'OFF':
            self.stopped = self.clock.ticks_ms()
        self.mode = 'OFF'

    def remaining_seconds(self):
        if self.mode != 'OFF' or self.stopped is None:
            return 0
        elapsed = self.clock.ticks_diff(self.clock.ticks_ms(), self.stopped)
        return max(0, (cfg.MIN_OFF_MS - elapsed + 999) // 1000)

    def update(self, temp, boost):
        if self.stopped is not None and self.clock.ticks_diff(self.clock.ticks_ms(), self.stopped) >= cfg.MIN_OFF_MS:
            self.stopped = None
        ready = self.stopped is None
        target = decide(self.mode, temp, boost, ready)
        if target != self.mode:
            self.stop()
            if target == 'LOW':
                self.low.value(1)
            elif target == 'HIGH':
                self.high.value(1)
            self.mode = target
        return target
