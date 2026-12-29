#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import asyncio
import json
import sys
import time
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
import test_v9, test_v10, test_ota
import settings as st

class Options(unittest.TestCase):
    setUp = test_v9.Preferences.setUp

    def test_v19_defaults_and_saved(self):
        self.assertEqual(tuple(st.defaults[k] for k in ('ota','gc','off')), (720,3,180))
        st.write_settings(st.PATH,dict(st.current,ota=60,gc=5))
        st.load(self.old)
        self.assertEqual((st.config.OTA_INTERVAL_MS,st.memory_stats.INTERVAL_MS),(3600000,5000))

    def test_allowed(self):
        for minutes in (60,360,720,1440):
            st.save(dict(st.current,ota=minutes))
            self.assertEqual(st.config.OTA_INTERVAL_MS,minutes*60000)
        for minutes in (1,5,90,359,721,1441):
            with self.assertRaises(ValueError):
                st.save(dict(st.current,ota=minutes))

    def test_old_interval(self):
        st.write_settings(st.PATH,dict(st.current,ota=90,low_max=31))
        st.load(self.old)
        self.assertEqual((st.current['ota'],st.current['low_max']),(360,31))

    def test_menu(self):
        page=test_v10.Layout()
        page.setUp()
        self.addCleanup(page.doCleanups)
        options=page.request('/settings').split('<select name="ota">')[1].split('</select>')[0]
        self.assertEqual(options.count('<option'),4)
        self.assertIn('value="720" selected>12 timmar',options)
        for h in (6,12,24):
            self.assertIn('>%d timmar'%h,options)

class Wireless(unittest.TestCase):
    setUpClass = classmethod(test_ota.OTA.setUpClass.__func__)
    tearDownClass = classmethod(test_ota.OTA.tearDownClass.__func__)
    tearDown = test_ota.OTA.tearDown

    def setUp(self):
        test_ota.OTA.setUp(self)
        self.device=Mock()
        self.ctx=Mock(trial=False,state=self.store.load(),store=self.store)
        self.c=Mock(temperature_c=24, current_day_key=(2026,12,29), daily_ms=3600000,
                    daily_Ah=0.052, daily_Wh=0.65, daily_history=[],
                    comp_on_seconds_today=120, comp_on_seconds_yesterday=45)
        self.checkpoint=self.root/'daily-ota.json'
        path=patch('daily_store.PATH',str(self.checkpoint))
        path.start()
        self.addCleanup(path.stop)
        self.c.drive.mode='OFF'
        self.client=Mock(wraps=test_ota.Transport(self.tree))
        async def sample(ms):
            self.ch.tasks.HEALTH['temperature']+=1
        for cm in (patch.dict(sys.modules,dict(machine=self.device,trust=SimpleNamespace(PUBLIC_KEY=self.key),uasyncio=asyncio)),
                   patch.object(time,'ticks_ms',return_value=100,create=True),
                   patch.object(time,'ticks_diff',side_effect=lambda a,b:a-b,create=True),
                   patch.object(asyncio,'sleep_ms',sample,create=True),
                   patch('ota.http.GitHub',return_value=self.client)):
            cm.start()
            self.addCleanup(cm.stop)
        import channel
        self.ch=channel
        self.ch.tasks.HEALTH['temperature']=1
        self.stage=self.root/'download'
        for cm in (patch.object(channel,'STAGE',str(self.stage)),
                   patch.object(channel,'sys',SimpleNamespace(implementation=SimpleNamespace(version=(1,29,0)))),
                   patch('ota.updater.Updater',side_effect=lambda store,transport,key,runtime,feed:test_ota.Updater(store,transport,key,runtime,str(self.slots),feed))):
            cm.start()
            self.addCleanup(cm.stop)

    def test_one_signed_snapshot(self):
        asyncio.run(self.ch.check(self.ctx,self.c))
        self.assertEqual(self.client.get.call_count,2)
        self.assertEqual(self.client.fetch.call_count,1)
        self.assertEqual(self.store.load()['pending'],'B')
        self.device.reset.assert_called_once()
        import daily_store
        self.c.daily_ms=0
        daily_store.restore(self.c,self.store.load()['floor'])
        self.assertEqual(self.c.daily_ms,3600000)
        self.assertFalse(self.checkpoint.exists())
        self.assertFalse(self.stage.exists())

    def test_checkpoint_failure_before_trial(self):
        with patch('daily_store.save',side_effect=OSError('full')),self.assertRaises(OSError):
            asyncio.run(self.ch.check(self.ctx,self.c))
        self.assertIsNone(self.store.load()['pending'])
        self.device.reset.assert_not_called()

    def test_interrupted(self):
        self.client.fetch.side_effect=OSError('offline')
        with self.assertRaises(OSError):
            asyncio.run(self.ch.check(self.ctx,self.c))
        self.assertFalse(self.stage.exists())
        self.assertIsNone(self.store.load()['pending'])

    def test_cooling(self):
        self.c.drive.mode='LOW'
        with self.assertRaises(self.ch.Interrupted):
            asyncio.run(self.ch.check(self.ctx,self.c))
        self.client.get.assert_not_called()

    def test_stale(self):
        with patch.object(time,'ticks_ms',return_value=6000):
            with self.assertRaises(self.ch.Interrupted):
                asyncio.run(self.ch.check(self.ctx,self.c))
        self.c.sensor_fault.assert_called_once()
        self.client.get.assert_not_called()

    def test_errors(self):
        self.assertIn('RAM',self.ch.tasks.ota_error(MemoryError()))
        self.assertIn('Tidsgräns',self.ch.tasks.ota_error(OSError(110)))
