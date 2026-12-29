#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Versioned device-local preferences. No credentials in the JSON file."""
import os
import json
import gc
import app_config as cfg
import config
import memory_stats
import eventlog

PATH = '/settings.json'
# key, label, lower and upper inclusive limits. Temperature steps are 0.1 C.
OTA_MINUTES = (60,360,720,1440)
fields = (
 ('low_min','LOW stopp (°C)',-55,84),
 ('low_max','LOW start (°C)',-55,84),
 ('high_min','HIGH stopp (°C)',-55,84),
 ('high_max','HIGH start (°C)',-55,84),
 ('alarm','Larm (°C)',None,None),
 ('off','Återstartsskydd (s)',180,3600),
 ('hours','Historik (timmar, efter omstart)',1,6),
 ('blink','Blinka vid full historik',0,1),
 ('name','Webbsidans namn',1,40),
 ('width','Bredd (px)',320,1600),
 ('wifi','WiFi-kontroll (s)',1,60),
 ('ntp','Tidssynkronisering (h)',1,168),
 ('ota','OTA-kontroll',5,1440),
 ('gc','Minnesstädning (s)',2,10))
advanced = dict(sample=cfg.SAMPLE_MS//1000,wifi_retry=cfg.WIFI_RETRY_S,
 ntp_retry=cfg.NTP_RETRY_S,auto_ota=int(cfg.AUTO_OTA),
 logging=int(cfg.LOG_ENABLED),days=cfg.LOG_DAYS)
fields += (
 ('sample','Mätintervall (s, efter omstart)',2,4),
 ('wifi_retry','WiFi, längsta väntan vid nytt försök (s)',2,120),
 ('ntp_retry','NTP, första väntan vid nytt försök (s)',2,300),
 ('auto_ota','Automatisk OTA',0,1),
 ('logging','Händelseloggning',0,1),
 ('days','Behåll loggar (dagar)',1,90))
defaults = dict(low_min=cfg.LOW_TEMP_MIN,low_max=cfg.LOW_TEMP_MAX,
 high_min=cfg.HIGH_TEMP_MIN,high_max=cfg.HIGH_TEMP_MAX,alarm=cfg.HIGH_TEMP_ALARM,
 off=cfg.MIN_OFF_MS//1000,hours=cfg.HOURS,blink=int(cfg.MAX_BLINK),
 name=cfg.WEB_NAME,width=cfg.WEB_BREDD,wifi=cfg.CHECK_INTERVAL_WIFI,
 ntp=cfg.TIME_SYNC_REPEAT,ota=cfg.OTA_MINUTES_DEFAULT,gc=cfg.GC_SECONDS)
defaults.update(advanced)
current = defaults.copy()
revision = 0
source = 'Standard'
locked = False

def validate(data, form=False):
    if not isinstance(data,dict) or (not form and len(data)!=len(fields)):
        raise ValueError('Fel format')
    result = {}
    for i,(key,label,lo,hi) in enumerate(fields):
        v = data.get(key)
        try:
            if key == 'name':
                v = v.strip()
                if not lo <= len(v) <= hi or any(ord(c)<32 for c in v):
                    raise ValueError()
            else:
                if form:
                    v = float(v.replace(',','.')) if i<5 else int(v)
                if type(v) not in (int,float):
                    raise ValueError()
                if key == 'alarm':
                    if not -float('inf') < v < float('inf'):
                        raise ValueError()
                elif not lo <= v <= hi:
                    raise ValueError()
                elif i<5:
                    if abs(round(v*10)-v*10)>0.0001:
                        raise ValueError()
                elif type(v)!=int:
                    raise ValueError()
        except (ValueError,TypeError,AttributeError,OverflowError):
            raise ValueError('Ogiltigt värde för '+label)
        if key == 'ota' and v not in OTA_MINUTES:
            raise ValueError('Välj 1, 6, 12 eller 24 timmar.')
        result[key] = v
    if result['high_min'] > result['low_min']:
        raise ValueError('Kräver HIGH stopp ≤ LOW stopp.')
    if result['high_max'] > result['low_max']:
        raise ValueError('Kräver HIGH start ≤ LOW start.')
    return result

