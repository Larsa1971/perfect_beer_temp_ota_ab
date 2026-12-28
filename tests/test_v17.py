#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import unittest
from unittest.mock import patch,Mock
import test_v10

class Status(unittest.TestCase):
    def test_panel(self):
        page=test_v10.Layout()
        page.setUp()
        self.addCleanup(page.doCleanups)
        w=page.web
        with patch.object(w,'get_ram_kb',return_value=(0,0)),patch.object(w,'get_start_time_str',return_value=''),patch.object(w,'get_uptime',return_value=''),patch.object(w,'get_tasks_status',return_value=[]):
            html=page.request('/')
        for k in ('ota_last','ota_next','ota_remote','ota_install'):
            self.assertIn('id="'+k+'"',html)
            self.assertIn('setText("'+k+'"',html)

    def test_times(self):
        page=test_v10.Layout()
        page.setUp()
        self.addCleanup(page.doCleanups)
        w=page.web
        clock=Mock(start_time_s=1000)
        clock.timestamp.side_effect=str
        tasks=Mock(check_time=22,install_time=12,next_check=7000)
        t=Mock()
        t.ticks_diff.return_value=6000
        t.time.return_value=1200
        out={'ota_remote':'v17'}
        with patch.multiple(w,time_handler=clock,task_handler=tasks,time=t),patch.object(w.cfg,'AUTO_OTA',True):
            w.ota_info(out)
            self.assertEqual(out,dict(ota_remote='v17',ota_last='1022',ota_install='1012',ota_next='1206'))
            w.cfg.AUTO_OTA=False
            w.ota_info(out)
            self.assertEqual(out['ota_next'],'Av')
