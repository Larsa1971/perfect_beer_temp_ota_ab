#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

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
