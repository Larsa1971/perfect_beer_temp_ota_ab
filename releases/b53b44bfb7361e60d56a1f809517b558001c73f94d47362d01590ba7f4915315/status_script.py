#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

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

      function hours(seconds) {
        return typeof seconds === "number" ? (seconds / 3600).toFixed(3) : "--";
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
          setText("comp_on_hours_yesterday", hours(d.comp_on_seconds_yesterday));
          setText("last_fault", d.last_fault, "");
          setText("ram_low", d.ram_low, " byte");
          setText("gc_before", d.gc_before, " byte");
          setText("gc_after", d.gc_after, " byte");
          setText("gc_freed", d.gc_freed, " byte");
          setText("gc_us", d.gc_us, " µs");
          setText("gc_peak_us", d.gc_peak_us, " µs");
          setText("gc_count", d.gc_count, "");
          setText("gc_reason", d.gc_reason, "");
          setText("comp_on_hours", hours(d.comp_on_seconds_today));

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
