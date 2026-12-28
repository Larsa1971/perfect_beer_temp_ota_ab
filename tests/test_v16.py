#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import json
from unittest import TestCase
import test_v9
import settings as st
import eventlog
from unittest.mock import patch

class Advanced(TestCase):
    setUp = test_v9.Preferences.setUp

    def test_roundtrip(self):
        old = {k:v for k,v in st.defaults.items() if k not in st.advanced}
        old.update(high_min=25.5,name='Testpanel')
        self.file.write_text(json.dumps(dict(schema=1,values=old)))
        st.load(self.old)
        self.assertEqual(st.current,dict(old,**st.advanced))
        d = dict(st.current,sample=4,auto_ota=0,logging=0,days=45,wifi_retry=50,ntp_retry=10)
        st.save(d)
        self.assertEqual(json.loads(self.file.read_text())['values'],old)
        self.assertEqual(st.cfg.SAMPLE_MS,2000)
        st.load(self.old)
        self.assertEqual(st.current,d)
        self.assertEqual(st.cfg.MAXLEN,5400)
        self.assertEqual((st.cfg.WIFI_RETRY_S,st.cfg.NTP_RETRY_S),(50,10))
        self.assertFalse(st.cfg.AUTO_OTA)
        self.assertFalse(eventlog.enabled)
        self.assertEqual(eventlog.KEEP,45)

    def test_limits(self):
        for k,_,lo,hi in st.fields:
            if k in st.advanced:
                for v in (lo-1,hi+1,True,2.1):
                    with self.assertRaises(ValueError):
                        st.validate(dict(st.defaults,**{k:v}))

    def test_disabled(self):
        with patch.object(eventlog,'pending',[(0,'test')]), patch.object(eventlog,'prune') as prune:
            eventlog.configure(False,1)
            eventlog.event('test')
            eventlog.flush(True)
            self.assertFalse(eventlog.pending)
            prune.assert_not_called()
