#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Entry points called by the USB-installed supervisor."""
import time
import eventlog
import memory_stats
import settings
import config
import app_config as cfg
import task_handler as tasks
import uasyncio as asyncio

def selftest(ctx):
    import os
    import secret
    import config_hw as hw
    ctx.phase = "GPIO"
    pins = [getattr(hw,name) for name in dir(hw) if name.endswith('_PIN')]
    if config.RECOVERY_PIN in pins or len(set(pins)) != len(pins):
        return False
    if (hw.COMPRESSOR_LOW_PIN,hw.COMPRESSOR_HIGH_PIN) != (11,0):
        return False  # Must match the early safety outputs in boot.py.
    ctx.phase = "temperaturgranser"
    if not (cfg.LOW_TEMP_MIN < cfg.LOW_TEMP_MAX and cfg.HIGH_TEMP_MIN < cfg.HIGH_TEMP_MAX):
        return False
    ctx.phase = "konfiguration"
    for name in ('WIFI_SSID', 'WIFI_PASSWORD', 'WEB_PASSWORD'):
        getattr(secret, name)
    try:
        os.mkdir('/data')
    except OSError:
        os.stat('/data')
    # Allocate the contiguous framebuffer before reading settings and
    # compiling the larger controller module. The import is cached.
    ctx.phase = "PicoGraphics"
    ctx.feed()
    import display_hw
    ctx.phase = "installningar"
    settings.load(secret)
    ctx.feed()
    ctx.phase = "controller"
    import gc
    gc.collect()
    import controller as c
    ctx.feed()
    c.drive.stop()
    tasks.version = str(getattr(ctx, 'version', '?'))
    if ctx.trial:
        ctx.phase = "DS18B20"
        if not c.roms:
            return False
        ctx.phase = "INA260"
        c.read_voltage()
    return True

def health_issue(now, health, valid):
    for name in ('temperature', 'display', 'energy'):
        if name not in health or not 0 <= time.ticks_diff(now, health[name]) < 5000:
            return name
    return None if valid else 'DS18B20'

def healthy(now, health, valid):
    return health_issue(now, health, valid) is None

async def main(ctx):
    import controller as c
    import time_handler
    ctx.phase = "webb"
    import web_server
    import wifi_manager
    # A reset after installation can leave the temporary download behind.
    try:
        import os
        os.stat('/ota-download/.pico-stage')
        ctx.phase = "OTA-rensning"
        import channel
        channel.clear_stage()
    except OSError:
        pass
    eventlog.start(ctx, time_handler, tasks.machine)
    if getattr(ctx, 'boot_display', None) is c.display:
        eventlog.event('Display återanvänd från startkoden')
    if ctx.trial:
        ctx.phase = "dygnsdata"
        import daily_store
        daily_store.restore(c, ctx.version)
    import powerdown
    buttons = powerdown.Buttons()
    if c.current_day_key is None:
        c.restore_power = lambda day: powerdown.restore(c, day)
    tasks.slot_info(ctx)
    ctx.phase = "uppgifter"
    tasks.start('temperature', c.read_temperature)
    tasks.start('display', c.update_display)
    tasks.start('wifi', wifi_manager.monitor_wifi)
    tasks.start('clock', lambda: time_handler.periodic_time_sync(cfg.TIME_SYNC_REPEAT))
    tasks.start('web', web_server.start_web_server)
    ctx.phase = "drift"
    since = None
    automatic = cfg.AUTO_OTA
    interval = config.OTA_INTERVAL_MS
    next_check = time.ticks_add(time.ticks_ms(), config.CONFIRM_AFTER_MS)
    while True:
        now = time.ticks_ms()
        if not ctx.trial:
            if buttons.poll(c, now):
                powerdown.shutdown(c, ctx)
            elif buttons.armed and buttons.start is None:
                c.power_notice = None
            elif buttons.start is not None:
                c.power_notice = ('Håll Stat1 + Stat2', 'Spara inför avstängning')
        if interval != config.OTA_INTERVAL_MS or automatic != cfg.AUTO_OTA:
            automatic = cfg.AUTO_OTA
            tasks.status = 'Schemalagd' if automatic else 'Automatisk OTA av'
            interval = config.OTA_INTERVAL_MS
            next_check = time.ticks_add(now, interval)
        memory_stats.poll(now)
        eventlog.flush()
        if 'temperature' not in tasks.HEALTH:
            if c.temperature_c is not None:
                c.sensor_fault('Mätning avbruten - OFF')
        elif time.ticks_diff(now, tasks.HEALTH['temperature']) >= 5000:
            c.sensor_fault('Mätning försenad - OFF')
        issue = health_issue(now, tasks.HEALTH, c.temperature_c is not None)
        ok = issue is None
        tasks.restart_stale(now)
        if not ok:
            since = None
        elif since is None:
            since = now
        if ctx.trial:
            ctx.phase = issue or 'stabilisering'
        ctx.feed()
        if ctx.trial and since is not None and time.ticks_diff(now, since) >= config.CONFIRM_AFTER_MS:
            ctx.phase = "bekraftelse"
            ctx.confirm()
            ctx.phase = "drift"
            tasks.install_time = time_handler.uptime_ms()//1000
            eventlog.event('OTA bekräftad v%s, plats %s' % (tasks.version,ctx.slot))
            tasks.slot_info(ctx)
        check_due = buttons.start is None and (
            tasks.requested or (automatic and time.ticks_diff(now, next_check) >= 0))
        if ctx.trial:
            tasks.status = 'Provstart'
        elif not check_due and not automatic and tasks.status in ('Provstart','Väntar på kontroll'):
            tasks.status = 'Automatisk OTA av'
        elif check_due:
            if not c.wlan.isconnected():
                tasks.status = 'Väntar på WiFi'
            elif not ok:
                tasks.status = 'Väntar på mätdata'
            elif c.drive.mode != 'OFF':
                tasks.status = 'Väntar på kylstopp'
        # Individual HTTPS calls pause asyncio. Never start under load.
        if (not ctx.trial and ok and c.drive.mode == 'OFF' and c.wlan.isconnected()
                and check_due):
            eventlog.event('OTA manuell kontroll' if tasks.requested else 'OTA automatisk kontroll')
            eventlog.flush(True)
            tasks.requested = False
            try:
                tasks.ota_phase = 'Kontroll'
                tasks.status = 'Kontrollerar'
                memory_stats.collect('OTA')
                import channel
                await channel.check(ctx,c)
                tasks.status = 'Ingen ny version'
            except Exception as exc:
                tasks.status = tasks.ota_phase + ': ' + tasks.ota_error(exc)
                print('OTA:', repr(exc))
            # A synchronous request can still exceed the sensor deadline.
            stamp = tasks.HEALTH.get('temperature')
            if stamp is not None and time.ticks_diff(time.ticks_ms(),stamp)>=5000:
                c.sensor_fault('Mätning försenad - OFF')
            memory_stats.collect('Efter OTA')
            tasks.check_time = time_handler.uptime_ms()//1000
            eventlog.event('OTA: '+tasks.status)
            tasks.slot_info(ctx)
            next_check = time.ticks_add(time.ticks_ms(), config.OTA_INTERVAL_MS)
        tasks.next_check = next_check if automatic else None
        await asyncio.sleep_ms(250)

def run(ctx):
    import controller
    try:
        asyncio.run(main(ctx))
    finally:
        controller.drive.stop()