def apply(d,boot=False):
    global current,revision
    if boot:
        cfg.SAMPLE_MS = d['sample']*1000
        cfg.HOURS = d['hours']
        cfg.MAXLEN = cfg.HOURS * 3600000 // cfg.SAMPLE_MS
        cfg.MAX_TIME = str(cfg.HOURS)+'h'
    cfg.LOW_TEMP_MIN, cfg.LOW_TEMP_MAX = d['low_min'], d['low_max']
    cfg.HIGH_TEMP_MIN, cfg.HIGH_TEMP_MAX = d['high_min'], d['high_max']
    cfg.HIGH_TEMP_ALARM = d['alarm']
    cfg.MIN_OFF_MS = d['off']*1000
    cfg.MAX_BLINK = bool(d['blink'])
    cfg.WEB_NAME, cfg.WEB_BREDD = d['name'], d['width']
    cfg.CHECK_INTERVAL_WIFI, cfg.TIME_SYNC_REPEAT = d['wifi'], d['ntp']
    config.OTA_INTERVAL_MS = d['ota']*60000
    memory_stats.INTERVAL_MS = d['gc']*1000
    cfg.WIFI_RETRY_S = d['wifi_retry']
    cfg.NTP_RETRY_S = d['ntp_retry']
    cfg.AUTO_OTA = bool(d['auto_ota'])
    eventlog.configure(bool(d['logging']),d['days'])
    current = d
    revision += 1

class FutureFormat(Exception):
    pass

def read(path):
    with open(path,'rb') as f:
        raw = f.read(2049)
    if len(raw)>2048:
        raise ValueError('För stor fil')
    obj = json.loads(raw.decode())
    if not isinstance(obj,dict) or 'schema' not in obj:
        raise ValueError('Format')
    if obj['schema']!=1:
        raise FutureFormat()
    # v15 requires exactly the original keys in values.
    data = obj.get('values')
    extra = obj.get('advanced',advanced)
    if not isinstance(data,dict) or not isinstance(extra,dict) or len(extra)!=len(advanced):
        raise ValueError('Format')
    for key in advanced:
        if key in data or key not in extra:
            raise ValueError('Format')
        data[key] = extra[key]
    # Older firmware accepted any whole number from 5 to 1440 minutes.
    minutes = data.get('ota')
    if type(minutes)==int and 5 <= minutes <= 1440:
        data['ota'] = next(m for m in OTA_MINUTES if m >= minutes)
    return validate(data)

def write_settings(path,d):
    with open(path,'w') as f:
        json.dump({'schema':1,
                   'values':{k:v for k,v in d.items() if k not in advanced},
                   'advanced':{k:d[k] for k in advanced}},f)

def load(secret):
    global source,locked
    locked = False
    source = 'Standard'
    fallback = defaults.copy()
    # Read legacy display settings without copying credentials.
    for key,attr,kind in (('name','WEB_NAME',str),('width','WEB_BREDD',int)):
        v = getattr(secret,attr,None)
        if type(v)==kind:
            fallback[key] = v
    try:
        fallback = validate(fallback)
    except ValueError:
        fallback = defaults.copy()
    for path,title in ((PATH,'Sparade'),(PATH+'.bak','Säkerhetskopia')):
        try:
            d = read(path)
            source = title
            break
        except FutureFormat:
            locked = True
            source = 'Okänt format, skrivskyddat'
            d = fallback
            break
        except (OSError,ValueError,TypeError,OverflowError,RuntimeError) as e:
            if not isinstance(e,OSError) or not e.args or e.args[0]!=2:
                source = 'Läsfel, använder standard'
    else:
        d = fallback
    apply(d,True)

def sync():
    if hasattr(os,'sync'):
        os.sync()

def save(data):
    global source
    if locked:
        raise ValueError('Okänd filversion')
    d = validate(data)
    if d==current and source in ('Sparade','Standard'):
        return False
    gc.collect()
    extra = max(0,d['hours']*3600//d['sample']-cfg.MAXLEN)*2
    if extra and hasattr(gc,'mem_free') and gc.mem_free()<extra+65536:
        raise ValueError('Otillräckligt RAM för historiken')
    tmp = PATH+'.tmp'
    write_settings(tmp,d)
    sync()
    if read(tmp)!=d:
        raise ValueError('Kontroll av fil misslyckades')
    if source=='Standard':
        write_settings(PATH+'.bak',current)
        sync()
    if source=='Sparade':
        os.rename(PATH,PATH+'.bak')
        source = 'Säkerhetskopia'
        sync()
    os.rename(tmp,PATH)
    sync()
    source = 'Sparade'
    apply(d)
    return True
