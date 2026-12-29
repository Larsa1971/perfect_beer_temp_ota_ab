#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import controller as c

async def update_display():
    ina_error = False

    c.display.set_font("bitmap8")

    min_th = 0
    max_th = 0
    comp_str = "Okänd"
    voltage = 0
    current = 0
    power = 0
    mem_free = 0
    mem_alloc = 0
    time_str = ""

    local_ver = "v" + c.task_handler.version + " / Slot " + c.task_handler.system.get("slot","?")
    shown_revision = -1
    last_second = last_delay = last_free = last_gc = None
    last_temp = last_min = last_max = None
    min_label = c.config.MAX_TIME + " Min: --°C"
    max_label = c.config.MAX_TIME + " Max: --°C"
    last_day = None
    y_date, y_Ah, y_Wh = c.get_yesterday_values()
    elapsed_h = avg_A = avg_W = 0.0
    data = c.DISPLAY_DATA

    while True:
        if shown_revision != c.settings.revision:
            shown_revision = c.settings.revision
            limits = ("Styr Min: %.2f°C Max: %.2f°C" % (c.config.LOW_TEMP_MIN, c.config.LOW_TEMP_MAX),
                      "Styr Min: %.2f°C Max: %.2f°C" % (c.config.HIGH_TEMP_MIN, c.config.HIGH_TEMP_MAX))
            alarm_str = "LARM TEMP OVER : %s°C" % c.config.HIGH_TEMP_ALARM
        if c.trigger_pin_14.value() == 0 and c.backlight_pin_20.value() == 1:
            c.backlight_pin_20.value(0)
            await c.asyncio.sleep(0.5)
        elif c.trigger_pin_14.value() == 0 and c.backlight_pin_20.value() == 0:
            c.backlight_pin_20.value(1)
            await c.asyncio.sleep(0.5)

        c.display.set_pen(c.BLACK)
        c.display.clear()

        # Tid
        second = c.time.time() if c.time_handler.start_time_s else 0
        if last_second != second:
            time_str = c.time_handler.timestamp()
            last_second = second
        c.display.set_pen(c.WHITE)
        x = (320 - c.display.measure_text(time_str, scale=3)) // 2
        c.display.text(time_str, x, 1, scale=3)

        remaining = c.drive.remaining_seconds()
        if remaining != last_delay:
            delay = "%02d:%02d" % (remaining // 60, remaining % 60) if remaining else "Ingen"
            delay_label = "Startspärr " + delay
            last_delay = remaining
        if c.temperature_c is not None:
            min_th = c.config.HIGH_TEMP_MIN if c.compressor_high_mode else c.config.LOW_TEMP_MIN
            max_th = c.config.HIGH_TEMP_MAX if c.compressor_high_mode else c.config.LOW_TEMP_MAX

            if c.temperature_c <= min_th:
                temp_pen = c.LIGHTBLUE
            elif c.temperature_c >= max_th:
                temp_pen = c.RED
            else:
                temp_pen = c.GREEN

            if c.temperature_c != last_temp:
                temp_str = "Temp: %.2f°C" % c.temperature_c
                last_temp = c.temperature_c
            x = (320 - c.display.measure_text(temp_str, scale=3)) // 2
            c.display.set_pen(temp_pen)
            c.display.text(temp_str, x, 30, scale=3)

            # Kompressorstatus
            comp_str = (
                "Komp: High" if c.compressor_high_mode and c.COMPRESSOR_HIGH.value() == 1 else
                "Komp: Off!!" if c.compressor_high_mode else
                "Komp: Low" if c.COMPRESSOR_LOW.value() == 1 else
                "Komp: Off"
            )
            x = (320 - c.display.measure_text(comp_str, scale=3)) // 2

            if comp_str == "Komp: High":
                c.display.set_pen(c.BLUE)
                c.led_red.duty_u16(20000)
                c.led_green.duty_u16(65535)
                c.led_blue.duty_u16(65535)
            elif comp_str == "Komp: Low":
                c.display.set_pen(c.LIGHTBLUE)
                c.led_red.duty_u16(65535)
                c.led_green.duty_u16(65535)
                c.led_blue.duty_u16(20000)
            elif comp_str == "Komp: Off":
                c.display.set_pen(c.LIGHTGREEN)
                c.led_red.duty_u16(65535)
                c.led_green.duty_u16(65535)
                c.led_blue.duty_u16(65535)

            if remaining:
                label = delay_label
                x = (320 - c.display.measure_text(label, scale=2)) // 2
                c.display.text(label, x, 60, scale=2)
            else:
                c.display.text(comp_str, x, 60, scale=3)

            if c.trigger_pin_15.value() == 1 and c.trigger_pin_13.value() == 1:  # Visa vanliga infon

                if c.comp_off_since != None:
                    komp_tid_str = f"AV: {c.comp_off_since}"
                    x = (320 - c.display.measure_text(komp_tid_str, scale=2)) // 2
                    c.display.set_pen(c.WHITE)
                    c.display.text(komp_tid_str, x, 90, scale=2)
                else:
                    komp_tid_str = "Väntar på tid" if not c.comp_on_since else f"PÅ: {c.comp_on_since}"
                    x = (320 - c.display.measure_text(komp_tid_str, scale=2)) // 2
                    c.display.set_pen(c.WHITE)
                    c.display.text(komp_tid_str, x, 90, scale=2)

                if last_min != c.temp_24h_min:
                    min_label = "%s Min: %.2f°C" % (c.config.MAX_TIME, c.temp_24h_min)
                    last_min = c.temp_24h_min
                if last_max != c.temp_24h_max:
                    max_label = "%s Max: %.2f°C" % (c.config.MAX_TIME, c.temp_24h_max)
                    last_max = c.temp_24h_max
                c.centered(limits[1 if c.compressor_high_mode else 0], 110)
                c.centered(min_label, 130)
                c.centered(max_label, 150)

            if c.trigger_pin_13.value() == 0:  # Visa status1 i stället
                energy_text = f"Tot Ah:{c.charge_Ah:.3f} Wh:{c.energy_Wh:.2f}"
                x = (320 - c.display.measure_text(energy_text, scale=2)) // 2
                c.display.set_pen(c.WHITE)
                c.display.text(energy_text, x, 90, scale=2)

                energy_text2 = f"Snitt A:{avg_A:.2f} W:{avg_W:.1f}"
                x = (320 - c.display.measure_text(energy_text2, scale=2)) // 2
                c.display.set_pen(c.WHITE)
                c.display.text(energy_text2, x, 110, scale=2)

                daily_text = f"Dygn Ah:{c.daily_Ah:.3f} Wh:{c.daily_Wh:.2f}"
                x = (320 - c.display.measure_text(daily_text, scale=2)) // 2
                c.display.set_pen(c.WHITE)
                c.display.text(daily_text, x, 130, scale=2)

                if y_date is None:
                    y_text = "Igår: --"
                else:
                    y_text = f"{y_date} Ah:{y_Ah:.3f} Wh:{y_Wh:.2f}"
                x = (320 - c.display.measure_text(y_text, scale=2)) // 2
                c.display.set_pen(c.WHITE)
                c.display.text(y_text, x, 150, scale=2)

            if c.trigger_pin_15.value() == 0:  # Visa status2 i stället
                uptime_str = c.time_handler.get_uptime() + " " + c.wlan.ifconfig()[0]
                x = (320 - c.display.measure_text(uptime_str, scale=2)) // 2
                c.display.set_pen(c.WHITE)
                c.display.text(uptime_str, x, 90, scale=2)

                tasks_str = f"{c.task_handler.running_tasks()} körs, omstart {c.task_handler.restarted_nr}"
                x = (320 - c.display.measure_text(tasks_str, scale=2)) // 2
                c.display.set_pen(c.WHITE)
                c.display.text(tasks_str, x, 110, scale=2)

                x = (320 - c.display.measure_text(local_ver, scale=2)) // 2
                c.display.set_pen(c.WHITE)
                c.display.text(local_ver, x, 130, scale=2)

                github_ver = "OTA: " + c.task_handler.status[:24]
                x = (320 - c.display.measure_text(github_ver, scale=2)) // 2
                c.display.set_pen(c.WHITE)
                c.display.text(github_ver, x, 150, scale=2)

            # Larm
            if c.temperature_c >= c.config.HIGH_TEMP_ALARM and c.alarm_visible:
                x = (320 - c.display.measure_text(alarm_str, scale=2)) // 2
                c.display.set_pen(c.RED)
                c.display.text(alarm_str, x, 174, scale=2)

        else:
            comp_str = c.fault_status
            c.display.set_pen(c.RED)
            c.display.text(comp_str, 16, 80, scale=2)

        c._update_comp_tracking(c.drive.mode)
        # INA260 + Energi/Ah/Wh + Dygn + Igår
        try:
            voltage = c.read_voltage()
            current = c.read_current()
            power = c.read_power()
            if ina_error:
                c.eventlog.event('INA260 fungerar igen')
                ina_error = False
            c.task_handler.feed_health("energy")

            elapsed_h, avg_A, avg_W = c.update_energy_accumulators(current, power)
            if last_day != c.current_day_key:
                y_date, y_Ah, y_Wh = c.get_yesterday_values()
                last_day = c.current_day_key

            ina_text = f"V:{voltage:.2f}V I:{current:.2f}A P:{power:.2f}W"
        except Exception as e:
            c.last_energy_ts = None
            c.task_handler.HEALTH.pop("energy", None)
            if not ina_error:
                c.eventlog.event('INA260 läsfel')
                ina_error = True
            print("INA260-fel:", e)
            ina_text = "INA260 error"

        x = (320 - c.display.measure_text(ina_text, scale=2)) // 2
        c.display.set_pen(c.WHITE)
        c.display.text(ina_text, x, 200, scale=2)

        # Minnesinfo
        mem_free = c.memory_stats.sample()
        mem_alloc = c.gc.mem_alloc()
        free_kib = mem_free // 1024
        gc_count = c.memory_stats.stats['gc_count']
        if last_free != free_kib or last_gc != gc_count:
            mem_text = c.memory_stats.display_label(free_kib)
            last_free, last_gc = free_kib, gc_count
        x = (320 - c.display.measure_text(mem_text, scale=2)) // 2
        c.display.text(mem_text, x, 225, scale=2)

        # Knapparna
        c.display.set_pen(c.WHITE)
        c.display.text("Kyla", 0, 55, scale=2)
        c.display.text("Lyse", 280, 55, scale=2)
        c.display.text("Stat1", 0, 182, scale=2)
        c.display.text("Stat2", 270, 182, scale=2)

        if c.power_notice:
            import powerdown
            powerdown.show(c, c.power_notice[0], c.power_notice[1], c.WHITE)
        else:
            c.display.update()
        c.alarm_visible = not c.alarm_visible

        # No await during the snapshot, so web readers see a complete frame.
        data["temperature"] = c.temperature_c
        data["last_fault"] = c.last_fault
        data["temp_min"] = min_th
        data["temp_max"] = max_th
        data["temp_min_2h"] = c.temp_24h_min
        data["temp_max_2h"] = c.temp_24h_max
        data["comp_status"] = comp_str
        data["delay_seconds"] = remaining
        data["start_delay"] = delay
        data["history_count"] = c.temp_history.count
        data["comp_off_since"] = c.comp_off_since
        data["comp_on_since"] = c.comp_on_since
        data["comp_on_seconds_today"] = c.comp_on_seconds_today
        data["comp_on_seconds_yesterday"] = c.comp_on_seconds_yesterday
        data["comp_on_hours"] = c.comp_on_hours
        data["voltage"] = voltage
        data["current"] = current
        data["power"] = power
        data["charge_ah"] = c.charge_Ah
        data["energy_wh"] = c.energy_Wh
        data["avg_current_a"] = avg_A
        data["avg_power_w"] = avg_W
        data["elapsed_h"] = elapsed_h
        data["daily_ms"] = c.daily_ms
        data["daily_ah"] = c.daily_Ah
        data["daily_wh"] = c.daily_Wh
        data["yesterday_ah"] = y_Ah
        data["yesterday_wh"] = y_Wh
        data["yesterday_date"] = y_date
        data["mem_free_kb"] = free_kib
        data["mem_used_kb"] = mem_alloc // 1024
        data["time_str"] = time_str
        data["gc_free_kb"] = c.memory_stats.last_free_kib()

        c.task_handler.feed_health("display")
        await c.asyncio.sleep(0.2)
