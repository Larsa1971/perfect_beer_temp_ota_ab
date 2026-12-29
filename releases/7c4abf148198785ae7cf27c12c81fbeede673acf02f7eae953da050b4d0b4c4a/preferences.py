#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Small streamed form, loaded on first visit."""
import os
import binascii
import settings as st
import secret
import memory_stats
import web_server as web

nonce = binascii.hexlify(os.urandom(16)).decode()
head = """<!doctype html><html lang="sv"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Inställningar</title><style>
body{background:#eff5f5;color:#153342;font:16px/1.5 system-ui;margin:1.2rem auto;padding:0 16px;max-width:640px}
a,h2,summary{color:#006961}h1{margin:.5em 0}h2,summary{font-size:1.1rem;font-weight:650}
form{background:white;border-radius:16px;padding:1px 5% 24px}
label{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:9px 0;border-bottom:1px solid #e8eeee}
input,select,button{box-sizing:border-box;font:inherit;border:1px solid #afc4c6;border-radius:7px;padding:9px;width:40%;min-width:0}
input[type=text],input[type=password]{width:55%}
button,summary{cursor:pointer;margin-top:18px}button{width:100%;background:#006961;color:white;font-weight:600}
button[formaction="/reboot"]{background:white;color:#932d22}p{padding:10px;background:#d9eeea;border-radius:8px}
section{background:white;border-radius:16px;margin-top:18px;padding:4px 5% 16px}
article{border-top:1px solid #d4dfdf;padding:14px 0;overflow-wrap:anywhere}
article>a:first-child{display:block;font-weight:600;margin-bottom:8px}
article details{display:inline-block;margin-left:20px;vertical-align:top}
article details[open]{display:block;margin:10px 0 0}
article summary{font-size:1rem;margin:0;color:#932d22}
article form{padding:0}button.remove{background:#972e23;overflow-wrap:anywhere}
</style>"""
navigation = """<a href="/">← Status</a> · <a href="#filsystem">Filsystem</a><h1>Inställningar</h1>
<form id="commands" method="post" hidden><button type="submit" disabled></button></form>"""

async def page(reader,writer,request,length):
    memory_stats.collect('Inställningar')
    msg = ''
    status = '200 OK'
    if request.startswith('POST '):
        if not 0 < length <= 1536:
            return await web._send_text(writer,'Fel storlek',status_line='400 Bad Request')
        body = (await reader.readexactly(length)).decode()
        _, params = web.parse_path_and_query('POST /?'+body+' HTTP/1.1')
        if not secret.WEB_PASSWORD or params.get('pwd')!=secret.WEB_PASSWORD:
            return await web._send_text(writer,'Fel lösenord',status_line='403 Forbidden')
        if params.get('token')!=nonce+str(st.revision):
            return await web._send_text(writer,'Ladda om sidan.',status_line='409 Conflict')
        try:
            action = params.get('action')
            if action=='reset':
                data = st.defaults.copy()
            elif action=='save':
                data = st.validate(params,True)
            else:
                raise ValueError('Ogiltigt val')
            msg = 'Sparat.' if st.save(data) else 'Inga ändringar.'
        except ValueError as exc:
            status,msg = '400 Bad Request',str(exc)
        except (MemoryError,OSError):
            status,msg = '503 Service Unavailable','Skrivfel. Kontrollera lagringsutrymmet.'
    elif not request.startswith('GET '):
        return await web._send_text(writer,'GET/POST',status_line='405 Method Not Allowed')
    token = nonce+str(st.revision)
    values = st.current
    if values['hours']!=st.cfg.HOURS or values['sample']*1000!=st.cfg.SAMPLE_MS:
        msg += ' Historik eller mätintervall ändras vid nästa omstart. Aktivt: %s, %d s.' % (st.cfg.MAX_TIME,st.cfg.SAMPLE_MS//1000)
    await web._send_headers(writer,status,'text/html; charset=utf-8',
        extra_headers=['X-Frame-Options: DENY',"Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; form-action 'self'"])
    import filesystem_web
    await web._awrite(writer, head)
    await web._awrite(writer, filesystem_web.STYLE)
    await web._awrite(writer,navigation+'<p>'+web.html_escape(st.source+' · '+msg)+'</p>'
        +'<form method="post" action="/settings"><input type="hidden" name="token" value="'+token+'">')
    groups = {'low_min':'Temperatur','off':'Kompressor','hours':'Historik','name':'Webbsida'}
    for i,(k,label,low,high) in enumerate(st.fields):
        prefix = '<h2>'+groups[k]+'</h2>' if k in groups else ''
        if k=='wifi':
            prefix = '<details><summary>Avancerat</summary>'
        val = web.html_escape(values[k])
        if k=='ota':
            control = '<select name="ota">'
            for minutes in st.OTA_MINUTES:
                hours = minutes//60
                control += '<option value="%d"%s>%d %s</option>' % (
                    minutes,' selected' if minutes==values[k] else '',hours,
                    'timme' if hours==1 else 'timmar')
            control += '</select>'
        elif k in ('blink','auto_ota','logging'):
            control = '<select name="%s"><option value="0">Av</option><option value="1"%s>På</option></select>' % (k,' selected' if values[k] else '')
        else:
            if k=='name':
                attr = 'type="text" maxlength="40"'
            elif k=='alarm':
                attr = 'type="number" step="any"'
            else:
                attr = 'type="number" min="%s" max="%s" step="%s"'%(low,high,'0.1' if i<5 else '1')
            control = '<input required name="%s" %s value="%s">'%(k,attr,val)
        await web._awrite(writer,prefix+'<label>'+label+control+'</label>')
    await web._awrite(writer,"""
<p>Kortare lagringstid kan radera äldre dygnsloggar vid nästa rensning. Avstängd loggning pausar även rensning. Manuell OTA fungerar även när automatisk OTA är av.</p>
<h2>Uppdatering och omstart</h2>
<p>OTA söker efter en ny version när kompressorn är avstängd. Följ resultatet under System och uppdatering på statussidan.</p>
<label>Lösenord för åtgärd<input form="commands" type="password" name="pwd" required autocomplete="current-password"></label>
<button form="commands" type="submit" formaction="/ota">Starta OTA-uppdatering</button>
<details><summary>Starta om</summary>
<p>Omstart tömmer temperaturhistoriken i RAM. Spara först eventuella ändringar.</p>
<button form="commands" type="submit" formaction="/reboot">Bekräfta omstart</button>
</details></details><p>Temperaturgränser gäller vid nästa mätning.
Kontrollera kompressorns minsta vilotid. Använd bara ett betrott nätverk (HTTP).</p>
<label>Lösenord för inställningar<input type="password" name="pwd" required autocomplete="current-password"></label>
<button name="action" value="save">Spara inställningar</button>
<details><summary>Återställ</summary><p>Ersätter alla val med fabriksinställningar.</p>
<button name="action" value="reset">Bekräfta återställning</button></details></form>""")
    import log_web
    await log_web.panel(writer,nonce)
    expanded = request.startswith('GET ') and web.parse_path_and_query(request)[1].get('fs') == '1'
    await filesystem_web.panel(writer, web, expanded)
    await web._awrite(writer,'</html>')
    await writer.drain()
