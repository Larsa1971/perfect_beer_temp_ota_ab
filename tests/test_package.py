#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import release

class Package(unittest.TestCase):
    def test_complete_app_and_usb(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            key, trust = d/'test.pem', d/'trust.py'
            release.keygen(key, trust)
            release.build(ROOT/'app', d/'v1', 1, key, trust, '1.25.0')
            release.provision(d/'v1', d/'usb', trust, ROOT/'device/secret.py.example', ROOT/'device/config.py')
            release.publish(d/'v1', d/'channel-tree', trust)
            slot = d/'usb/slots/A'
            self.assertEqual({p.name for p in slot.glob('*.py')},
                             {p.name for p in (ROOT/'app').glob('*.py')})
            self.assertFalse((slot/'secret.py').exists())
            self.assertFalse((d/'channel-tree/secret.py').exists())
