#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Small best-effort event log. Only fixed messages, never request bodies."""
import os
import time

ROOT = '/log'
LIMIT = 16384
KEEP = 30
enabled = True

def configure(active,days):
    global KEEP,enabled,last_day,warning
    if KEEP != days or enabled != active:
        last_day = ''
    KEEP,enabled = days,active
    if not enabled:
        del pending[:]
        warning = ''

pending = []
states = {}
last_day = ''
warning = ''
clock = None
last_try = None

def valid_name(name):
    return (isinstance(name, str) and 4 < len(name) <= 128 and
            name.endswith('.txt') and not name.startswith('.') and '..' not in name
            and all(c in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-. (),'
                    for c in name))

def path(name):
    if not valid_name(name):
        raise ValueError('Ogiltigt loggnamn')
    return ROOT + '/' + name

def files():
    try:
        names = [name for name in os.listdir(ROOT) if valid_name(name)
                 and not os.stat(path(name))[0] & 0x4000]
        names.sort()
        names.reverse()
        return names
    except OSError:
        return []

def noon_epoch(y,m,d):
    fields = (y,m,d,12,0,0,0,0,-1)
    return time.mktime(fields[:len(time.localtime())])

def prune(day):
    # Use local calendar dates at noon. DST transitions must not shift the cutoff.
    y,m,d = (int(x) for x in day.split('-'))
    noon = noon_epoch(y,m,d)
    cutoff = '%04d-%02d-%02d' % time.localtime(noon-(KEEP-1)*86400)[:3]
    for name in files():
        if len(name)!=18 or name[10:]!='_log.txt' or name[:10]>=cutoff:
            continue
        try:
            a,b,c = (int(x) for x in name[:10].split('-'))
            if not 2000 <= a <= 2099:
                continue
            stamp = noon_epoch(a,b,c)
            if '%04d-%02d-%02d' % time.localtime(stamp)[:3] == name[:10]:
                os.remove(path(name))
        except (ValueError, OverflowError):
            pass

def event(message):
    global warning
    try:
        if not enabled or clock is None:
            return
        if len(pending)>=24:
            warning = 'Loggkö full'
            return
        pending.append((clock.uptime_ms(),message))
    except Exception:
        warning = 'Loggkö otillgänglig'

def change(key,value,message):
    try:
        if states.get(key)!=value:
            states[key]=value
            if message:
                event(message)
    except Exception:
        pass

def start(ctx, source, machine):
    global clock, warning
    clock = source
    if not enabled:
        return
    try:
        try:
            os.mkdir(ROOT)
        except OSError:
            os.stat(ROOT)
        cause = machine.reset_cause()
        reason = 'orsakskod %s' % cause
        for key,text in (('WDT_RESET','watchdog'),('PWRON_RESET','strömstart'),
                         ('SOFT_RESET','mjuk omstart'),('HARD_RESET','hård omstart'),
                         ('DEEPSLEEP_RESET','viloläge')):
            if cause == getattr(machine,key,None):
                reason = text
                break
        event('Start v%s, plats %s, %s' % (ctx.version,ctx.slot,reason))
        if ctx.trial:
            event('OTA provstart')
        try:
            with open(ROOT+'/rollback.txt') as f:
                note = f.read(100)
            if note.startswith('OTA rollback '):
                event('Tidigare registrerad: '+note.strip())
                states['marker']=True
        except OSError:
            pass
    except Exception:
        warning = 'Startlogg saknas'

def flush(force=False):
    global last_day, last_try, warning
    if not enabled or clock is None or not clock.start_time_s:
        return
    try:
        now = clock.uptime_ms()
        if not force and last_try is not None and now-last_try < (1000 if pending else 30000):
            return
        last_try = now
        day = clock.timestamp()[:10]
        if day != last_day:
            try:
                prune(day)
            except Exception:
                warning = 'Kunde inte rensa äldre loggar'
            last_day = day
        if not pending:
            return
        stat = os.statvfs('/')
        if stat[0]*stat[3] < 131072:
            warning = 'För lite ledig flash för logg'
            return
        while pending:
            stamp = clock.timestamp(clock.start_time_s + pending[0][0]//1000)
            filename = path(stamp[:10]+'_log.txt')
            try:
                size = os.stat(filename)[6]
            except OSError:
                size = 0
            with open(filename,'ab') as f:
                while pending:
                    tick,msg = pending[0]
                    ts = clock.timestamp(clock.start_time_s + tick//1000)
                    if ts[:10]!=stamp[:10]:
                        break
                    line = (ts+'  '+msg+'\n').encode()
                    if size+len(line)>LIMIT:
                        warning = 'Dygnets logg är full'
                        pending.pop(0)
                        continue
                    f.write(line)
                    size += len(line)
                    pending.pop(0)
        if states.get('marker') and not warning:
            os.remove(ROOT+'/rollback.txt')
            states['marker']=False
    except Exception:
        warning = 'Kunde inte skriva logg'
