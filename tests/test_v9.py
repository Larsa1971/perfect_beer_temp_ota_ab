#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'app'),str(ROOT/'device')]
import settings as st

class Preferences(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name)/'settings.json'
        cm = patch.object(st,'PATH',str(self.file))
        cm.start()
        self.addCleanup(cm.stop)
        self.addCleanup(st.apply,st.defaults.copy(),True)
        self.old = SimpleNamespace(WEB_NAME='Testpanel',WEB_BREDD=700)
        st.load(self.old)

    def test_migration(self):
        self.assertEqual(st.current['name'],'Testpanel')
        self.assertFalse(st.save(st.current))
        self.assertFalse(self.file.exists())

    def test_limits(self):
        for k,v in [('high_max',28.1),('high_min',28),('off',179),
                    ('hours',7),('name',' '),('gc',0),('wifi',0),('ota',1),
                    ('ntp',0),('width',320.1),('alarm',float('nan')),('blink',True)]:
            with self.assertRaises(ValueError):
                st.save(dict(st.current,**{k:v}))
        self.assertFalse(self.file.exists())

    def test_live_and_restart(self):
        st.save(dict(st.current,hours=2,off=240,low_max=28.2,gc=4,ota=360))
        self.assertEqual(st.cfg.MAXLEN,10800)
        self.assertEqual(st.cfg.MIN_OFF_MS,240000)
        self.assertEqual(st.cfg.LOW_TEMP_MAX,28.2)
        self.assertEqual(st.memory_stats.INTERVAL_MS,4000)
        self.assertEqual(st.config.OTA_INTERVAL_MS,21600000)
        st.load(self.old)
        self.assertEqual(st.cfg.MAXLEN,3600)
        self.assertEqual(st.cfg.MAX_TIME,'2h')
        with patch.object(st.gc,'mem_free',return_value=66000,create=True):
            with self.assertRaises(ValueError):
                st.save(st.defaults.copy())

    def test_backup(self):
        st.save(dict(st.current,width=750))
        st.save(dict(st.current,width=850))
        self.file.write_text('{')
        st.load(self.old)
        self.assertEqual(st.current['width'],750)
        self.assertTrue(st.save(st.defaults.copy()))
        self.assertEqual(st.read(st.PATH),st.defaults)

    def test_lost_power(self):
        st.save(dict(st.current,width=750))
        rename=st.os.rename
        def fail(a,b):
            if a.endswith('.tmp'):
                raise OSError()
            rename(a,b)
        with patch.object(st.os,'rename',fail):
            with self.assertRaises(OSError):
                st.save(dict(st.current,width=900))
        st.load(self.old)
        self.assertEqual(st.current['width'],750)

    def test_unknown(self):
        self.file.write_text(json.dumps({'schema':2}))
        st.load(self.old)
        with self.assertRaises(ValueError):
            st.save(st.defaults.copy())

    def test_invalid_fallback(self):
        self.file.write_text('broken')
        st.load(self.old)
        self.assertEqual(st.cfg.WEB_NAME,'Testpanel')
        self.assertEqual(st.cfg.MIN_OFF_MS,180000)

    def test_independent_limits(self):
        for changes in (dict(high_min=27,high_max=28),dict(high_max=26.9),
                        dict(low_min=27.6),dict(high_max=27)):
            st.validate(dict(st.defaults,**changes))
        with self.assertRaisesRegex(ValueError,'HIGH stopp ≤ LOW stopp'):
            st.validate(dict(st.defaults,high_min=27.1))
        with self.assertRaisesRegex(ValueError,'HIGH start ≤ LOW start'):
            st.validate(dict(st.defaults,high_max=28.1))

    def test_alarm_independent(self):
        for alarm in ('28','26,25','0','-60','100'):
            form={k:str(v) for k,v in st.defaults.items()}
            form['alarm']=alarm
            self.assertEqual(st.validate(form,True)['alarm'],float(alarm.replace(',','.')))
