#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Planned power-off. The main loop owns this operation, just like OTA."""
import os
import time
import json
import daily_store
from ota.integrity import digest

PATH = '/daily-power.json'
HOLD_MS = 3000


def save(c):
    if not c.time_handler.start_time_s:
        raise ValueError('clock')
    c.drive.stop()
    c._update_comp_tracking('OFF')
    if c.COMPRESSOR_LOW.value() or c.COMPRESSOR_HIGH.value():
        raise ValueError('outputs')
    raw = json.dumps(daily_store.snapshot(c, 'power1')).encode()
    data = digest(raw).encode() + b'\n' + raw
    with open(PATH + '.tmp', 'wb') as f:
        f.write(data)
    if hasattr(os, 'sync'):
        os.sync()
    with open(PATH + '.tmp', 'rb') as f:
        if f.read(len(data)+1) != data:
            raise OSError('readback')
    os.rename(PATH + '.tmp', PATH)
    if hasattr(os, 'sync'):
        os.sync()


def next_day(day):
    y, m, d = day
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    end = (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[m-1]
    if d < end:
        return y, m, d+1
    return (y, m+1, 1) if m < 12 else (y+1, 1, 1)


def restore(c, today):
    # Called once, at the first dated sample after Swedish time is known.
    c.restore_power = None
    try:
        with open(PATH, 'rb') as f:
            checksum, raw = f.read(1024).split(b'\n', 1)
        if digest(raw).encode() != checksum:
            raise ValueError()
        record = json.loads(raw.decode())
        if record[0] != 'power1' or tuple(record[1]) > today:
            raise ValueError()
        daily_store.apply_record(c, *record[1:])
        c.last_energy_ts = None
        saved = c.current_day_key
        if saved != today:
            written = c.roll_daily_if_needed(today)
            if next_day(saved) != today:
                # The last measured day is not yesterday.
                c.comp_on_seconds_yesterday = 0
                del c.daily_history[:]
            if not written:
                return
        os.remove(PATH)
        c.eventlog.event('Dygnsstatistik återläst efter avstängning')
    except OSError as exc:
        if not exc.args or exc.args[0] != 2:
            c.eventlog.event('Läsfel för avstängningsfil')
    except (ValueError, KeyError, TypeError, IndexError, MemoryError):
        c.eventlog.event('Fel i sparad avstängningsstatistik')


def pressed(c):
    return not c.trigger_pin_13.value() and not c.trigger_pin_15.value()


def show(c, first, second, color):
    c.backlight_pin_20.value(1)
    c.display.set_pen(c.BLACK)
    c.display.clear()
    c.display.set_pen(color)
    c.centered(first, 82)
    c.display.set_pen(c.WHITE)
    c.centered(second, 122)
    c.display.update()


class Buttons:
    def __init__(self):
        self.start = None
        self.armed = False

    def poll(self, c, now):
        if not pressed(c):
            self.start = None
            if c.trigger_pin_13.value() and c.trigger_pin_15.value():
                self.armed = True
            return False
        if not self.armed:
            return False
        if self.start is None:
            self.start = now
        if time.ticks_diff(now, self.start) < HOLD_MS:
            return False
        self.armed = False
        self.start = None
        return True


def shutdown(c, ctx):
    if not c.time_handler.start_time_s:
        c.power_notice = ('Väntar på klockan', 'Försök igen senare')
        return
    try:
        ctx.feed()
        save(c)
    except Exception:
        c.eventlog.event('Kunde inte spara inför avstängning')
        c.power_notice = ('Sparning misslyckades', 'Bryt inte strömmen')
        return
    c.eventlog.event('Statistik sparad inför avstängning')
    c.eventlog.flush(True)
    ctx.feed()
    show(c, 'Statistik sparad', 'Du kan stänga av nu', c.GREEN)
    # Keep outputs off and prevent background flash writes. This owns the
    # main thread until power is cut or both buttons are deliberately re-held.
    resume = Buttons()
    while True:
        ctx.feed()
        if resume.poll(c, time.ticks_ms()):
            show(c, 'Startar om', 'Vänta...', c.WHITE)
            c.task_handler.machine.reset()
        time.sleep_ms(100)
