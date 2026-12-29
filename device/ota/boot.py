#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import os
import sys
import time
import machine
import config
from ota.storage import Store, choose
from ota.integrity import verify_slot

# Bound the diagnostic to one attempt. Older apps read 100 bytes of rollback.txt.
TRACE = '/ota-trial.txt'


def trace(ctx, error=''):
    if not ctx.trial:
        return
    try:
        # Never persist exception messages, which may contain local credentials.
        with open(TRACE, 'w') as f:
            f.write('%d v%d %s %s' % (ctx.state['seq'], ctx.state['floor'],
                                     ctx.phase, error))
    except Exception:
        pass


def last_attempt(state):
    try:
        with open(TRACE) as f:
            seq, detail = f.read(80).strip().split(' ', 1)
        if seq == str(state['seq']):
            return detail[:55]
    except Exception:
        pass
    return 'v%d fas okand' % state['floor']


def reset_label():
    try:
        code = machine.reset_cause()
        for name in ('WDT_RESET', 'PWRON_RESET', 'SOFT_RESET', 'HARD_RESET'):
            if code == getattr(machine, name, None):
                return name
        return str(code)
    except Exception:
        return '?'


class Context:
    def __init__(self, store, state, slot, trial, wdt):
        self.store, self.state, self.slot = store, state, slot
        self.trial, self.wdt = trial, wdt
        self.phase = "verifiering"
        self.started = time.ticks_ms()

    def feed(self):
        # Candidate cannot indefinitely postpone confirmation using this API.
        if self.trial and time.ticks_diff(time.ticks_ms(), self.started) > config.TRIAL_TIMEOUT_MS:
            trace(self, "timeout")
            machine.reset()
        self.wdt.feed()

    def confirm(self):
        if not self.trial:
            return
        if time.ticks_diff(time.ticks_ms(), self.started) < config.CONFIRM_AFTER_MS:
            raise ValueError('health observation period not complete')
        s = self.store.load()
        if s['pending'] != self.slot or not s['attempted']:
            raise ValueError('trial state changed')
        s['previous'], s['active'] = s['active'], self.slot
        s['pending'], s['attempted'] = None, False
        self.state = self.store.save(s)
        self.trial = False
        try:
            os.remove(TRACE)
        except OSError:
            pass
        print('OTA confirmed:', self.slot)

    def check_update(self):
        if self.trial:
            return False
        from ota.http import GitHub
        from ota.updater import Updater
        import trust
        updater = Updater(self.store, GitHub(config, self.feed), trust.PUBLIC_KEY,
                          sys.implementation.version, feed=self.feed)
        if updater.install():
            machine.reset()
        return False

def note_rollback(old, new, detail=""):
    # The fallback may predate the event log. Leave a small durable marker.
    try:
        import os
        try:
            os.mkdir('/log')
        except OSError:
            pass
        with open('/log/rollback.txt','w') as f:
            suffix = (' '+detail[:76]) if detail else ''
            f.write('OTA rollback %s -> %s%s\n' % (old,new,suffix))
    except Exception:
        pass

def prepare_slot(ctx, root, key):
    import gc
    # Keep one large region out of the compiler's allocation pattern.
    # Pico Display 2 needs 76,800 contiguous bytes on Pimoroni MicroPython.
    gc.collect()
    reserve = bytearray(96 * 1024)
    verified = verify_slot(root, key, sys.implementation.version, ctx.feed)
    ctx.version = verified.get('version')
    preload = any(f['path'] == 'display_hw.py' for f in verified.get('files', ()))
    del verified, reserve
    gc.collect()
    sys.path.insert(0, root)
    if preload:
        ctx.phase = 'PicoGraphics'
        trace(ctx)
        ctx.feed()
        import display_hw
        ctx.boot_display = display_hw.display


def start():
    import trust
    # Recovery jumper GP22 to GND bypasses app/WDT; leave it out in production.
    pin = machine.Pin(config.RECOVERY_PIN, machine.Pin.IN, machine.Pin.PULL_UP)
    if not pin.value():
        print('USB recovery mode; application disabled')
        return
    store = Store()
    previous = store.load()
    s, slot, trial = choose(store)
    if previous['pending'] and previous['attempted']:
        note_rollback(previous['pending'],slot,last_attempt(previous)+' '+reset_label())
    del previous
    wdt = machine.WDT(timeout=config.WDT_TIMEOUT_MS)
    ctx = Context(store, s, slot, trial, wdt)
    try:
        trace(ctx)
        prepare_slot(ctx, '/slots/' + slot, trust.PUBLIC_KEY)
        ctx.phase = "import"
        trace(ctx)
        import app_main
        ctx.phase = "sjalvtest"
        trace(ctx)
        if app_main.selftest(ctx) is not True:
            raise ValueError('application selftest failed')
        ctx.phase = "drift"
        trace(ctx)
        app_main.run(ctx)
        raise RuntimeError('application returned unexpectedly')
    except Exception as exc:
        import gc
        gc.collect()
        error = type(exc).__name__
        trace(ctx, error)
        print('Boot/app failed:', ctx.phase, error)
        # Trial is rolled back by choose() on next hard reset.
        # A confirmed app failure can use retained previous signed slot once.
        if not trial and s['previous']:
            old = s['active']
            s['active'], s['previous'] = s['previous'], None
            store.save(s)
            note_rollback(old,s['active'],ctx.phase+' '+error)
            print('Fallback from', old, 'to', s['active'])
        machine.reset()
