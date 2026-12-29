#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import os, sys, time, unittest, tempfile
from pathlib import Path
from unittest.mock import patch, mock_open
from types import SimpleNamespace
import test_v10
import eventlog as log

class Events(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.tick=0
        self.clock=SimpleNamespace(start_time_s=1798243200,uptime_ms=lambda:self.tick,
            timestamp=lambda epoch=None:time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(
                self.clock.start_time_s+self.tick//1000 if epoch is None else epoch)))
        self.patch=patch.multiple(log, ROOT=tmp.name,clock=self.clock,pending=[],states={},
                                   last_day='',last_try=None,warning='')
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_calendar_retention(self):
        keep=['2026-12-03_log.txt','2027-01-01_log.txt','(2026, 1, 1)_old.txt',
              'None_app_main.update_display.txt','2025-02-31_log.txt','misc.txt']
        for name in keep+['2026-12-02_log.txt']:
            (self.dir/name).touch()
        log.prune('2027-01-01')
        self.assertEqual(set(log.files()),set(keep))

    def test_midnight_and_offline(self):
        self.clock.start_time_s=0
        log.event('WiFi')
        log.flush()
        self.assertEqual(log.files(),[])
        self.clock.start_time_s=1798243199
        self.tick=3000
        log.event('NTP')
        log.flush()
        self.assertEqual(len(log.files()),2)
        self.assertIn('23:59:59  WiFi',(self.dir/log.files()[1]).read_text())
        self.assertIn('00:00:02  NTP',(self.dir/log.files()[0]).read_text())

    def test_reset_and_rollback(self):
        (self.dir/'rollback.txt').write_text('OTA rollback B -> A')
        log.start(SimpleNamespace(version=15,slot='A',trial=True),self.clock,
                  SimpleNamespace(reset_cause=lambda:4,WDT_RESET=4))
        log.flush()
        self.assertEqual(len(log.files()),1)
        data=(self.dir/log.files()[0]).read_text()
        for text in ['watchdog','OTA rollback B -> A','OTA provstart']:
            self.assertIn(text,data)

    def test_limits(self):
        for i in range(50):
            log.change('sensor',True,'sensorfel')
        self.assertEqual(len(log.pending),1)
        with patch.object(os,'statvfs',return_value=(4096,0,0,1)):
            log.flush()
        self.assertTrue(log.warning)
        self.assertEqual(log.files(),[])
        for i in range(50):
            log.event('test')
        self.assertEqual(len(log.pending),24)
        with patch.object(log,'LIMIT',100):
            log.flush(True)
        self.assertLessEqual((self.dir/log.files()[0]).stat().st_size,100)

    def test_write_error(self):
        log.event('Test')
        with patch('builtins.open',side_effect=OSError('full')):
            log.flush()
        self.assertTrue(log.warning)
        self.assertEqual(len(log.pending),1)

    def test_log_routes(self):
        page=test_v10.Layout()
        page.setUp()
        self.addCleanup(page.doCleanups)
        import preferences
        name='2026-12-26_log.txt'
        (self.dir/name).write_text('ok')
        self.assertIn('Händelseloggar',page.request('/settings'))
        self.assertIn('200 OK',page.request('/log/view?name='+name))
        self.assertIn('attachment',page.request('/log/download?name='+name))
        for bad in ['../secret.py','%2Fdata%2Fx.txt','..%2Fdata%2Fx.txt','a%5Cb.txt','%22.txt']:
            self.assertIn('404 Not Found',page.request('/log/view?name='+bad))
        body='name='+name+'&pwd=test'
        self.assertIn('403 Forbidden',page.request('/log/delete',body))
        self.assertTrue((self.dir/name).exists())
        self.assertIn('303 See Other',page.request('/log/delete',body+'&key='+preferences.nonce))
        self.assertFalse((self.dir/name).exists())

    def test_sensor_loss_logged_once(self):
        import asyncio, gc
        from unittest.mock import MagicMock
        mods={k:MagicMock() for k in ('network','machine','picographics','onewire','ds18x20','secret','ntptime')}
        mods['uasyncio']=asyncio
        with patch.dict(sys.modules,mods), patch.object(time,'ticks_ms',return_value=0,create=True), patch.object(time,'ticks_diff',lambda a,b:a-b,create=True):
            import controller
            controller.sensor_fault('Givarfel - OFF')
            controller.sensor_fault('Givarfel - OFF')
            self.assertEqual(controller.drive.mode,'OFF')
            self.assertEqual([x[1] for x in log.pending],['Givarfel - OFF'])

    def test_stalled_task_event(self):
        import asyncio
        from unittest.mock import MagicMock
        with patch.dict(sys.modules,dict(machine=MagicMock(),uasyncio=asyncio)),patch.object(time,'ticks_diff',lambda a,b:a-b,create=True):
            import task_handler as task
            task.START_MS={k:20000 for k in ('temperature','display','wifi','clock','web')}
            task.START_MS['display']=0
            task.TASKS={'display':MagicMock()}
            task.FACTORIES={'display':MagicMock()}
            with patch.object(task,'start') as restart:
                task.restart_stale(20000)
                restart.assert_called_once()
            self.assertIn('display',log.pending[0][1])

    def test_diagnostics_bound_to_attempt(self):
        with patch.dict(sys.modules,dict(machine=SimpleNamespace())):
            import ota.boot as boot
        state=dict(seq=22,floor=23)
        ctx=SimpleNamespace(trial=True,state=state,phase='DS18B20')
        with patch.object(boot,'TRACE',str(self.dir/'trace')):
            boot.trace(ctx,'ValueError')
            self.assertEqual(boot.last_attempt(state),'v23 DS18B20 ValueError')
            self.assertNotIn('DS18B20',boot.last_attempt(dict(seq=23,floor=24)))
            with patch('builtins.open',side_effect=OSError('full')):
                boot.trace(ctx,'MemoryError')
                self.assertEqual(boot.last_attempt(state),'v23 fas okand')

    def test_diagnostics_in_old_log_format(self):
        with patch.dict(sys.modules,dict(machine=SimpleNamespace())):
            import ota.boot as boot
        with patch.object(os,'mkdir'),patch('builtins.open',mock_open()) as f:
            boot.note_rollback('B','A','v23 INA260 OSError WDT_RESET')
            line=f().write.call_args.args[0]
        self.assertLessEqual(len(line),100)
        (self.dir/'rollback.txt').write_text(line)
        log.start(SimpleNamespace(version=21,slot='A',trial=False),self.clock,
                  SimpleNamespace(reset_cause=lambda:1,WDT_RESET=1))
        self.assertTrue(any('v23 INA260 OSError WDT_RESET' in msg for _,msg in log.pending))

    def test_rollback_marker(self):
        with patch.dict(sys.modules,dict(machine=SimpleNamespace())):
            import ota.boot as boot
        with patch.object(os,'mkdir'),patch('builtins.open',mock_open()) as f:
            boot.note_rollback('B','A')
            f().write.assert_called_once_with('OTA rollback B -> A\n')
        with patch.object(os,'mkdir'),patch('builtins.open',side_effect=OSError('full')):
            boot.note_rollback('B','A')
