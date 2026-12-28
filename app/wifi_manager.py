#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""One owner of WLAN. Network recovery never waits for NTP."""
import network
import eventlog
import config as system
import uasyncio as asyncio
import app_config as config
import secret
import task_handler as tasks

wlan = network.WLAN(network.STA_IF)

async def connect_once():
    wlan.active(True)
    if wlan.isconnected():
        return True
    if tasks.wifi_status == 'Ansluten':
        eventlog.change('wifi',False,'WiFi frånkopplat')
    wlan.connect(secret.WIFI_SSID, secret.WIFI_PASSWORD)
    for _ in range((system.WIFI_TIMEOUT_MS+999)//1000):
        await asyncio.sleep(1)
        tasks.feed_health('wifi')
        if wlan.isconnected():
            return True
        if wlan.status() < 0:
            break
    return False

async def monitor_wifi():
    failures = 0
    while True:
        tasks.feed_health('wifi')
        try:
            if await connect_once():
                if tasks.wifi_status != 'Ansluten':
                    eventlog.change('wifi',True,'WiFi återanslutet' if failures or 'wifi' in eventlog.states else 'WiFi anslutet')
                    print('WiFi:', wlan.ifconfig()[0])
                tasks.wifi_status = 'Ansluten'
                failures = 0
                await asyncio.sleep(config.CHECK_INTERVAL_WIFI)
                continue
        except OSError as exc:
            print('WiFi:', repr(exc))
        eventlog.change('wifi',False,'WiFi ej anslutet')
        failures += 1
        delay = min(config.WIFI_RETRY_S, 2 ** min(failures, 7))
        tasks.wifi_status = 'Nytt försök om %d s' % delay
        try:
            wlan.disconnect()
            if failures % 3 == 0:
                wlan.active(False)
        except OSError:
            pass
        await asyncio.sleep(delay)
