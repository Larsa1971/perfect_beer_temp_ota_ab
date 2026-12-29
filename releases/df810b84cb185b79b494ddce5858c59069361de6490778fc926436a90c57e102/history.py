#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Fixed-size DS18B20 history. Store sixteenths of a degree, offset by 55 C."""
class History:
    def __init__(self, capacity):
        if capacity < 1:
            raise ValueError('capacity')
        self.capacity = capacity
        self.data = bytearray(2 * capacity)
        self.count = self.index = 0
        self.low = 3000
        self.high = -1

    def append(self, value):
        raw = int(value * 16) + 880
        if not 0 <= raw <= 2880:
            raise ValueError('temperature')
        data = self.data
        i = 2 * self.index
        full = self.count == self.capacity
        old = data[i] | (data[i+1] << 8)
        data[i] = raw & 255
        data[i+1] = raw >> 8
        self.index = (self.index + 1) % self.capacity
        if not full:
            self.count += 1
        # Recompute only when an overwritten extreme may have disappeared.
        if full and ((old == self.low and raw > old) or (old == self.high and raw < old)):
            lo = hi = raw
            for j in range(0, len(data), 2):
                v = data[j] | (data[j+1] << 8)
                if v < lo:
                    lo = v
                if v > hi:
                    hi = v
            self.low, self.high = lo, hi
        else:
            self.low = min(self.low, raw)
            self.high = max(self.high, raw)
        return (self.low - 880) / 16, (self.high - 880) / 16
