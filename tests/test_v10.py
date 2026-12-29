#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import asyncio
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'app'), str(ROOT/'device')]

class Writer:
    data = b''
    async def awrite(self, chunk):
        self.data += chunk
    async def drain(self):
        pass
    async def aclose(self):
        pass

class Layout(unittest.TestCase):
    def setUp(self):
        mods = dict(uasyncio=asyncio, task_handler=SimpleNamespace(TASKS={}),
                    time_handler=Mock(), controller=SimpleNamespace(DISPLAY_DATA={}),
                    secret=SimpleNamespace(WEB_PASSWORD='test'))
        cm = patch.dict(sys.modules, mods)
        cm.start()
        self.addCleanup(cm.stop)
        import web_server as web
        self.web = web

    def request(self, path, body=None):
        async def run():
            reader = asyncio.StreamReader()
            writer = Writer()
            request = 'GET ' if body is None else 'POST '
            reader.feed_data((request+path+' HTTP/1.1\r\nContent-Length: %d\r\n\r\n%s' %
                              (len(body or ''),body or '')).encode())
            reader.feed_eof()
            await self.web.handle_client(reader,writer)
            return writer.data.decode()
        with patch.object(self.web.memory_stats,'collect'):
            return asyncio.run(run())

    def test_sections(self):
        with patch.multiple(self.web,get_ram_kb=lambda:(1,2),get_start_time_str=lambda:'',
                            get_uptime=lambda:'',get_tasks_status=lambda:[],
                            list_data_files=lambda:['prov.txt']):
            html = self.request('/')
        self.assertEqual(re.findall('<h2>(.*?)</h2>',html),[
            'Displaydata','Tasks','Daglig statistik','Minne och Minnesstädning',
            'System och uppdatering','Administration'])
        self.assertNotIn('toLocaleTimeString',html)
        self.assertIn('role="status" hidden></div>',html)
        self.assertIn('setInterval(tick, 5000)',html)
        self.assertEqual(html.count('type="password"'),1)
        self.assertIn('id="delete_password"',html.split('Daglig statistik')[1].split('</div>')[0])
        self.assertIn('href="/settings"',html)
        self.assertNotIn('formaction=',html)
        self.assertIn('fetch("/delete"',html)
        self.assertIn('data-file="prov.txt"',html)

    def test_compressor_hours(self):
        with patch.multiple(self.web, get_ram_kb=lambda:(1,2), get_start_time_str=lambda:'',
                            get_uptime=lambda:'', get_tasks_status=lambda:[], list_data_files=lambda:[]):
            with patch.dict(self.web.controller.DISPLAY_DATA,
                            comp_on_seconds_yesterday=3598, comp_on_seconds_today=900):
                page = self.request('/')
            with patch.dict(self.web.controller.DISPLAY_DATA, comp_on_seconds_today=0, clear=True):
                empty = self.request('/')
        self.assertIn('Kompressortid igår (h)', page)
        self.assertIn('Kompressortid idag (h)', page)
        self.assertIn('id="comp_on_hours_yesterday">0.999</td>', page)
        self.assertIn('id="comp_on_hours">0.250</td>', page)
        self.assertIn('id="comp_on_hours_yesterday">--</td>', empty)
        self.assertIn('id="comp_on_hours">0.000</td>', empty)
        self.assertIn('hours(d.comp_on_seconds_yesterday)', page)
        self.assertIn('hours(d.comp_on_seconds_today)', page)

    def test_commands(self):
        html = self.request('/settings')
        self.assertIn('id="commands" method="post"',html)
        self.assertIn('HIGH start (°C)',html)
        self.assertIn('name="alarm" type="number" step="any"',html)
        advanced = html.split('<summary>Avancerat</summary>')[1].split('</details>')[0]
        self.assertIn('form="commands" type="password"',advanced)
        for endpoint in ('/ota','/reboot'):
            self.assertIn('form="commands" type="submit" formaction="'+endpoint+'"',advanced)
        self.assertIn('value="save"',html)

    def test_protected(self):
        for endpoint in ('/delete','/ota','/reboot'):
            self.assertIn('400 Bad Request',self.request(endpoint))
            self.assertIn('403 Forbidden',self.request(endpoint,'pwd=bad'))
        with patch.object(self.web,'delete_data_file') as delete:
            self.assertIn('200 OK',self.request('/delete','name=prov.txt&pwd=test'))
            delete.assert_called_once_with('prov.txt')
