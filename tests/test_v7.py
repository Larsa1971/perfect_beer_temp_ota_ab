#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import sys, time, gc, asyncio, unittest
from pathlib import Path
from unittest.mock import patch, MagicMock, mock_open
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))

class V7(unittest.TestCase):
    def setUp(self):
        modules={n:MagicMock() for n in ('network','machine','picographics','onewire','ds18x20','secret','ntptime')}
        modules['uasyncio']=asyncio
        for cm in [patch.dict(sys.modules,modules),patch.object(time,'ticks_ms',return_value=0,create=True),
                   patch.object(time,'ticks_diff',lambda a,b:a-b,create=True),
                   patch.object(time,'ticks_us',return_value=100,create=True),
                   patch.object(gc,'mem_free',return_value=120000,create=True)]:
            cm.start()
            self.addCleanup(cm.stop)
        import controller as c
        self.c=c
        c.time_handler.start_time_s=1
        c.time_handler.get_swedish_time_tuple=time.gmtime
        self.midnight=1797984000

    def rollover(self,mode):
        c=self.c
        log=mock_open()
        with patch.object(time,'time',side_effect=[self.midnight-2,self.midnight+1,self.midnight+1]),patch('builtins.open',log):
            c._update_comp_tracking(mode)
            c.comp_on_seconds_today=176
            c.daily_Wh=4.5
            c._update_comp_tracking(mode)
            c._update_comp_tracking(mode)
        self.assertEqual(len(c.daily_history),1)
        self.assertEqual(c.daily_Wh,0)
        self.assertEqual(c.daily_history[0]['Wh'],4.5)
        log.assert_called_once()
        return log

    def test_daily_filename(self):
        for day, expected in [((2027,1,1),'2027-01-01'), ((2026,12,25),'2026-12-25')]:
            self.c.current_day_key = day
            self.c.daily_Ah = 12.0
            with patch('builtins.open',mock_open()) as log:
                self.c.roll_daily_if_needed((day[0],day[1],day[2]+1))
            log.assert_called_once_with('/data/'+expected+'_12.00Ah_0.50A.txt','w')

            self.assertEqual(log().write.call_args_list[0].args[0].splitlines()[0],expected)

    def test_midnight_off(self):
        log=self.rollover('OFF')
        self.assertEqual(self.c.comp_on_seconds_yesterday,176)
        self.assertEqual(self.c.comp_on_seconds_today,0)
        log().write.assert_any_call('Kompressor 176 sekunder\n')

    def test_midnight_running(self):
        self.rollover('LOW')
        self.assertEqual(self.c.comp_on_seconds_yesterday,178)
        self.assertEqual(self.c.comp_on_seconds_today,1)

    def test_gc(self):
        m=self.c.memory_stats
        with patch.object(m,'_last',0),patch.object(gc,'collect') as collect,patch.object(gc,'mem_free',side_effect=[95000,81000,80000,120000]),patch.object(time,'ticks_us',side_effect=[10,70]):
            m.poll(m.INTERVAL_MS-1)
            collect.assert_not_called()
            m.poll(m.INTERVAL_MS)
            collect.assert_called_once()
            self.assertEqual(m.stats['gc_freed'],40000)
            self.assertEqual(m.stats['gc_us'],60)
            self.assertEqual(m.stats['ram_low'],80000)

    def test_fault_categories(self):
        c=self.c
        c.ds_sensor.read_temp.return_value=28
        for err,reason in [(MemoryError(),'Minnesfel'),(ValueError(),'Programfel')]:
            async def delay(ms):
                if ms==1250:raise asyncio.CancelledError
            with patch.object(c,'update_temp_history',side_effect=err),patch.object(asyncio,'sleep_ms',delay,create=True):
                with self.assertRaises(asyncio.CancelledError):
                    asyncio.run(c.read_temperature())
            self.assertIn(reason,c.DISPLAY_DATA['comp_status'])
            self.assertEqual(c.drive.mode,'OFF')
