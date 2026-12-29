#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Read-only inventory of the local flash. No client-supplied paths."""
import os
import uasyncio as asyncio
from web_response import html_escape, _awrite

_busy = False
_MAX_DEPTH = 16

STYLE = """<style>
#filsystem{font-variant-numeric:tabular-nums}
#filsystem .pair{display:flex;justify-content:space-between;gap:8px;padding:5px 0}
#filsystem progress{width:100%;height:14px;accent-color:#006961}
#filsystem .dir{position:relative;border-top:1px solid #d4dfdf}
#filsystem summary{font-size:1rem;margin:0;padding:10px 7em 10px 0;overflow-wrap:anywhere}
#filsystem .total{position:absolute;top:10px;right:0;pointer-events:none}
#filsystem .branch{border-left:2px solid #d4dfdf;padding-left:9px}
#filsystem .file{font:14px/1.5 monospace;overflow-wrap:anywhere;min-width:0}
#filsystem small{display:block;color:#476070;margin:8px 0}
#filsystem .warn{color:#783d0a;background:#fff2db}
#filsystem .size{white-space:nowrap}
#filsystem .load{display:block;text-align:center;padding:9px;background:#006961;
color:white;text-decoration:none;border-radius:7px;margin:12px 0;font-weight:600}
</style>"""


def _label(path, system):
    if path == '/pre-v1':
        return ' · Möjlig äldre installation'
    if path in ('/slots/A', '/slots/B'):
        slot = path[-1]
        if slot == system.get('slot'):
            return ' · Aktiv v' + html_escape(system.get('version'))
        reserve = system.get('reserve', '')
        if reserve.startswith(slot + ' '):
            return ' · Reserv ' + html_escape(reserve[2:])
        return ' · Inaktiv'
    return ''


async def _walk(writer, system):
    # Two passes per directory keep folders first without buffering files.
    # Frame: path, iterator, subtotal, incomplete, scanning directories.
    stack = []
    count = 0
    path = '/'
    legacy = False
    while True:
        if path is not None:
            name = path.split('/')[-1] + '/'
            await _awrite(writer, '<div class="dir"><details%s><summary>%s%s</summary><div class="branch">' %
                          (' open' if path in ('/', '/slots') else '', html_escape(name), _label(path, system)))
            try:
                entries = os.ilistdir(path)
            except OSError:
                entries = None
            stack.append([path, entries, 0, entries is None, True])
            path = None
        frame = stack[-1]
        try:
            item = next(frame[1]) if frame[1] is not None else None
        except StopIteration:
            item = None
        except OSError:
            frame[3] = True
            item = None
        if item is None:
            if frame[4] and frame[1] is not None:
                frame[4] = False
                try:
                    frame[1] = os.ilistdir(frame[0])
                    continue
                except OSError:
                    frame[3] = True
            stack.pop()
            if frame[3]:
                await _awrite(writer, '<small>Ofullständig lista eller storlek.</small>')
            await _awrite(writer, '</div></details><span class="total">%s%d B</span></div>' %
                          ('≥ ' if frame[3] else '', frame[2]))
            if not stack:
                return count, legacy
            stack[-1][2] += frame[2]
            if frame[3]:
                stack[-1][3] = True
            continue
        # Give temperature control a turn even when socket writes don't block.
        await asyncio.sleep(0)
        name, kind = item[0], item[1]
        if name in ('.', '..') or (kind == 0x4000) != frame[4]:
            continue
        child = ('' if frame[0] == '/' else frame[0]) + '/' + name
        label = html_escape(name)
        try:
            if kind == 0x4000:
                if child == '/pre-v1':
                    legacy = True
                if len(stack) < _MAX_DEPTH:
                    path = child
                    continue
                label += '/ (för djup katalog)'
                size = None
            elif kind == 0x8000:
                size = item[3] if len(item) > 3 and item[3] is not None else os.stat(child)[6]
            else:
                size = None  # Do not follow links or special entries.
        except OSError:
            size = None
        if size is None:
            frame[3] = True
            value = 'Okänd'
        else:
            count += 1
            frame[2] += size
            value = '%d B' % size
        await _awrite(writer, '<div class="pair"><span class="file">%s</span><span class="size">%s</span></div>' %
                      (label, value))


async def panel(writer, web, expanded):
    global _busy
    system = getattr(web.task_handler, 'system', {})
    free, used = web.get_fs_kb()
    await _awrite(writer, '<section id="filsystem"><h2>Filsystem</h2>')
    if free is None or used is None or free + used <= 0:
        await _awrite(writer, '<p>Flashutrymmet kunde inte läsas.</p>')
    else:
        total = free + used
        await _awrite(writer, '<div class="pair"><strong>%d KiB ledigt</strong><span>Totalt %d KiB</span></div>'
                      '<progress aria-label="Använt flashminne" max="%d" value="%d"></progress>'
                      '<small>%d KiB använt (%d %%)</small>' % (free, total, total, used, used, used*100//total))
    await _awrite(writer, '<div class="pair">Aktiv app<strong>%s · v%s</strong></div>'
                  '<div class="pair">Reserv<strong>%s</strong></div>'
                  '<small>Skrivskyddad översikt. Endast namn och storlekar visas.</small>' %
                  (html_escape(system.get('slot','–')), html_escape(system.get('version','–')),
                   html_escape(system.get('reserve','Ingen'))))
    if expanded and not _busy:
        _busy = True
        try:
            await _awrite(writer, '<small>Öppna en katalog för att se innehållet. Storleken inkluderar underkataloger.</small>')
            count, legacy = await _walk(writer, system)
            await _awrite(writer, '<small>%d filer med känd storlek. Flashminnet används även av filsystemet.</small>' % count)
            if legacy:
                await _awrite(writer, '<p class="warn">/pre-v1/ kan innehålla en äldre installation. Kontrollera innehållet innan du tar bort något.</p>')
        finally:
            _busy = False
    elif expanded:
        await _awrite(writer, '<p>En inventering pågår. Försök igen om en stund.</p>')
    await _awrite(writer, '<a class="load" href="/settings?fs=1#filsystem">%s</a>'
                  '<small>Spara eventuella ändringar först. Länken laddar om sidan.</small></section>' %
                  ('Uppdatera fillistan' if expanded else 'Visa kataloger och filer'))
