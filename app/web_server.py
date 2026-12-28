import settings
import app_config as cfg
import uasyncio as asyncio
import time
import task_handler
import time_handler
import controller
import gc
import memory_stats
import secret
import os

start_time = time.localtime()

DATA_DIR = "/data"

# -------------------------
# Helpers
# -------------------------

def html_escape(v):
    try:
        s = "" if v is None else str(v)
    except Exception:
        s = ""
    s = s.replace("&", "&amp;")
    s = s.replace("<", "&lt;")
    s = s.replace(">", "&gt;")
    s = s.replace('"', "&quot;")
    s = s.replace("'", "&#39;")
    return s


async def _awrite(writer, data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    await writer.awrite(data)


async def _send_headers(writer, status_line="200 OK", content_type="text/plain; charset=utf-8",
                        extra_headers=None, content_length=None):
    if extra_headers is None:
        extra_headers = []

    await _awrite(writer, "HTTP/1.1 {}\r\n".format(status_line))
    await _awrite(writer, "Content-Type: {}\r\n".format(content_type))
    await _awrite(writer, "Cache-Control: no-store, no-cache, must-revalidate, max-age=0\r\n")
    await _awrite(writer, "Pragma: no-cache\r\n")
    await _awrite(writer, "Expires: 0\r\n")
    await _awrite(writer, "Connection: close\r\n")

    if content_length is not None:
        await _awrite(writer, "Content-Length: {}\r\n".format(int(content_length)))

    for h in extra_headers:
        await _awrite(writer, h)
        await _awrite(writer, "\r\n")

    await _awrite(writer, "\r\n")
    await writer.drain()


async def _send_bytes(writer, body_bytes, status_line="200 OK", content_type="text/plain; charset=utf-8",
                      extra_headers=None):
    await _send_headers(writer, status_line=status_line, content_type=content_type,
                        extra_headers=extra_headers, content_length=len(body_bytes))
    await _awrite(writer, body_bytes)
    await writer.drain()


async def _send_text(writer, text, status_line="200 OK", content_type="text/plain; charset=utf-8",
                     extra_headers=None):
    b = text.encode("utf-8")
    await _send_bytes(writer, b, status_line=status_line, content_type=content_type, extra_headers=extra_headers)


async def _send_file_stream(writer, full_path, content_type, status_line="200 OK",
                            extra_headers=None, chunk_size=1024):
    try:
        st = os.stat(full_path)
        size = st[6]
    except Exception:
        size = None

    await _send_headers(writer, status_line=status_line, content_type=content_type,
                        extra_headers=extra_headers, content_length=size)

    with open(full_path, "rb") as f:
        while True:
            buf = f.read(chunk_size)
            if not buf:
                break
            await writer.awrite(buf)

    await writer.drain()


def _http_error_body(status_code, body_html):
    reason = "Forbidden" if status_code == 403 else "Error"
    status_line = "{} {}".format(status_code, reason)
    return status_line, body_html.encode("utf-8"), "text/html; charset=utf-8"


# -------------------------
# Space / memory helpers
# -------------------------

def get_ram_kb():
    # heap RAM
    free_b = memory_stats.sample()
    used_b = gc.mem_alloc()
    return free_b // 1024, used_b // 1024


def get_fs_kb(path="/"):
    # filesystem (flash) stats
    try:
        st = os.statvfs(path)
        frsize = st[1]
        total_b = st[2] * frsize
        free_b = st[3] * frsize
        used_b = total_b - free_b
        return free_b // 1024, used_b // 1024
    except Exception:
        return None, None


def ota_info(out):
    start = time_handler.start_time_s
    for name,key in (('check_time','ota_last'),('install_time','ota_install')):
        tick = getattr(task_handler,name,None)
        out[key] = time_handler.timestamp(start+tick) if start and tick is not None else '--'
    out.setdefault('ota_remote','--')
    due = getattr(task_handler,'next_check',None)
    if not cfg.AUTO_OTA:
        out['ota_next'] = 'Av'
    elif due is None or not start:
        out['ota_next'] = '--'
    else:
        wait = time.ticks_diff(due,time.ticks_ms())
        out['ota_next'] = time_handler.timestamp(time.time()+wait//1000) if wait>0 else 'Väntar'

def get_display_with_space():
    # Return a display dict with RAM+Flash keys added (without modifying controller.DISPLAY_DATA)
    d = controller.DISPLAY_DATA
    out = {}
    try:
        out.update(d)
    except Exception:
        pass

    out.update(getattr(task_handler, 'system', {}))
    ota_info(out)
    out['ota_status'] = getattr(task_handler, 'status', '--')
    out['wifi_status'] = getattr(task_handler, 'wifi_status', '--')
    out['clock_status'] = getattr(task_handler, 'clock_status', '--')
    ram_free_kb, ram_used_kb = get_ram_kb()

    # Flash free/used: use DATA_DIR if possible, otherwise "/"
    flash_free_kb, flash_used_kb = get_fs_kb(DATA_DIR)
    if flash_free_kb is None:
        flash_free_kb, flash_used_kb = get_fs_kb("/")

    out.update(memory_stats.stats)
    out['gc_free_kb'] = memory_stats.last_free_kib()
    out["mem_free_kb"] = ram_free_kb
    out["mem_used_kb"] = ram_used_kb
    out["flash_free_kb"] = flash_free_kb if flash_free_kb is not None else "--"
    out["flash_used_kb"] = flash_used_kb if flash_used_kb is not None else "--"
    return out


# -------------------------
# File listing helpers
# -------------------------

def url_decode(s: str) -> str:
    out = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == '+':
            out.append(32)
            i += 1
        elif c == '%' and i + 2 < len(s):
            try:
                out.append(int(s[i+1:i+3], 16))
                i += 3
            except:
                out.extend(c.encode())
                i += 1
        else:
            out.extend(c.encode())
            i += 1
    return out.decode()


def safe_join_data(filename: str) -> str:
    filename = filename.replace("\\", "/")
    if any(ord(c) < 32 or c == chr(34) for c in filename) or "/" in filename or ".." in filename or filename == "":
        raise ValueError("Invalid filename")
    return DATA_DIR.rstrip("/") + "/" + filename


def list_data_files():
    try:
        files = os.listdir(DATA_DIR)
    except OSError:
        return []
    out = []
    for f in files:
        if f in (".", ".."):
            continue
        try:
            st = os.stat(DATA_DIR + "/" + f)
            if (st[0] & 0x4000) == 0:
                out.append(f)
        except:
            out.append(f)
    out.sort()
    return out


def delete_data_file(filename: str):
    full = safe_join_data(filename)
    os.remove(full)


# -------------------------
# Status data
# -------------------------

def get_uptime():
    return time_handler.get_uptime()


def get_start_time_str():
    return time_handler.timestamp(time_handler.start_time_s) if time_handler.start_time_s else "--"


def get_tasks_status():
    now_ms = time.ticks_ms()
    now_s = time_handler.uptime_ms() // 1000

    status_list = []
    for name in sorted(task_handler.TASKS.keys()):
        task = task_handler.TASKS[name]
        last_health = task_handler.HEALTH.get(name, 0)
        stale = time.ticks_diff(now_ms, last_health)
        status = "Klar" if task.done() else "Körs"

        start_s = task_handler.HEALTH_START.get(name)
        uptime = "0.000" if start_s is None else "{:.3f}".format((now_s - start_s) / 86400)

        status_list.append({
            "name": name,
            "status": status,
            "stale_ms": stale,
            "Upptid": uptime
        })
    return status_list


def get_status_json_body_bytes():
    import ujson
    payload = {
        "start_time": get_start_time_str(),
        "uptime": get_uptime(),
        "tasks": get_tasks_status(),
        "display": get_display_with_space()
    }
    return ujson.dumps(payload).encode("utf-8")


def get_display_json_body_bytes():
    import ujson
    payload = {
        "start_time": get_start_time_str(),
        "uptime": get_uptime(),
        "display": get_display_with_space()
    }
    return ujson.dumps(payload).encode("utf-8")


def get_tasks_json_body_bytes():
    import ujson
    payload = {"tasks": get_tasks_status()}
    return ujson.dumps(payload).encode("utf-8")


# -------------------------
# HTML page (streaming)
# -------------------------

def _build_status_values():
    uptime = get_uptime()
    start_str = get_start_time_str()

    d = get_display_with_space()
    tasks = get_tasks_status()

    if tasks:
        rows = []
        for t in tasks:
            rows.append(
                "<tr>"
                "<td>%s</td>"
                "<td>%s</td>"
                "<td>%s</td>"
                "<td>%s</td>"
                "</tr>" % (
                    html_escape(t.get("name", "")),
                    html_escape(t.get("status", "")),
                    html_escape(t.get("stale_ms", "")),
                    html_escape(t.get("Upptid", "")),
                )
            )
        tasks_rows = "".join(rows)
    else:
        tasks_rows = "<tr><td colspan='4'>Inga tasks</td></tr>"

    files = list_data_files()
    if files:
        file_items = []
        for f in files:
            ef = html_escape(f)
            file_items.append(
                "<li>"
                "<a href=\"#\" data-file=\"%s\" onclick=\"openFile(this.dataset.file);return false;\">%s</a> "
                "<a class=\"dl\" href=\"/download?name=%s\">[ladda ner]</a> "
                "<a class=\"dl\" href=\"#\" data-file=\"%s\" onclick=\"deleteFile(this.dataset.file);return false;\">[radera]</a>"
                "</li>" % (ef, ef, ef, ef)
            )
        files_items_html = "".join(file_items)
    else:
        files_items_html = "<li>(Inga filer i %s)</li>" % html_escape(DATA_DIR)

    web_bredd = cfg.WEB_BREDD

    return {
        "web_name": html_escape(cfg.WEB_NAME),
        "history_time": cfg.MAX_TIME,
        "web_bredd": web_bredd,
        "version": html_escape(d.get("version", "--")),
        "slot": html_escape(d.get("slot", "--")),
        "reserve": html_escape(d.get("reserve", "--")),
        "boot_status": html_escape(d.get("boot_status", "--")),
        "ota_status": html_escape(d.get("ota_status", "--")),
        "ota_last": html_escape(d.get("ota_last", "--")),
        "ota_remote": html_escape(d.get("ota_remote", "--")),
        "ota_next": html_escape(d.get("ota_next", "--")),
        "ota_install": html_escape(d.get("ota_install", "--")),
        "wifi_status": html_escape(d.get("wifi_status", "--")),
        "clock_status": html_escape(d.get("clock_status", "--")),

        "time_str": html_escape(d.get("time_str", "")),
        "start_str": html_escape(start_str),
        "uptime": html_escape(uptime),

        "temperature": html_escape(d.get("temperature", "--")),
        "temp_min": html_escape(d.get("temp_min", "--")),
        "temp_max": html_escape(d.get("temp_max", "--")),
        "temp_min_2h": html_escape(d.get("temp_min_2h", "--")),
        "temp_max_2h": html_escape(d.get("temp_max_2h", "--")),
        "start_delay": html_escape(d.get("start_delay", "--")),
        "history_count": html_escape(d.get("history_count", 0)),
        "comp_status": html_escape(d.get("comp_status", "--")),

        "voltage": html_escape(d.get("voltage", "--")),
        "current": html_escape(d.get("current", "--")),
        "power": html_escape(d.get("power", "--")),

        "comp_on_since": html_escape(d.get("comp_on_since", "--")),
        "comp_off_since": html_escape(d.get("comp_off_since", "--")),
        "comp_on_seconds_yesterday": html_escape(d.get("comp_on_seconds_yesterday", "--")),
        "last_fault": html_escape(d.get("last_fault", "--")),
        "ram_low": html_escape(d.get("ram_low", "--")),
        "gc_free_kb": html_escape(d.get("gc_free_kb") if d.get("gc_free_kb") is not None else "--"),
        "gc_before": html_escape(d.get("gc_before", "--")),
        "gc_after": html_escape(d.get("gc_after", "--")),
        "gc_freed": html_escape(d.get("gc_freed", "--")),
        "gc_us": html_escape(d.get("gc_us", "--")),
        "gc_peak_us": html_escape(d.get("gc_peak_us", "--")),
        "gc_count": html_escape(d.get("gc_count", "--")),
        "gc_reason": html_escape(d.get("gc_reason", "--")),
        "comp_on_seconds_today": html_escape(d.get("comp_on_seconds_today", "--")),
        "comp_on_hours": html_escape(d.get("comp_on_hours", "--")),

        "charge_ah": html_escape(d.get("charge_ah", "--")),
        "energy_wh": html_escape(d.get("energy_wh", "--")),
        "avg_current_a": html_escape(d.get("avg_current_a", "--")),
        "avg_power_w": html_escape(d.get("avg_power_w", "--")),
        "elapsed_h": html_escape(d.get("elapsed_h", "--")),

        "daily_ah": html_escape(d.get("daily_ah", "--")),
        "daily_wh": html_escape(d.get("daily_wh", "--")),

        "yesterday_date": html_escape(d.get("yesterday_date", "--")),
        "yesterday_ah": html_escape(d.get("yesterday_ah", "--")),
        "yesterday_wh": html_escape(d.get("yesterday_wh", "--")),

        "mem_free_kb": html_escape(d.get("mem_free_kb", "--")),
        "mem_used_kb": html_escape(d.get("mem_used_kb", "--")),
        "flash_free_kb": html_escape(d.get("flash_free_kb", "--")),
        "flash_used_kb": html_escape(d.get("flash_used_kb", "--")),

        "tasks_rows": tasks_rows,
        "files_items": files_items_html,
    }


_HTML_HEAD_AND_BODY_1 = """\
<!DOCTYPE html>
<html lang="sv">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{web_name}</title>
<meta http-equiv="Cache-Control" content="no-store, no-cache, must-revalidate, max-age=0" />
<meta http-equiv="Pragma" content="no-cache" />
<meta http-equiv="Expires" content="0" />
<style>
    body {{ font-family: sans-serif; padding: 0; margin: 0; background:#f0f0f0; }}
    h1, h2 {{ color: #333; }}

    .page {{
        max-width: {web_bredd}px;
        width: 100%;
        margin: 0;
        padding: 12px;
        box-sizing: border-box;
    }}

    table {{
        background:#fff;
        border:1px solid #ccc;
        border-collapse:collapse;
        width: 100%;
        margin-bottom:20px;
        box-sizing: border-box;
    }}
    th {{ background:#eee; text-align:left; }}
    td, th {{ border:1px solid #ccc; padding:4px 8px; text-align:left; vertical-align:middle; }}
    td.label {{ font-weight:bold; width: 140px; white-space: nowrap; }}

    #task-table {{ table-layout: fixed; }}
    #task-table th, #task-table td {{
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
    }}

    .button {{
        display:inline-block; padding:10px 20px; margin:5px;
        background:#007aff; color:#fff; border-radius:6px; font-weight:bold;
        border:none; cursor:pointer;
    }}


    .file-box, .admin-box {{
        padding:15px; background:#fff; border:1px solid #ccc;
        border-radius:6px;
        width: 100%;
        box-sizing: border-box;
        display:block;
    }}
    .file-box {{ margin: 0 0 20px 0; }}
    .admin-box {{ clear: both; margin-top: 20px; }}

    .password-input {{ padding:6px 8px; margin-top:4px; width:100%; box-sizing:border-box; }}
    .js-status {{ font-size: 12px; color:#555; margin: 8px 0 16px 0; }}

    .file-box ul {{ padding-left: 18px; margin: 0; }}
    .file-box li {{ margin: 6px 0; }}
    .file-box a.dl {{ color: #666; font-size: 0.9em; text-decoration: none; }}

    .modal {{ display:none; position:fixed; z-index:999; left:0; top:0; width:100%; height:100%;
             background: rgba(0,0,0,0.55); }}

    .modal-content {{
        background:#fff;
        margin:10vh 0 0 0;
        padding:16px;
        width: 100%;
        max-width: {web_bredd}px;
        border-radius:10px;
        box-shadow:0 10px 30px rgba(0,0,0,0.35);
        box-sizing: border-box;
    }}
    .row {{ display:flex; justify-content:space-between; gap:10px; align-items:center; }}
    pre {{
        white-space: pre-wrap;
        word-break: break-word;
        background:#f6f6f6;
        padding:12px;
        border-radius:8px;
        max-height: 60vh;
        overflow:auto;
        width:100%;
        box-sizing:border-box;
    }}
    .file-close-btn {{ padding:8px 12px; border-radius:8px; border:1px solid #ccc; background:#fafafa; }}
</style>
</head>
<body>
<div class="page">
    <h1>{web_name}</h1>

    <div class="js-status" id="js_status" role="status" hidden></div>

    <h2>Displaydata</h2>
    <table id="display-table">
        <tbody>
            <tr><td class="label">Tid</td><td class="value" id="time_str">{time_str}</td></tr>
            <tr><td class="label">Startad</td><td class="value" id="start_time">{start_str}</td></tr>
            <tr><td class="label">Upptid</td><td class="value" id="uptime">{uptime}</td></tr>

            <tr><td class="label">Temperatur</td><td class="value" id="temperature">{temperature} °C</td></tr>
            <tr><td class="label">Min (Styr)</td><td class="value" id="temp_min">{temp_min} °C</td></tr>
            <tr><td class="label">Max (Styr)</td><td class="value" id="temp_max">{temp_max} °C</td></tr>
            <tr><td class="label">Min ({history_time})</td><td class="value" id="temp_min_2h">{temp_min_2h} °C</td></tr>
            <tr><td class="label">Max ({history_time})</td><td class="value" id="temp_max_2h">{temp_max_2h} °C</td></tr>
            <tr><td class="label">Startspärr kvar</td><td class="value" id="start_delay">{start_delay}</td></tr>
            <tr><td class="label">Sparade temperaturprov</td><td class="value" id="history_count">{history_count}</td></tr>
            <tr><td class="label">Kompressor</td><td class="value" id="comp_status">{comp_status}</td></tr>

            <tr><td class="label">Kompressor på</td><td class="value" id="comp_on_since">{comp_on_since}</td></tr>
            <tr><td class="label">Kompressor av</td><td class="value" id="comp_off_since">{comp_off_since}</td></tr>
            <tr><td class="label">Senaste styrfel</td><td class="value" id="last_fault">{last_fault}</td></tr>
            <tr><td class="label">Kompressortid igår</td><td class="value" id="comp_on_seconds_yesterday">{comp_on_seconds_yesterday} s</td></tr>
            <tr><td class="label">Kompressortid idag (h)</td><td class="value" id="comp_on_hours">{comp_on_hours}</td></tr>

            <tr><td class="label">Spänning</td><td class="value" id="voltage">{voltage} V</td></tr>
            <tr><td class="label">Ström</td><td class="value" id="current">{current} A</td></tr>
            <tr><td class="label">Effekt</td><td class="value" id="power">{power} W</td></tr>

            <tr><td class="label">Total Ström</td><td class="value" id="charge_ah">{charge_ah} Ah</td></tr>
            <tr><td class="label">Total Effekt</td><td class="value" id="energy_wh">{energy_wh} Wh</td></tr>
            <tr><td class="label">Snitt Ström</td><td class="value" id="avg_current_a">{avg_current_a} A</td></tr>
            <tr><td class="label">Snitt Effekt</td><td class="value" id="avg_power_w">{avg_power_w} W</td></tr>
            <tr><td class="label">Under timmar</td><td class="value" id="elapsed_h">{elapsed_h} h</td></tr>

            <tr><td class="label">Dygn Ström</td><td class="value" id="daily_ah">{daily_ah} Ah</td></tr>
            <tr><td class="label">Dygn Effekt</td><td class="value" id="daily_wh">{daily_wh} Wh</td></tr>

            <tr><td class="label">Igår Datum</td><td class="value" id="yesterday_date">{yesterday_date}</td></tr>
            <tr><td class="label">Igår Ström</td><td class="value" id="yesterday_ah">{yesterday_ah} Ah</td></tr>
            <tr><td class="label">Igår Effekt</td><td class="value" id="yesterday_wh">{yesterday_wh} Wh</td></tr>

        </tbody>
    </table>
    <h2>Tasks</h2>
    <table id="task-table">
        <colgroup>
            <col style="width:44%" />
            <col style="width:16%" />
            <col style="width:20%" />
            <col style="width:20%" />
        </colgroup>
        <thead><tr><th>Namn</th><th>Status</th><th>Hälsa (ms)</th><th>Upptid (dagar)</th></tr></thead>
        <tbody id="task-tbody">
"""

_HTML_BODY_2 = """\
        </tbody>
    </table>

    <div class="file-box">
        <h2>Daglig statistik</h2>
        <label for="delete_password">Lösenord för radering</label>
        <input type="password" class="password-input" id="delete_password" autocomplete="current-password" />
        <ul>__FILES_ITEMS__</ul>
    </div>

    <div id="modal" class="modal" onclick="hideModal()">
      <div class="modal-content" onclick="event.stopPropagation()">
        <div class="row">
          <h2 id="file_title" style="margin:0;font-size:1.1rem;"></h2>
          <div>
            <a id="downloadLink" href="#" style="margin-right:10px;">Ladda ner</a>
            <button class="file-close-btn" onclick="hideModal()">Stäng</button>
          </div>
        </div>
        <pre id="file_content">(laddar...)</pre>
      </div>
    </div>

"""

_HTML_METRICS = """\
    <h2>Minne och Minnesstädning</h2>
    <table><tbody>
            <tr><td class="label">Ledigt RAM nu / efter senaste GC</td><td class="value" id="mem">{mem_free_kb} KiB / {gc_free_kb} KiB</td></tr>
            <tr><td class="label">Använt RAM nu</td><td class="value" id="ram_used">{mem_used_kb} KiB</td></tr>
            <tr><td class="label">Lägsta uppmätta lediga RAM</td><td class="value" id="ram_low">{ram_low} byte</td></tr>
            <tr><td class="label">Ledigt före GC</td><td class="value" id="gc_before">{gc_before} byte</td></tr>
            <tr><td class="label">Ledigt efter GC</td><td class="value" id="gc_after">{gc_after} byte</td></tr>
            <tr><td class="label">Frigjort vid senaste GC</td><td class="value" id="gc_freed">{gc_freed} byte</td></tr>
            <tr><td class="label">Senaste GC</td><td class="value" id="gc_us">{gc_us} µs</td></tr>
            <tr><td class="label">Längsta GC</td><td class="value" id="gc_peak_us">{gc_peak_us} µs</td></tr>
            <tr><td class="label">Manuella GC-körningar</td><td class="value" id="gc_count">{gc_count}</td></tr>
            <tr><td class="label">Senaste anledning</td><td class="value" id="gc_reason">{gc_reason}</td></tr>
            <tr><td class="label">Lagring (Flash) ledigt/använt</td><td class="value" id="flash">{flash_free_kb} KB / {flash_used_kb} KB</td></tr>
        </tbody>
    </table>

    <h2>System och uppdatering</h2>
    <table><tbody>
        <tr><td class="label">Appversion</td><td class="value" id="version">{version}</td></tr>
        <tr><td class="label">Kör från slot</td><td class="value" id="slot">{slot}</td></tr>
        <tr><td class="label">Reserv</td><td class="value" id="reserve">{reserve}</td></tr>
        <tr><td class="label">Startstatus</td><td class="value" id="boot_status">{boot_status}</td></tr>
        <tr><td class="label">OTA</td><td class="value" id="ota_status">{ota_status}</td></tr>
        <tr><td class="label">Senaste OTA-kontroll</td><td class="value" id="ota_last">{ota_last}</td></tr>
        <tr><td class="label">Senast verifierad version på GitHub</td><td class="value" id="ota_remote">{ota_remote}</td></tr>
        <tr><td class="label">Nästa automatiska kontroll</td><td class="value" id="ota_next">{ota_next}</td></tr>
        <tr><td class="label">Senast bekräftad installation sedan start</td><td class="value" id="ota_install">{ota_install}</td></tr>
        <tr><td class="label">WiFi</td><td class="value" id="wifi_status">{wifi_status}</td></tr>
        <tr><td class="label">Klocka</td><td class="value" id="clock_status">{clock_status}</td></tr>
    </tbody></table>
"""

_HTML_ADMIN = """\
    <div class="admin-box">
        <h2>Administration</h2>
        <p><a class="button" href="/settings">Inställningar</a></p>
    </div>

    <script>
    (function () {
      function byId(id) { return document.getElementById(id); }

      function valOrDash(v) {
        return (v === undefined || v === null) ? "--" : v;
      }

      function setText(id, v, suffix) {
        var el = byId(id);
        if (!el) return;
        v = valOrDash(v);
        el.textContent = suffix ? (v + suffix) : v;
      }

      var delayEnd = 0, lastSample = 0;
      function renderDelay() {
        var now = Date.now();
        if (!lastSample) return;
        var left = Math.max(0, Math.ceil((delayEnd - now) / 1000));
        setText("start_delay", now - lastSample > 12000 ? "--" : left ?
          ("0" + Math.floor(left / 60)).slice(-2) + ":" + ("0" + left % 60).slice(-2) : "Ingen");
      }
      setInterval(renderDelay, 1000);

      function setJsStatus(txt) {
        var el = byId("js_status");
        if (el) {
          el.textContent = txt;
          el.hidden = !txt;
        }
      }

      window.onerror = function (msg, url, line, col, err) {
        setJsStatus("JS-fel: " + msg + " (" + line + ":" + col + ")");
        return false;
      };

      function httpGetJson(url, cb) {
        var xhr = new XMLHttpRequest();
        xhr.open("GET", url, true);
        xhr.timeout = 6000;

        xhr.onreadystatechange = function () {
          if (xhr.readyState !== 4) return;

          if (xhr.status !== 200) {
            cb(null, "HTTP " + xhr.status);
            return;
          }

          try {
            cb(JSON.parse(xhr.responseText), null);
          } catch (e) {
            cb(null, "JSON parse error");
          }
        };

        xhr.onerror = function () { cb(null, "XHR onerror"); };
        xhr.ontimeout = function () { cb(null, "XHR timeout"); };

        xhr.send(null);
      }

      function updateDisplay(done) {
        httpGetJson("/display.json?ts=" + (new Date().getTime()), function (j, err) {
          if (err || !j) { done(err || "no data"); return; }
          var d = j.display || {};

          setText("start_time", j.start_time);
          setText("uptime", j.uptime);

          setText("time_str", d.time_str);
          setText("version", d.version);
          setText("slot", d.slot);
          setText("reserve", d.reserve);
          setText("boot_status", d.boot_status);
          setText("ota_status", d.ota_status);
          setText("ota_last", d.ota_last);
          setText("ota_remote", d.ota_remote);
          setText("ota_next", d.ota_next);
          setText("ota_install", d.ota_install);
          setText("wifi_status", d.wifi_status);
          setText("clock_status", d.clock_status);

          setText("temperature", d.temperature, " °C");
          setText("temp_min", d.temp_min, " °C");
          setText("temp_max", d.temp_max, " °C");
          setText("temp_min_2h", d.temp_min_2h, " °C");
          setText("temp_max_2h", d.temp_max_2h, " °C");
          setText("comp_status", d.comp_status);
          lastSample = Date.now();
          delayEnd = lastSample + d.delay_seconds * 1000;
          renderDelay();
          setText("history_count", d.history_count);

          setText("comp_on_since", d.comp_on_since);
          setText("comp_off_since", d.comp_off_since);
          setText("comp_on_seconds_yesterday", d.comp_on_seconds_yesterday, " s");
          setText("last_fault", d.last_fault, "");
          setText("ram_low", d.ram_low, " byte");
          setText("gc_before", d.gc_before, " byte");
          setText("gc_after", d.gc_after, " byte");
          setText("gc_freed", d.gc_freed, " byte");
          setText("gc_us", d.gc_us, " µs");
          setText("gc_peak_us", d.gc_peak_us, " µs");
          setText("gc_count", d.gc_count, "");
          setText("gc_reason", d.gc_reason, "");
          setText("comp_on_hours", d.comp_on_hours);

          setText("voltage", d.voltage, " V");
          setText("current", d.current, " A");
          setText("power", d.power, " W");

          setText("charge_ah", d.charge_ah, " Ah");
          setText("energy_wh", d.energy_wh, " Wh");
          setText("avg_current_a", d.avg_current_a, " A");
          setText("avg_power_w", d.avg_power_w, " W");
          setText("elapsed_h", d.elapsed_h, " h");

          setText("daily_ah", d.daily_ah, " Ah");
          setText("daily_wh", d.daily_wh, " Wh");

          setText("yesterday_date", d.yesterday_date);
          setText("yesterday_ah", d.yesterday_ah, " Ah");
          setText("yesterday_wh", d.yesterday_wh, " Wh");

          var memEl = byId("mem");
          if (memEl) {
            var free = valOrDash(d.mem_free_kb);
            memEl.textContent = free + " KiB / " + valOrDash(d.gc_free_kb) + " KiB";
            setText("ram_used", d.mem_used_kb, " KiB");
          }

          var flashEl = byId("flash");
          if (flashEl) {
            var ffree = valOrDash(d.flash_free_kb);
            var fused = valOrDash(d.flash_used_kb);
            flashEl.textContent = ffree + " KB / " + fused + " KB";
          }

          done(null);
        });
      }

      function updateTasks(done) {
        httpGetJson("/tasks.json?ts=" + (new Date().getTime()), function (j, err) {
          if (err || !j) { done(err || "no data"); return; }

          var tasks = j.tasks || [];
          var tbody = byId("task-tbody");
          if (!tbody) { done("missing task-tbody"); return; }

          if (!tasks.length) {
            tbody.innerHTML = "<tr><td colspan='4'>Inga tasks</td></tr>";
            done(null);
            return;
          }

          var html = "";
          for (var i = 0; i < tasks.length; i++) {
            var t = tasks[i] || {};
            var name = (t.name === undefined || t.name === null) ? "" : t.name;
            var status = (t.status === undefined || t.status === null) ? "" : t.status;
            var stale = (t.stale_ms === undefined || t.stale_ms === null) ? "" : t.stale_ms;
            var up = (t.Upptid === undefined || t.Upptid === null) ? "" : t.Upptid;

            html += "<tr>"
                 +  "<td>" + name + "</td>"
                 +  "<td>" + status + "</td>"
                 +  "<td>" + stale + "</td>"
                 +  "<td>" + up + "</td>"
                 + "</tr>";
          }
          tbody.innerHTML = html;
          done(null);
        });
      }

      let displayError = false, tasksError = false;
      function showErrors() {
        const section = displayError && tasksError ? "Displaydata och Tasks" :
                        displayError ? "Displaydata" : tasksError ? "Tasks" : "";
        setJsStatus(section ? "Kunde inte uppdatera " + section + ". Försöker igen." : "");
      }

      function tick() {
        updateDisplay(function (e) {
          displayError = !!e;
          showErrors();
        });
        updateTasks(function (e) {
          tasksError = !!e;
          showErrors();
        });
      }

      window.deleteFile = async function(name) {
        const input = byId("delete_password");
        const pwd = input.value;
        if (!pwd) {
          input.focus();
          alert("Fyll i lösenordet under Daglig statistik.");
          return;
        }
        if (!confirm("Radera filen '" + name + "'?")) return;
        input.value = "";
        try {
          const r = await fetch("/delete", {
            method: "POST",
            body: new URLSearchParams({ name: name, pwd: pwd })
          });
          const t = await r.text();
          if (!r.ok) throw new Error(t || ("HTTP " + r.status));

          alert("Raderad: " + name);
          location.reload();
        } catch(e) {
          alert("Fel: " + e);
        }
      };

      window.openFile = async function(name) {
        byId('file_title').textContent = name;
        byId('file_content').textContent = '(laddar...)';
        byId('downloadLink').href = '/download?name=' + encodeURIComponent(name);
        byId('modal').style.display = 'block';

        try {
          const r = await fetch('/file?name=' + encodeURIComponent(name));
          if(!r.ok) throw new Error('HTTP ' + r.status);
          byId('file_content').textContent = await r.text();
        } catch(e) {
          byId('file_content').textContent = 'Fel: ' + e;
        }
      };

      window.hideModal = function() {
        byId('modal').style.display = 'none';
      };

      tick();
      setInterval(tick, 5000);
    })();
    </script>

</div>
</body>
</html>
"""


async def send_status_html(writer):
    memory_stats.collect('Webbsida')
    v = _build_status_values()

    await _send_headers(writer, status_line="200 OK", content_type="text/html; charset=utf-8",
                        extra_headers=None, content_length=None)

    await _awrite(writer, _HTML_HEAD_AND_BODY_1.format(**v))
    await _awrite(writer, v["tasks_rows"])
    await _awrite(writer, _HTML_BODY_2.replace("__FILES_ITEMS__", v["files_items"]))

    await _awrite(writer, _HTML_METRICS.format(**v))
    await _awrite(writer, _HTML_ADMIN)
    await writer.drain()


# -------------------------
# Routing / server
# -------------------------

def parse_path_and_query(request_line_str):
    try:
        parts = request_line_str.split()
        if len(parts) < 2:
            return "/", {}
        full_path = parts[1]
        if "?" not in full_path:
            return full_path, {}
        path, qs = full_path.split("?", 1)
        params = {}
        for pair in qs.split("&"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                params[k] = url_decode(v)
            else:
                params[pair] = ""
        return path, params
    except:
        return "/", {}


async def handle_client(reader, writer, ota_callback=None):
    try:
        request_line = await reader.readline()
        if not request_line:
            await writer.aclose()
            return

        request_str = request_line.decode("utf-8").strip()
        path, params = parse_path_and_query(request_str)
        length = 0

        while True:
            header = await reader.readline()
            if not header or header == b"\r\n":
                break

            if header.lower().startswith(b"content-length:"):
                length = int(header.split(b":", 1)[1].strip())
        if path in ("/delete", "/ota", "/reboot", "/log/delete"):
            if not request_str.startswith("POST ") or not 0 < length <= 512:
                await _send_text(writer, "POST required", status_line="400 Bad Request")
                await writer.aclose()
                return
            body = (await reader.readexactly(length)).decode()
            _, params = parse_path_and_query("POST /?" + body + " HTTP/1.1")
            pwd = params.get("pwd", "")
        if path in ("/log/view", "/log/download", "/log/delete"):
            import log_web
            from preferences import nonce
            await log_web.route(writer,path,params,request_str.split()[0],nonce)
        elif path == "/settings":
            from preferences import page
            await page(reader, writer, request_str, length)
        elif path == "/status.json":
            body = get_status_json_body_bytes()
            await _send_bytes(writer, body, content_type="application/json; charset=utf-8")

        elif path == "/display.json":
            body = get_display_json_body_bytes()
            await _send_bytes(writer, body, content_type="application/json; charset=utf-8")

        elif path == "/tasks.json":
            body = get_tasks_json_body_bytes()
            await _send_bytes(writer, body, content_type="application/json; charset=utf-8")

        elif path == "/file":
            name = params.get("name", "")
            try:
                full = safe_join_data(name)
                await _send_file_stream(writer, full, "text/plain; charset=utf-8", status_line="200 OK")
            except Exception as e:
                msg = ("Kunde inte läsa fil: %s\n%s" % (name, e)).encode("utf-8")
                await _send_bytes(writer, msg, status_line="404 Not Found", content_type="text/plain; charset=utf-8")

        elif path == "/download":
            name = params.get("name", "")
            try:
                full = safe_join_data(name)
                extra = ['Content-Disposition: attachment; filename="%s"' % name]
                await _send_file_stream(writer, full, "application/octet-stream", status_line="200 OK", extra_headers=extra)
            except Exception as e:
                msg = ("Kunde inte ladda ner: %s\n%s" % (name, e)).encode("utf-8")
                await _send_bytes(writer, msg, status_line="404 Not Found", content_type="text/plain; charset=utf-8")

        elif path == "/delete":
            if not secret.WEB_PASSWORD or pwd != secret.WEB_PASSWORD:
                await _send_text(writer, "Fel lösenord", status_line="403 Forbidden",
                                 content_type="text/plain; charset=utf-8")
                await writer.aclose()
                return

            name = params.get("name", "")
            try:
                delete_data_file(name)
                await _send_text(writer, "OK", status_line="200 OK", content_type="text/plain; charset=utf-8")
            except Exception as e:
                await _send_text(writer, "Kunde inte radera: %s\n%s" % (name, e),
                                 status_line="404 Not Found", content_type="text/plain; charset=utf-8")

        elif path == "/ota":
            if not secret.WEB_PASSWORD or pwd != secret.WEB_PASSWORD:
                status_line, body, ctype = _http_error_body(403, "<h1>Fel lösenord</h1><p>OTA avbruten.</p>")
                await _send_bytes(writer, body, status_line=status_line, content_type=ctype)
                await writer.aclose()
                return

            await _send_text(writer, "OTA köad tills kompressorn är avstängd.", content_type="text/plain; charset=utf-8")
            await writer.aclose()
            task_handler.requested = True
            task_handler.status = "Köad"
            return

        elif path == "/reboot":
            if not secret.WEB_PASSWORD or pwd != secret.WEB_PASSWORD:
                status_line, body, ctype = _http_error_body(403, "<h1>Fel lösenord</h1><p>Omstart avbruten.</p>")
                await _send_bytes(writer, body, status_line=status_line, content_type=ctype)
                await writer.aclose()
                return

            await _send_text(writer, "Startar om...", content_type="text/plain; charset=utf-8")
            await writer.aclose()
            # Let the network stack deliver the response before reset.
            await asyncio.sleep(0.35)
            await task_handler.graceful_restart()
            return

        else:
            await send_status_html(writer)

        await writer.aclose()

    except Exception as e:
        print("Fel i hantering av klient:", e)
        try:
            await writer.aclose()
        except:
            pass


async def start_web_server(ota_callback=None, host="0.0.0.0", port=80):
    try:
        os.mkdir(DATA_DIR)
    except OSError:
        pass

    print("🌐 Startar asynkron webbserver på {}:{}".format(host, port))
    await asyncio.start_server(lambda r, w: handle_client(r, w, ota_callback), host, port)

    while True:
        task_handler.feed_health("web")
        await asyncio.sleep(5)
