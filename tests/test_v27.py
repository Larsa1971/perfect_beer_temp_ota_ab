#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import test_v10

DIR, FILE = 0x4000, 0x8000


class Filesystem(unittest.TestCase):
    def setUp(self):
        self.page = test_v10.Layout()
        self.page.setUp()
        self.addCleanup(self.page.doCleanups)
        import filesystem_web
        self.fs = filesystem_web
        self.web = self.page.web
        self.web.task_handler.system = dict(slot='B', version='27', reserve='A (v26)')
        self.tree = {
            '/': [('slots', DIR, 1), ('pre-v1', DIR, 2), ('secret.py', FILE, 3, 63)],
            '/slots': [('A', DIR, 4), ('B', DIR, 5)],
            '/slots/A': [('old.py', FILE, 6, 25)],
            '/slots/B': [('app_main.py', FILE, 7, 161), ('empty', DIR, 8)],
            '/slots/B/empty': [],
            '/pre-v1': [('<old>&".py', FILE, 9, 21)],
        }
        self.paths = []
        def listing(path):
            self.paths.append(path)
            return iter(self.tree[path])
        self.disk = SimpleNamespace(ilistdir=listing)
        for cm in [patch.object(self.fs, 'os', self.disk),
                   patch.object(self.web, 'get_fs_kb', return_value=(1536, 512))]:
            cm.start()
            self.addCleanup(cm.stop)

    def test_summary_does_not_walk(self):
        html = self.page.request('/settings')
        for text in ['<section id="filsystem"><h2>Filsystem</h2>', '1536 KiB ledigt',
                     'Totalt 2048 KiB', '512 KiB använt (25 %)', 'B · v27',
                     'A (v26)', '/settings?fs=1#filsystem']:
            self.assertIn(text, html)
        self.assertTrue(html.endswith('</html>'))
        self.assertFalse(self.paths)

    def test_flash_capacity_without_listing(self):
        page = self.page.request('/settings')
        self.assertIn('Pico 2 W<strong>4096 KiB', page)
        self.assertIn('Firmwareområde<span>2048 KiB', page)
        self.assertNotIn('Synliga filer', page)
        self.assertFalse(self.paths)

    def test_flash_breakdown(self):
        self.tree['/'] = [('app', DIR, 1), ('boot.py', FILE, 2, 319)]
        self.tree['/app'] = [('code.py', FILE, 3, 293000)]
        with patch.object(self.web, 'get_fs_kb', return_value=(1532, 516)):
            page = self.page.request('/settings?fs=1')
        self.assertIn('Synliga filer<span class="size">286,4 KiB', page)
        self.assertIn('Filsystem och block<span class="size">229,6 KiB', page)
        self.assertIn('Ledigt<span class="size">1532 KiB', page)

    def test_flash_inconsistent_or_incomplete(self):
        for size, partial, current in [(0, True, (1536,512)), (1, False, (1532,516)),
                                       (524289, False, (1536,512))]:
            text = self.fs._breakdown(size, partial, 1536, 512, current)
            self.assertIn('osäker', text)
            self.assertNotIn('Filsystem och block', text)

    def test_other_partition_size(self):
        with patch.object(self.web, 'get_fs_kb', return_value=(1024, 512)):
            page = self.page.request('/settings?fs=1')
        self.assertIn('Firmwareområde<span>2560 KiB', page)
        self.assertIn('Totalt 1536 KiB', page)

    def test_folders_before_files_at_every_level(self):
        self.tree['/'] = [('boot.py', FILE, 1, 5), ('data', DIR, 2),
                          ('config.py', FILE, 3, 10), ('log', DIR, 4)]
        self.tree['/data'] = [('stats.txt', FILE, 1, 20), ('archive', DIR, 2)]
        self.tree['/data/archive'] = [('old.txt', FILE, 1, 7)]
        self.tree['/log'] = [('event.txt', FILE, 1, 1)]
        page = self.page.request('/settings?fs=1').split('<section id="filsystem">')[1]
        order = ['data/', 'archive/', 'old.txt', 'stats.txt', 'log/', 'event.txt',
                 'boot.py', 'config.py']
        positions = [page.index('>'+name+'<') for name in order]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('class="total">43 B', page)
        self.assertEqual(page.count('class="file"'), 5)

    def test_inventory_read_only(self):
        with patch.object(self.web, 'get_fs_kb', return_value=(None, None)):
            page = self.page.request('/settings?fs=1&path=%2Fsecret.py')
        html = page.split('<section id="filsystem">')[1]
        self.assertIn('Flashutrymmet kunde inte läsas', html)
        self.assertEqual(self.paths[0], '/')
        self.assertEqual(set(self.paths), set(self.tree))
        for text in ['A/ · Reserv (v26)', 'B/ · Aktiv v27', 'Möjlig äldre installation',
                     '&lt;old&gt;&amp;&quot;.py', 'secret.py', '4 filer med känd storlek']:
            self.assertIn(text, html)
        for size in (0, 21, 25, 161, 186, 270):
            self.assertIn('class="total">%d B' % size, html)
        for text in ['<old>', '<form', 'download', 'href="/secret']:
            self.assertNotIn(text, html)
        writer = test_v10.Writer()
        with patch('builtins.open', side_effect=AssertionError('no file reads')):
            asyncio.run(self.fs.panel(writer, self.web, True))
        self.assertIn(b'63 B', writer.data)

    def test_missing_entries_and_three_field_tuples(self):
        self.tree['/'] = [('a', FILE, 0), ('gone', FILE, 1), ('link', 0xa000, 2)]
        def stat(path):
            if path == '/a':
                return (0, 0, 0, 0, 0, 0, 314)
            raise OSError()
        self.disk.stat = stat
        html = self.page.request('/settings?fs=1')
        self.assertIn('≥ 314 B', html)
        self.assertIn('Ofullständig', html)
        self.assertEqual(self.paths, ['/', '/'])
        self.assertNotIn('/pre-v1/', html)
        self.assertTrue(html.endswith('</html>'))

    def test_interrupted_scan_releases_lock(self):
        class LostConnection(test_v10.Writer):
            async def awrite(self, chunk):
                if b'old.py' in chunk:
                    raise OSError()
        with self.assertRaises(OSError):
            asyncio.run(self.fs.panel(LostConnection(), self.web, True))
        self.assertFalse(self.fs._busy)
        with patch.object(self.fs, '_busy', True):
            self.assertIn('inventering pågår', self.page.request('/settings?fs=1'))
        self.assertIn('app_main.py', self.page.request('/settings?fs=1'))

    def test_large_directory_streams(self):
        self.disk.ilistdir = lambda path: (('day%d.txt' % n, FILE, n, 2) for n in range(1000))
        class Sink:
            largest = 0
            async def awrite(self, chunk):
                self.largest = max(self.largest, len(chunk))
        sink = Sink()
        self.assertEqual(asyncio.run(self.fs._walk(sink, {})), (1000, False, 2000, False))
        self.assertLess(sink.largest, 512)
