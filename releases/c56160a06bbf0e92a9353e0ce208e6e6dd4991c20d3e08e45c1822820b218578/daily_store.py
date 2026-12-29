#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Daily counters shared by OTA and planned power-off snapshots."""
import json
import os

PATH = '/daily-ota.json'


def save(c, version):
    # No await between this snapshot and installation. Fail before arming
    # the trial if the checkpoint cannot be written.
    record = snapshot(c, version)
    with open(PATH + '.tmp', 'w') as f:
        json.dump(record, f)
    os.rename(PATH + '.tmp', PATH)
    if hasattr(os, 'sync'):
        os.sync()


def snapshot(c, target):
    previous = c.daily_history[-1] if c.daily_history else None
    return [target, c.current_day_key, c.daily_ms, c.daily_Ah, c.daily_Wh,
            c.comp_on_seconds_today, c.comp_on_seconds_yesterday, previous]


def valid(day, ms, ah, wh):
    return (isinstance(day, list) and len(day) == 3 and
            all(type(n) is int for n in day) and
            2000 <= day[0] <= 9999 and 1 <= day[1] <= 12 and 1 <= day[2] <= 31
            and type(ms) is int and 0 <= ms <= 90000000
            and all(type(n) in (float, int) and abs(n) < 1000000 for n in (ah, wh)))


def restore(c, version):
    # Only called on a trial boot. Date rollover waits for Swedish NTP time.
    try:
        with open(PATH) as f:
            target, day, ms, ah, wh, today, yesterday, prev = json.loads(f.read(1024))
        os.remove(PATH)
        if target != version or day is None:
            return
        apply_record(c, day, ms, ah, wh, today, yesterday, prev)
        c.eventlog.event('Dygnsstatistik återläst efter OTA')
    except OSError as exc:
        if exc.args[0] != 2:
            c.eventlog.event('Läsfel för OTA-statistik')
    except (ValueError, KeyError, TypeError):
        c.eventlog.event('Ogiltig OTA-statistik')


def apply_record(c, day, ms, ah, wh, today, yesterday, prev):
    if not valid(day, ms, ah, wh) or not all(
            type(n) is int and 0 <= n <= 90000 for n in (today, yesterday)):
        raise ValueError()
    if prev is not None:
        if not valid(prev['day'], prev['ms'], prev['Ah'], prev['Wh']):
            raise ValueError()
        prev['day'] = tuple(prev['day'])
        c.daily_history.append(prev)
    c.current_day_key = tuple(day)
    c.daily_ms, c.daily_Ah, c.daily_Wh = ms, ah, wh
    c.comp_on_seconds_today = today
    c.comp_on_seconds_yesterday = yesterday
    c.comp_on_hours = today / 3600
