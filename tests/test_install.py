#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import check_headers
import release


class Installation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.base = base = Path(temp.name)
        for folder in ('device', 'tools'):
            shutil.copytree(ROOT / folder, base / folder,
                            ignore=shutil.ignore_patterns('secret.py', 'trust.py', '__pycache__'))
        cls.trust = base / 'device/trust.py'
        cls.secret = base / 'device/secret.py'
        shutil.copyfile(ROOT / 'device/secret.py.example', cls.secret)
        key = base / 'test.pem'
        release.keygen(key, cls.trust)
        cls.app = base / 'signed'
        release.build(ROOT / 'app', cls.app, 29, key, cls.trust, '1.25.0')

    def test_headers(self):
        text = self.trust.read_text()
        self.assertIsNone(check_headers.check(Path('device/trust.py'), text))
        for field in ('micropython', check_headers.LICENSE, check_headers.COPYRIGHT):
            self.assertTrue(check_headers.check(Path('device/trust.py'), text.replace(field, '')))

    def test_keygen_preserves_existing_trust(self):
        key = self.base / 'other.pem'
        before = self.trust.read_bytes()
        with self.assertRaises(FileExistsError):
            release.keygen(key, self.trust)
        self.assertEqual(self.trust.read_bytes(), before)
        self.assertFalse(key.exists())

    def provision(self, app, out):
        release.provision(app, out, self.trust, self.secret, ROOT / 'device/config.py')

    def test_complete_boot_and_redundant_state(self):
        out = self.base / 'image'
        self.provision(self.app, out)
        for name in ('ota/boot.py', 'main.py', 'boot.py', 'trust.py', 'secret.py'):
            self.assertEqual((out / name).read_bytes(), (self.base / 'device' / name).read_bytes())
        self.assertFalse(list((out / 'slots/B').iterdir()))
        self.assertFalse(list(out.rglob('*.pem')))
        state = out / 'ota-state'
        for i in range(2):
            record = state / f'state{i}.json'
            data = record.read_bytes()
            record.unlink()
            result = release.Store(str(state)).load()
            result.pop('seq')
            self.assertEqual(result, dict(active='A', previous=None, pending=None,
                                          attempted=False, floor=29))
            record.write_bytes(data)
        with self.assertRaises(ValueError):
            self.provision(self.app, out)

    def test_reject_modified_app_before_copy(self):
        app = self.base / 'broken'
        shutil.copytree(self.app, app)
        (app / 'app_main.py').write_text('# changed')
        out = self.base / 'invalid'
        with self.assertRaises(ValueError):
            self.provision(app, out)
        self.assertFalse(out.exists())

    def test_usb_order_and_abort(self):
        fake = self.base / 'mpremote'
        fake.write_text('#!/bin/sh\necho "$1 $2 $3 $4" >> calls\n'
                        'if [ "$3" = exec ]; then exit "$RESULT"; fi\n'
                        'if [ "$3" = fs ]; then echo "$@" >> copies; fi\n')
        fake.chmod(0o700)
        for result in ('1', '0'):
            env = dict(os.environ, PATH=str(self.base) + os.pathsep + os.environ['PATH'],
                       RESULT=result)
            run = subprocess.run(['sh', 'tools/install.sh', 'dummy', str(self.app)],
                                 cwd=self.base, env=env)
            self.assertEqual(run.returncode, int(result))
            if result == '1':
                self.assertFalse((self.base / 'copies').exists())
        copies = (self.base / 'copies').read_text().splitlines()
        self.assertEqual([line.split()[-1] for line in copies],
                         [':' + name for name in ('ota', 'slots', 'ota-state', 'config_hw.py',
                          'config.py', 'secret.py', 'trust.py', 'boot.py', 'main.py')])
        self.assertEqual((self.base / 'calls').read_text().splitlines()[-1],
                         'connect dummy run tools/device_probe.py')

    def test_probe_prepares_active_slot_before_selftest(self):
        events = []
        store = Mock()
        store.return_value.load.return_value = {'active': 'B'}

        def prepare(ctx, root, key):
            self.assertFalse(ctx.trial)
            self.assertEqual((root, key), ('/slots/B', 'public'))
            ctx.version = 29
            events.append(ctx)

        def selftest(ctx):
            self.assertEqual(events, [ctx])
            with self.assertRaises(RuntimeError):
                ctx.confirm()
            with self.assertRaises(RuntimeError):
                ctx.check_update()
            return True

        modules = {'ota.boot': SimpleNamespace(prepare_slot=prepare),
                   'ota.storage': SimpleNamespace(Store=store),
                   'trust': SimpleNamespace(PUBLIC_KEY='public'),
                   'sys': SimpleNamespace(implementation=SimpleNamespace(name='micropython')),
                   'gc': SimpleNamespace(collect=lambda: None, mem_free=lambda: 0),
                   'ssl': SimpleNamespace(SSLContext=True),
                   'app_main': SimpleNamespace(selftest=Mock(side_effect=selftest))}
        with patch.dict(sys.modules, modules):
            exec((ROOT / 'tools/device_probe.py').read_text(), {})
        modules['app_main'].selftest.assert_called_once()
        store.return_value.save.assert_not_called()
