#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Log viewer and download routes. Read only plain text, never arbitrary paths."""
import os
import eventlog
import web_server as web
import secret

def quoted(name):
    return name.replace(' ','%20').replace(',','%2C').replace('(','%28').replace(')','%29')

async def panel(writer, nonce):
    await web._awrite(writer, """<section id="loggar"><h2>Händelseloggar</h2>
<p>En fil per dygn. %s Äldre loggformat rensas inte automatiskt.</p>""" % (("Sparade kalenderdagar: %d." % eventlog.KEEP) if eventlog.enabled else "Loggning och automatisk rensning är av."))
    if eventlog.warning:
        await web._awrite(writer,'<p role="alert">'+web.html_escape(eventlog.warning)+'</p>')
    names = eventlog.files()
    if not names:
        await web._awrite(writer,'<p>Inga loggfiler ännu.</p>')
    for name in names:
        url = quoted(name)
        await web._awrite(writer, """<article><a target="_blank" rel="noopener" href="/log/view?name=%s">%s</a>
<a download href="/log/download?name=%s">Ladda ner</a>
<details><summary>Radera</summary><form method="post" action="/log/delete">
<input type="hidden" name="name" value="%s"><input type="hidden" name="key" value="%s">
<label>Lösenord för radering<input type="password" name="pwd" autocomplete="current-password" required></label>
<button class="remove" type="submit">Bekräfta radering av %s</button>
</form></details></article>""" % (url,name,url,name,nonce,name))
    await web._awrite(writer,'</section>')

async def route(writer, path, params, method, nonce):
    deleting = path=='/log/delete'
    if method != ('POST' if deleting else 'GET'):
        return await web._send_text(writer,'Fel metod',status_line='405 Method Not Allowed')
    if deleting and (not secret.WEB_PASSWORD or params.get('pwd')!=secret.WEB_PASSWORD
                     or params.get('key')!=nonce):
        return await web._send_text(writer,'Fel lösenord eller gammal sida',status_line='403 Forbidden')
    name = params.get('name','')
    try:
        full = eventlog.path(name)
        if os.stat(full)[0] & 0x4000:
            raise ValueError()
    except (ValueError,OSError):
        return await web._send_text(writer,'Loggen hittades inte',status_line='404 Not Found')
    if deleting:
        try:
            os.remove(full)
        except OSError:
            return await web._send_text(writer,'Kunde inte radera loggen',status_line='503 Service Unavailable')
        return await web._send_text(writer,'Raderad',status_line='303 See Other',
                                    extra_headers=['Location: /settings#loggar'])
    extra = ['X-Content-Type-Options: nosniff']
    if path=='/log/download':
        extra.append('Content-Disposition: attachment; filename="'+name+'"')
    await web._send_file_stream(writer,full,'text/plain; charset=utf-8',extra_headers=extra)
