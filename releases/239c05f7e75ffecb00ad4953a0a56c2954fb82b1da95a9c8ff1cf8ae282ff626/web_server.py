#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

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

from web_response import (html_escape, _awrite, _send_headers, _send_bytes,
                          _send_text, _send_file_stream, _http_error_body)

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
    import web_server
    import status_values
    return status_values.values(web_server)

async def send_status_html(writer):
    memory_stats.collect('Webbsida')
    from status_head import _HTML_HEAD_AND_BODY_1
    from status_tables import _HTML_BODY_2, _HTML_METRICS
    from status_script import _HTML_ADMIN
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
