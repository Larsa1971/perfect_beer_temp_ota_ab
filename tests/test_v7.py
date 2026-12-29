#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import sys, time, gc, asyncio, unittest
from pathlib import Path
from unittest.mock import patch, MagicMock, mock_open
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'app'), str(ROOT/'device')]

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
            self.c.daily_ms = 86400000
            self.c.daily_Ah = 12.0
            with patch('builtins.open',mock_open()) as log:
                self.c.roll_daily_if_needed((day[0],day[1],day[2]+1))
            log.assert_called_once_with('/data/'+expected+'_12.00Ah_0.500A.txt','w')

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

    def test_partial_day(self):
        c=self.c
        c.current_day_key=(2026,12,29)
        with patch.object(time,'ticks_ms',side_effect=[0,5000,20000,25000]):
            for _ in range(4):
                c.update_energy_accumulators(0.052,0.65)
        self.assertEqual(c.daily_ms,10000)
        with patch('builtins.open',mock_open()) as log:
            c.roll_daily_if_needed((2026,12,30))
            log.assert_called_once_with('/data/2026-12-29_0.00Ah_0.052A.txt','w')
            log().write.assert_any_call('Snitt 0.052 A\nSnitt 0.650 W\n')
            log().write.assert_any_call('Mättid 10000 ms (0.0028 h)\n')
        self.assertEqual(c.daily_ms,0)

    def test_missing_samples(self):
        self.rollover('OFF')().write.assert_any_call('Snitt -- A\nSnitt -- W\n')

    def test_checkpoint_midnight(self):
        import daily_store, tempfile
        c=self.c
        c.current_day_key=(2026,12,29)
        c.daily_ms,c.daily_Ah,c.daily_Wh=3600000,0.052,0.65
        c.comp_on_seconds_today=960
        c.daily_history.append(dict(day=(2026,12,28),ms=3000,Ah=0.02,Wh=0.3))
        with tempfile.TemporaryDirectory() as tmp,patch.object(daily_store,'PATH',tmp+'/snapshot'):
            daily_store.save(c,23)
            c.current_day_key=None
            c.daily_history.clear()
            c.daily_ms=c.daily_Ah=c.daily_Wh=c.comp_on_seconds_today=0
            daily_store.restore(c,23)
            self.assertEqual(c.get_yesterday_values(),('2026-12-28',0.02,0.3))
            self.assertEqual(c.comp_on_hours,960/3600)
            with patch('builtins.open',mock_open()) as log:
                c.roll_daily_if_needed((2026,12,30))
                log().write.assert_any_call('Snitt 0.052 A\nSnitt 0.650 W\n')
            self.assertEqual(c.comp_on_seconds_yesterday,960)
            self.assertEqual(c.daily_ms,0)
            daily_store.restore(c,23)
            self.assertEqual(c.current_day_key,(2026,12,30))

    def test_bad_checkpoint(self):
        import daily_store,tempfile
        with tempfile.TemporaryDirectory() as tmp,patch.object(daily_store,'PATH',tmp+'/snapshot'):
            self.c.current_day_key=(2026,12,29)
            daily_store.save(self.c,22)
            self.c.current_day_key=None
            daily_store.restore(self.c,23)
            self.assertIsNone(self.c.current_day_key)
            Path(daily_store.PATH).write_text('[')
            daily_store.restore(self.c,23)
            self.assertIsNone(self.c.current_day_key)

    def test_power_buttons(self):
        import powerdown
        c=self.c
        b=powerdown.Buttons()
        def poll(t,stat1,stat2):
            c.trigger_pin_13.value.return_value=int(not stat1)
            c.trigger_pin_15.value.return_value=int(not stat2)
            return b.poll(c,t)
        c.trigger_pin_13=MagicMock()
        c.trigger_pin_15=MagicMock()
        self.assertFalse(poll(0,True,True))
        self.assertFalse(poll(4000,True,True))
        self.assertFalse(poll(4100,False,False))
        self.assertFalse(poll(4200,True,False))
        self.assertFalse(poll(4300,True,True))
        self.assertFalse(poll(7299,True,True))
        self.assertTrue(poll(7300,True,True))
        self.assertFalse(poll(11000,True,True))
        self.assertFalse(poll(11500,False,True))
        self.assertFalse(poll(12000,True,True))
        self.assertFalse(poll(15000,True,True))
        self.assertFalse(poll(16000,False,False))
        self.assertFalse(poll(17000,True,True))
        self.assertTrue(poll(20000,True,True))

    def power_snapshot(self):
        import powerdown,tempfile
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cm=patch.object(powerdown,'PATH',tmp.name+'/daily-power.json')
        cm.start()
        self.addCleanup(cm.stop)
        c=self.c
        c.current_day_key=(2026,12,31)
        c.daily_ms,c.daily_Ah,c.daily_Wh=3600000,0.052,0.65
        c.comp_on_seconds_today,c.comp_on_seconds_yesterday=210,56
        c.daily_history.append(dict(day=(2026,12,30),ms=60000,Ah=0.1,Wh=1.0))
        c.drive.mode='LOW'
        c.COMPRESSOR_LOW.value.return_value=0
        c.COMPRESSOR_HIGH.value.return_value=0
        with patch.object(c,'_update_comp_tracking') as tracking,patch.object(powerdown.os,'sync',create=True):
            powerdown.save(c)
            tracking.assert_called_once_with('OFF')
        self.assertEqual(c.drive.mode,'OFF')
        c.current_day_key=None
        c.daily_ms=c.daily_Ah=c.daily_Wh=c.comp_on_seconds_today=c.comp_on_seconds_yesterday=0
        c.daily_history.clear()
        c.restore_power=lambda day:powerdown.restore(c,day)
        return Path(powerdown.PATH)

    def test_power_same_day_after_ntp(self):
        path=self.power_snapshot()
        c=self.c
        c.time_handler.start_time_s=0
        c._update_comp_tracking('OFF')
        self.assertTrue(path.exists())
        c.time_handler.start_time_s=1
        with patch.object(time,'time',return_value=1798718400):
            c._update_comp_tracking('OFF')
        self.assertEqual(c.current_day_key,(2026,12,31))
        self.assertEqual((c.daily_ms,c.daily_Ah,c.daily_Wh),(3600000,0.052,0.65))
        self.assertEqual((c.comp_on_seconds_today,c.comp_on_seconds_yesterday),(210,56))
        self.assertEqual(c.get_yesterday_values()[0],'2026-12-30')
        self.assertFalse(path.exists())

    def power_later(self,day):
        import builtins
        path=self.power_snapshot()
        original=builtins.open
        log=mock_open()
        def route(name,*args):
            if str(name).startswith('/data/'):
                return log(name,*args)
            return original(name,*args)
        with patch('builtins.open',route):
            self.c.restore_power(day)
        log.assert_called_once_with('/data/2026-12-31_0.05Ah_0.052A.txt','w')
        self.assertEqual(self.c.current_day_key,day)
        self.assertEqual((self.c.daily_ms,self.c.daily_Ah,self.c.daily_Wh),(0,0,0))
        self.assertFalse(path.exists())

    def test_power_new_year(self):
        self.power_later((2027,1,1))
        self.assertEqual(self.c.comp_on_seconds_yesterday,210)
        self.assertEqual(self.c.get_yesterday_values(),('2026-12-31',0.052,0.65))

    def test_power_multiple_days(self):
        self.power_later((2027,1,5))
        self.assertEqual(self.c.comp_on_seconds_yesterday,0)
        self.assertEqual(self.c.get_yesterday_values(),(None,0,0))

    def test_power_corrupt(self):
        path=self.power_snapshot()
        path.write_bytes(path.read_bytes()+b'x')
        self.c.restore_power((2026,12,31))
        self.assertEqual(self.c.daily_ms,0)
        self.assertTrue(path.exists())

    def test_power_failure_no_safe_message(self):
        import powerdown
        with patch.object(powerdown,'save',side_effect=OSError('full')),patch.object(powerdown,'show') as show:
            powerdown.shutdown(self.c,MagicMock())
            show.assert_not_called()
            self.assertIn('misslyckades',self.c.power_notice[0])

    def test_power_wait_then_restart(self):
        import powerdown
        c=self.c
        ctx=MagicMock()
        class Restart(BaseException):
            pass
        with patch.object(powerdown,'save'), patch.object(powerdown,'show') as show, \
                patch.object(c.eventlog,'flush'), patch.object(time,'sleep_ms',create=True), \
                patch.object(powerdown.Buttons,'poll',side_effect=[False,False,True]), \
                patch.object(c.task_handler.machine,'reset',side_effect=Restart) as reset:
            with self.assertRaises(Restart):
                powerdown.shutdown(c,ctx)
            self.assertEqual(show.call_args_list[0].args[2],'Du kan stänga av nu')
            self.assertGreaterEqual(ctx.feed.call_count,3)
            reset.assert_called_once()

    def test_power_clock_required(self):
        import powerdown
        self.c.time_handler.start_time_s=0
        with patch.object(powerdown,'save') as save:
            powerdown.shutdown(self.c,MagicMock())
            save.assert_not_called()
            self.assertIn('klockan',self.c.power_notice[0])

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
