#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""One simulated startup with no network or connected Pico."""
import asyncio
import gc
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'app'), str(ROOT/'device')]

class Runtime(unittest.TestCase):
    def test_trial_and_sensor_loss(self):
        machine = MagicMock()
        machine.Pin.return_value.value.return_value = 1
        machine.I2C.return_value.readfrom_mem.return_value = bytes([0,1])
        sensor = MagicMock()
        sensor.read_temp.side_effect = [28, OSError('disconnected')]
        ds = MagicMock()
        ds.DS18X20.return_value = sensor
        screen = MagicMock()
        screen.PicoGraphics.return_value.measure_text.return_value = 60
        modules = dict(machine=machine, uasyncio=asyncio, secret=MagicMock(), network=MagicMock(),
                       ntptime=MagicMock(), picographics=screen, onewire=MagicMock(), ds18x20=ds)
        async def sample():
            import app_main
            ctx = MagicMock(trial=True)
            def allocate(**kwargs):
                self.assertEqual(ctx.phase, "PicoGraphics")
                self.assertNotIn("controller", sys.modules)
                return screen.PicoGraphics.return_value
            screen.PicoGraphics.side_effect = allocate
            with patch.object(os,'mkdir'):
                self.assertTrue(app_main.selftest(ctx))
            import controller as c
            screen.PicoGraphics.assert_called_once_with(display=screen.DISPLAY_PICO_DISPLAY_2, rotate=0)
            self.assertIs(c.display, screen.PicoGraphics.return_value)
            with patch.object(c, 'read_ina260_register', side_effect=[65535,0,1]):
                self.assertEqual(c.read_current(), -0.00125)
                self.assertEqual(c.read_current(), 0)
                self.assertEqual(c.read_current(), 0.00125)
            c.time_handler.get_swedish_time_tuple = time.localtime
            async def delay(ms):
                if ms == 1250:
                    if sensor.read_temp.call_count == 1:
                        self.assertEqual(c.temperature_c,28)
                        self.assertEqual(c.drive.mode,'LOW')
                    else:
                        raise asyncio.CancelledError
            c.drive.stopped = None
            with patch.object(asyncio,'sleep_ms',delay,create=True):
                with self.assertRaises(asyncio.CancelledError):
                    await c.read_temperature()
            self.assertEqual(c.drive.mode,'OFF')
            self.assertIsNone(c.temperature_c)
            self.assertNotIn('temperature',c.task_handler.HEALTH)
            with patch.object(asyncio,'sleep',side_effect=asyncio.CancelledError):
                with self.assertRaises(asyncio.CancelledError):
                    await c.update_display()
            self.assertIn('Givarfel',c.DISPLAY_DATA['comp_status'])
            ctx.confirm.assert_not_called()
        with patch.dict(sys.modules, modules), patch.object(time,'ticks_ms',return_value=0,create=True), patch.object(time,'ticks_diff',lambda a,b:a-b,create=True), patch.object(gc,'mem_free',return_value=10000,create=True), patch.object(gc,'mem_alloc',return_value=10000,create=True):
            asyncio.run(sample())
