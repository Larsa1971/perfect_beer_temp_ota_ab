#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import time
import uasyncio as asyncio
import machine
import eventlog

TASKS = {}
HEALTH = {}
HEALTH_START = {}
restarted_nr = 0
FACTORIES = {}
START_MS = {}
requested = False
status = 'Väntar på kontroll'
version = '?'

def feed_health(name):
    HEALTH[name] = time.ticks_ms()

async def supervise(name, factory):
    global restarted_nr
    while True:
        START_MS[name] = time.ticks_ms()
        import time_handler
        HEALTH_START[name] = time_handler.uptime_ms() // 1000
        HEALTH.pop(name, None)
        try:
            await factory()
        except Exception as exc:
            print(name, repr(exc))
        eventlog.event('Uppgift startas om: '+name)
        restarted_nr += 1
        await asyncio.sleep(3)

def start(name, factory):
    FACTORIES[name] = factory
    START_MS[name] = time.ticks_ms()
    TASKS[name] = asyncio.create_task(supervise(name, factory))

def running_tasks():
    return '%d av %d' % (sum(1 for t in TASKS.values() if not t.done()), len(TASKS))

async def graceful_restart():
    import controller
    controller.drive.stop()
    eventlog.event('Omstart begärd via webben')
    eventlog.flush(True)
    machine.reset()

def restart_stale(now):
    global restarted_nr
    for name in ('temperature', 'display', 'wifi', 'clock', 'web'):
        limit = 15000 if name in ('temperature', 'display') else 150000
        if time.ticks_diff(now, HEALTH.get(name, START_MS[name])) >= limit:
            eventlog.event('Uppgift svarar inte, startas om: '+name)
            TASKS[name].cancel()
            HEALTH.pop(name, None)
            start(name, FACTORIES[name])
            restarted_nr += 1

wifi_status = 'Ansluter'
clock_status = 'Väntar på tid'
system = {}
check_time = install_time = next_check = None

def slot_info(ctx):
    import json
    fallback = ctx.state['active'] if ctx.trial else ctx.state['previous']
    label = 'Ingen'
    if fallback:
        try:
            with open('/slots/' + fallback + '/manifest.json') as f:
                label = '%s (v%d)' % (fallback, json.load(f)['version'])
        except (OSError, ValueError, KeyError, TypeError):
            label = fallback + ' (okänd version)'
    system.update(version=version, slot=ctx.slot, reserve=label,
                  boot_status='Provstart' if ctx.trial else 'Bekräftad')

ota_phase = 'Kontroll'

def ota_error(exc):
    if isinstance(exc,MemoryError):
        return 'Otillräckligt RAM'
    if isinstance(exc,SyntaxError):
        return 'Syntaxfel i paket'
    if type(exc).__name__=='Interrupted':
        return str(exc)
    msg = str(exc)
    if '404' in msg:
        return 'HTTP 404: OTA-fil saknas'
    if 'HTTP response:' in msg:
        return 'HTTP-fel vid hämtning'
    if 'signature' in msg:
        return 'Felaktig signatur'
    if 'flash' in msg:
        return 'För lite lagring'
    if '110' in msg or 'deadline' in msg:
        return 'Tidsgräns överskriden'
    if 'file integrity' in msg:
        return 'Filkontroll misslyckades'
    if 'truncated' in msg:
        return 'Ofullständig fil'
    if isinstance(exc,OSError) and exc.args and isinstance(exc.args[0],int):
        return 'Nätverks- eller filfel %d' % exc.args[0]
    if isinstance(exc, ValueError):
        return 'Paketet avvisades'
    return 'Hämtning misslyckades'
