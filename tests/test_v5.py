#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import asyncio
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch, Mock, mock_open
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))

class Version5(unittest.TestCase):
    def setUp(self):
        mods = dict(machine=Mock(), network=Mock(), secret=Mock(), uasyncio=asyncio, ntptime=Mock())
        for cm in [patch.dict(sys.modules,mods), patch.object(time,'ticks_ms',return_value=0,create=True),
                   patch.object(time,'ticks_diff',lambda a,b:a-b,create=True)]:
            cm.start()
            self.addCleanup(cm.stop)
        import task_handler, time_handler, wifi_manager
        self.t, self.clock, self.w = task_handler, time_handler, wifi_manager

    def test_trial_and_confirm(self):
        ctx = SimpleNamespace(state=dict(active='B',previous=None),trial=True, slot='A')
        with patch('builtins.open',mock_open(read_data='{"version":4}')):
            self.t.slot_info(ctx)
            self.assertEqual(self.t.system['reserve'],'B (v4)')
            ctx.trial=False
            ctx.state.update(active='A',previous='B')
            self.t.slot_info(ctx)
            self.assertEqual(self.t.system['boot_status'],'Bekräftad')
            self.assertEqual(self.t.system['reserve'],'B (v4)')

    def test_errors(self):
        self.assertIn('404',self.t.ota_error(OSError('HTTP response: HTTP/1.1 404')))
        self.assertIn('signatur',self.t.ota_error(ValueError('invalid manifest signature')))
        self.assertIn('lagring',self.t.ota_error(OSError('flash')))

    def test_unset_clock(self):
        self.assertEqual(self.clock.timestamp(),'Väntar på tid')

    def test_wifi_retry(self):
        waits=[]
        self.w.wlan.ifconfig.return_value=("192.0.2.1",)
        async def pause(n):
            waits.append(n)
            if len(waits)==4:
                raise asyncio.CancelledError
        with patch.object(self.w,'connect_once',side_effect=[False,False,False,True]), patch.object(asyncio,'sleep',pause):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(self.w.monitor_wifi())
        self.assertEqual(waits,[2,4,8,3])
        self.w.wlan.active.assert_called_with(False)
        self.assertEqual(self.t.wifi_status,'Ansluten')

    def test_clock_retry(self):
        self.w.wlan.isconnected.return_value=True
        self.clock.ntptime.settime.side_effect=[OSError(110),None]
        now=[0]
        async def pause(n):
            now[0]+=1000
            if now[0]>5000:
                raise asyncio.CancelledError
        with patch.object(time,'ticks_ms',lambda:now[0]), patch.object(asyncio,'sleep',pause), patch.object(self.clock,'get_swedish_time_tuple',return_value=(2026,1,1,0,0,0)):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(self.clock.periodic_time_sync())
        self.assertEqual(self.t.clock_status,'Synkroniserad')
        self.assertEqual(self.clock.ntptime.settime.call_count,2)
