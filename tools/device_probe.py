#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

# Run on target with GP22 grounded, after full provisioning, before removing jumper.
import sys
import os
import gc
import ssl
import trust
from ota.storage import Store
from ota.boot import prepare_slot

print('Runtime:', sys.implementation)
print('Board:', os.uname())
if sys.implementation.name != 'micropython':
    raise RuntimeError('This probe must run on the target, not CPython')
if not hasattr(ssl, 'SSLContext'):
    raise RuntimeError('SSLContext missing')
s = Store().load()
root = '/slots/' + s['active']
class ProbeContext:
    trial = False  # Never write an OTA trial trace during USB diagnostics.
    def feed(self): pass
    def confirm(self): raise RuntimeError('selftest must not confirm')
    def check_update(self): raise RuntimeError('selftest must not update')

ctx = ProbeContext()
prepare_slot(ctx, root, trust.PUBLIC_KEY)
print('Signature, hashes, file set and on-target compile OK:', ctx.version)
import app_main
if app_main.selftest(ctx) is not True:
    raise RuntimeError('selftest failed')
gc.collect()
print('Selftest OK; free RAM:', gc.mem_free())
print('TLS network validation and WDT/power-cut qualification still required.')
