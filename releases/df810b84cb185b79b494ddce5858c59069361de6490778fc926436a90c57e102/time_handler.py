#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import app_config as cfg
import ntptime
import time
import uasyncio as asyncio
import task_handler as tasks

start_time_s = 0
_last = time.ticks_ms()
_elapsed = 0

def uptime_ms():
    global _elapsed, _last
    now = time.ticks_ms()
    _elapsed += time.ticks_diff(now, _last)
    _last = now
    return _elapsed

def get_uptime():
    return "{:.2f} dygn".format(uptime_ms() / 86400000)

def is_summer_time(year, month, day, hour=0):
    if month not in (3, 10):
        return 3 < month < 10
    weekday = time.localtime(time.mktime((year, month, 31, 0, 0, 0, 0, 0)))[6]
    sunday = 31 - (weekday + 1) % 7
    changed = day > sunday or (day == sunday and hour >= 1)
    return changed if month == 3 else not changed

def get_swedish_time_tuple(epoch=None):
    if epoch is None:
        epoch = time.time()
    utc = time.localtime(epoch)
    offset = 2 if is_summer_time(*utc[:4]) else 1
    return time.localtime(epoch + offset * 3600)

def timestamp(epoch=None):
    if not start_time_s:
        return 'Väntar på tid'
    return '%04d-%02d-%02d %02d:%02d:%02d' % get_swedish_time_tuple(epoch)[:6]

async def periodic_time_sync(hours=24):
    global start_time_s
    from wifi_manager import wlan
    due = 0
    initial = retry = cfg.NTP_RETRY_S
    while True:
        if initial != cfg.NTP_RETRY_S:
            initial = retry = cfg.NTP_RETRY_S
            due = uptime_ms()
        tasks.feed_health('clock')
        now = uptime_ms()
        if hours != cfg.TIME_SYNC_REPEAT:
            hours = cfg.TIME_SYNC_REPEAT
            due = now
        if now >= due and wlan.isconnected():
            try:
                ntptime.settime()
                if time.localtime()[0] < 2025:
                    raise ValueError('NTP date')
                start_time_s = time.time() - uptime_ms() // 1000
                tasks.clock_status = 'Synkroniserad'
                print('NTP:', timestamp())
                due = now + hours * 3600000
                retry = cfg.NTP_RETRY_S
            except Exception as exc:
                tasks.clock_status = 'NTP-fel, nytt försök om %d s' % retry
                print('NTP:', repr(exc))
                due = now + retry * 1000
                retry = min(cfg.NTP_MAX_S, retry * 2)
        await asyncio.sleep(1)
