#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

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
            <tr><td class="label">Kompressortid igår (h)</td><td class="value" id="comp_on_hours_yesterday">{comp_on_hours_yesterday}</td></tr>
            <tr><td class="label">Kompressortid idag (h)</td><td class="value" id="comp_on_hours">{comp_on_hours}</td></tr>

            <tr><td class="label">Spänning</td><td class="value" id="voltage">{voltage} V</td></tr>
            <tr><td class="label">Ström</td><td class="value" id="current">{current} A</td></tr>
            <tr><td class="label">Effekt</td><td class="value" id="power">{power} W</td></tr>

            <tr><td class="label">Total strömförbrukning</td><td class="value" id="charge_ah">{charge_ah} Ah</td></tr>
            <tr><td class="label">Total energiförbrukning</td><td class="value" id="energy_wh">{energy_wh} Wh</td></tr>
            <tr><td class="label">Snitt Ström</td><td class="value" id="avg_current_a">{avg_current_a} A</td></tr>
            <tr><td class="label">Snitt Effekt</td><td class="value" id="avg_power_w">{avg_power_w} W</td></tr>
            <tr><td class="label">Under timmar</td><td class="value" id="elapsed_h">{elapsed_h} h</td></tr>

            <tr><td class="label">Dagens strömförbrukning</td><td class="value" id="daily_ah">{daily_ah} Ah</td></tr>
            <tr><td class="label">Dagens energiförbrukning</td><td class="value" id="daily_wh">{daily_wh} Wh</td></tr>

            <tr><td class="label">Igår Datum</td><td class="value" id="yesterday_date">{yesterday_date}</td></tr>
            <tr><td class="label">Gårdagens strömförbrukning</td><td class="value" id="yesterday_ah">{yesterday_ah} Ah</td></tr>
            <tr><td class="label">Gårdagens energiförbrukning</td><td class="value" id="yesterday_wh">{yesterday_wh} Wh</td></tr>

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
