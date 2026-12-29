#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Fetch one signed snapshot. Give the sensor a turn between HTTPS requests."""
import gc
import os
import sys
import time
import uasyncio as asyncio
import config
import task_handler as tasks
from ota.storage import remove_tree
from ota.integrity import manifest, digest, MAX_MANIFEST

STAGE = '/ota-download'

def clear_stage():
    try:
        with open(STAGE+'/.pico-stage') as f:
            if f.read(12)!='Pico v18':
                return
    except OSError:
        return
    remove_tree(STAGE)

class Interrupted(Exception):
    pass

async def fresh(ctx, controller):
    # Never fake a heartbeat or install while the outputs are active.
    previous = tasks.HEALTH.get('temperature')
    started = time.ticks_ms()
    while True:
        ctx.feed()
        await asyncio.sleep_ms(100)
        now = time.ticks_ms()
        stamp = tasks.HEALTH.get('temperature')
        if controller.drive.mode != 'OFF':
            raise Interrupted('Kylning startade')
        if stamp is None or controller.temperature_c is None or time.ticks_diff(now,stamp)>=5000:
            controller.sensor_fault('Mätning försenad - OFF')
            raise Interrupted('Temperatur saknas')
        if stamp != previous:
            return
        if time.ticks_diff(now,started)>=5000:
            raise Interrupted('Väntar på mätdata')

class Snapshot:
    def __init__(self,raw,sig,prefix):
        self.items = {'channel/manifest.json':raw,'channel/manifest.sig':sig}
        self.prefix = prefix

    def get(self,path,maximum):
        data = self.items[path]
        if len(data)>maximum:
            raise ValueError('oversize file')
        return data

    def fetch(self,path,maximum,sink):
        if not path.startswith(self.prefix):
            raise ValueError('release path')
        name = path[len(self.prefix):]
        if '/' in name or '..' in name:
            raise ValueError('release path')
        with open(STAGE+'/'+name,'rb') as f:
            while True:
                block = f.read(1024)
                if not block:
                    break
                maximum -= len(block)
                if maximum<0:
                    raise ValueError('oversize file')
                sink(block)
        if maximum:
            raise ValueError('truncated file')
        gc.collect()

async def check(ctx,controller):
    from ota.http import GitHub
    import trust
    if ctx.trial or controller.drive.mode != 'OFF':
        raise Interrupted('Väntar på kylstopp')
    client = GitHub(config,ctx.feed)
    tasks.ota_phase = 'Manifest'
    gc.collect()
    await fresh(ctx,controller)
    raw = client.get('channel/manifest.json',MAX_MANIFEST)
    gc.collect()
    await fresh(ctx,controller)
    tasks.ota_phase = 'Signatur'
    sig = client.get('channel/manifest.sig',512)
    gc.collect()
    ctx.feed()
    data = manifest(raw,sig,trust.PUBLIC_KEY,runtime=sys.implementation.version)
    tasks.system['ota_remote'] = 'v%d' % data['version']
    gc.collect()
    if data['version'] <= ctx.state['floor']:
        return
    from ota.updater import Updater
    prefix = 'releases/'+digest(raw)+'/'
    snapshot = Snapshot(raw,sig,prefix)
    tasks.ota_phase = 'Förberedelse'
    clear_stage()
    stat = os.statvfs('/')
    if stat[0]*stat[3] < 2*sum(f['size'] for f in data['files'])+262144:
        raise OSError('flash')
    os.mkdir(STAGE)
    with open(STAGE+'/.pico-stage','w') as marker:
        marker.write('Pico v18')
    try:
        for item in data['files']:
            await fresh(ctx,controller)
            name = item['path']
            if '/' in name or '..' in name:
                raise ValueError('release path')
            tasks.ota_phase = name
            tasks.status = 'Hämtar '+name
            gc.collect()
            with open(STAGE+'/'+name,'wb') as output:
                client.fetch(prefix+name,item['size'],output.write)
            gc.collect()
        await fresh(ctx,controller)
        tasks.ota_phase = 'Installation'
        tasks.status = 'Verifierar paket'
        target_version = data["version"]
        del data, client
        gc.collect()
        # The USB supervisor's installer revalidates the signed bytes, checks
        # all files and compiles the slot before arming the trial.
        installer = Updater(ctx.store,snapshot,trust.PUBLIC_KEY,
                            sys.implementation.version,feed=ctx.feed)
        import daily_store
        daily_store.save(controller, target_version)
        if installer.install():
            tasks.machine.reset()
    finally:
        clear_stage()
