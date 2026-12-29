#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Measure explicit collections. MicroPython's automatic GC stays enabled."""
import gc
import eventlog
import app_config
import time

stats = dict(gc_count=0, gc_before=0, gc_after=0, gc_freed=0, gc_us=0,
             gc_peak_us=0, gc_reason='Start', ram_low=0)
INTERVAL_MS = app_config.GC_SECONDS * 1000
_last = None

def sample():
    free = gc.mem_free()
    if not stats['gc_count'] or free < stats['ram_low']:
        stats['ram_low'] = free
    return free

def collect(reason):
    global _last
    before = sample()
    start = time.ticks_us()
    gc.collect()
    duration = time.ticks_diff(time.ticks_us(), start)
    after = gc.mem_free()
    _last = time.ticks_ms()
    stats['gc_count'] += 1
    stats['gc_before'] = before
    stats['gc_after'] = after
    stats['gc_freed'] = after - before
    stats['gc_us'] = duration
    stats['gc_peak_us'] = max(stats['gc_peak_us'], duration)
    stats['gc_reason'] = reason
    if before < 65536 or reason in ('Lågt RAM','Minnesfel'):
        eventlog.change('ram',True,'Minnesbrist, GC körd')
    elif before > 98304 and eventlog.states.get('ram'):
        eventlog.change('ram',False,'Minnesnivå återställd')

def poll(now):
    free = sample()
    if _last is None or time.ticks_diff(now, _last) >= INTERVAL_MS:
        collect('Intervall')
    elif free < 65536 and time.ticks_diff(now, _last) >= 1000:
        collect('Lågt RAM')

def last_free_kib():
    if stats['gc_count']:
        return stats['gc_after'] // 1024
    return None

def display_label(free_kib):
    after = last_free_kib()
    if after is None:
        return 'Free: %dKB  GC: --' % free_kib
    return 'Free: %dKB  GC: %dKB' % (free_kib, after)
