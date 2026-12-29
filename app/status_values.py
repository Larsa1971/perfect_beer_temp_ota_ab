#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import app_config as cfg

def _hours(seconds):
    return "%.3f" % (seconds / 3600) if isinstance(seconds, (int, float)) else "--"


def values(web):
    html_escape = web.html_escape
    uptime = web.get_uptime()
    start_str = web.get_start_time_str()

    d = web.get_display_with_space()
    tasks = web.get_tasks_status()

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

    files = web.list_data_files()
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
        files_items_html = "<li>(Inga filer i %s)</li>" % html_escape(web.DATA_DIR)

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
        "comp_on_hours_yesterday": _hours(d.get("comp_on_seconds_yesterday")),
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
        "comp_on_hours": _hours(d.get("comp_on_seconds_today")),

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
