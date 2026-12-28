#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from history import History
from compressor import Drive

class V6(unittest.TestCase):
    def test_ring(self):
        h = History(3)
        samples = [-55, -0.0625, 125, 3.125, 4, 4, 4, 10, 4, 5]
        for i,v in enumerate(samples):
            window = samples[max(i-2,0):i+1]
            self.assertEqual(h.append(v),(min(window),max(window)))

    def test_capacity(self):
        h = History(10800)
        data = h.data
        for i in range(22000):
            h.append(20 + (i % 16)/16)
        self.assertIs(data,h.data)
        self.assertEqual((len(data),h.count,h.index),(21600,10800,400))

    def test_delay(self):
        clock=Mock()
        clock.ticks_ms.return_value=0
        clock.ticks_diff.side_effect=lambda a,b:a-b
        drive=Drive(Mock(),Mock(),clock)
        for t,expected in [(0,180),(1001,179),(179999,1),(180000,0)]:
            clock.ticks_ms.return_value=t
            self.assertEqual(drive.remaining_seconds(),expected)
        self.assertEqual(drive.update(29,False),'LOW')
        self.assertEqual(drive.update(29,True),'HIGH')
        self.assertEqual(drive.remaining_seconds(),0)
        drive.stop()
        self.assertEqual(drive.remaining_seconds(),180)
