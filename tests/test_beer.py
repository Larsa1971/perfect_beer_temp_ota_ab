#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import asyncio
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
sys.path.insert(0, str(ROOT / 'device'))
import compressor
import app_config
import config
with patch.dict(sys.modules, {'uasyncio': asyncio, 'machine': Mock()}):
    import app_main

class Control(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.pins = [0, 0]
        def output(index):
            def write(value):
                self.pins[index] = value
                self.assertLessEqual(sum(self.pins), 1)
            return SimpleNamespace(value=write)
        clock = SimpleNamespace(ticks_ms=lambda: self.now, ticks_diff=lambda a,b:a-b,
                                ticks_add=lambda a,b:a+b)
        self.drive = compressor.Drive(output(0), output(1), clock)

    def test_startup_delay_and_hysteresis(self):
        self.assertEqual(self.drive.update(30, False), 'OFF')
        self.now = app_config.MIN_OFF_MS
        self.assertEqual(self.drive.update(28, False), 'LOW')
        self.assertEqual(self.drive.update(27.5, False), 'LOW')
        self.assertEqual(self.drive.update(27, False), 'OFF')
        self.assertEqual(self.drive.update(30, False), 'OFF')

    def test_boost_interlock(self):
        self.now = app_config.MIN_OFF_MS
        self.drive.update(29, False)
        self.assertEqual(self.drive.update(28, True), 'HIGH')
        self.assertEqual(self.drive.update(27, False), 'HIGH')
        self.assertEqual(self.drive.update(26.5, False), 'OFF')
        self.assertEqual(self.pins, [0,0])

    def test_bad_samples(self):
        for value in (None, float('nan'), 85, -127, 126):
            self.now += app_config.MIN_OFF_MS
            self.assertEqual(self.drive.update(29, False), 'LOW')
            self.assertEqual(self.drive.update(value, False), 'OFF')
            self.assertEqual(self.pins, [0,0])

    def test_health(self):
        h = dict(temperature=1, display=2, energy=3)
        with patch.object(time,'ticks_diff',lambda a,b:a-b,create=True):
            self.assertTrue(app_main.healthy(4,h,True))
            self.assertFalse(app_main.healthy(5001,h,True))
            self.assertFalse(app_main.healthy(4,h,False))
            del h['energy']
            self.assertFalse(app_main.healthy(4,h,True))

    def test_button_is_not_recovery(self):
        self.assertNotIn(config.RECOVERY_PIN, (0,6,7,8,11,12,13,14,15,20,26,27,28))

    def test_web(self):
        tasks = SimpleNamespace(TASKS={}, requested=False)
        mods = dict(uasyncio=asyncio, task_handler=tasks, time_handler=Mock(),
                    controller=SimpleNamespace(DISPLAY_DATA={}),
                    secret=SimpleNamespace(WEB_PASSWORD='å', WEB_NAME='test'))
        with patch.dict(sys.modules, mods):
            import web_server as web
            self.assertEqual(web.url_decode('%C3%A5'), 'å')
            with self.assertRaises(ValueError):
                web.safe_join_data('../secret.py')
            with patch.object(web.cfg,'WEB_NAME','test'), patch.object(web, 'get_ram_kb',return_value=(0,0)), patch.object(web,'get_start_time_str',return_value=''), patch.object(web,'get_uptime',return_value=''), patch.object(web,'get_tasks_status',return_value=[]):
                self.assertIn('test',__import__("status_head")._HTML_HEAD_AND_BODY_1.format(**web._build_status_values()))
            async def post(body):
                reader = asyncio.StreamReader()
                reader.feed_data(b'POST /ota HTTP/1.1\r\nContent-Length: %d\r\n\r\n'%len(body)+body)
                reader.feed_eof()
                writer = Mock()
                from unittest.mock import AsyncMock
                writer.awrite = writer.aclose = writer.drain = AsyncMock()
                await web.handle_client(reader,writer)
            asyncio.run(post(b'pwd=bad'))
            self.assertFalse(tasks.requested)
            asyncio.run(post(b'pwd=%C3%A5'))
            self.assertTrue(tasks.requested)
