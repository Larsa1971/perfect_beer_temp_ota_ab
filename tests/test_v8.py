#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import sys
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import memory_stats as m

class DisplayMemory(unittest.TestCase):
    def test_before_first_gc(self):
        with patch.dict(m.stats,gc_count=0,gc_after=0):
            self.assertIsNone(m.last_free_kib())
            self.assertEqual(m.display_label(200),'Free: 200KB  GC: --')

    def test_display_units(self):
        with patch.dict(m.stats,gc_count=3,gc_after=251216):
            self.assertEqual(m.last_free_kib(),245)
            self.assertEqual(m.display_label(172),'Free: 172KB  GC: 245KB')

    def test_low_memory(self):
        with patch.object(m,'sample',return_value=60000),patch.object(m,'_last',0),patch.object(m.time,'ticks_diff',lambda a,b:a-b,create=True),patch.object(m,'collect') as collect:
            m.poll(999)
            collect.assert_not_called()
            m.poll(1000)
            collect.assert_called_once_with('Lågt RAM')
