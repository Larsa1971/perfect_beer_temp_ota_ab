#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Hardware and user interface, loaded only during selftest."""
from display_hw import display
import uasyncio as asyncio
import gc
import memory_stats
import eventlog
import time
from wifi_manager import wlan
from machine import Pin, I2C, PWM
import onewire, ds18x20
import task_handler
import time_handler
from compressor import Drive
from history import History

# inställningar
import app_config as config
import config_hw


import settings


# === Display setup ===
WHITE = display.create_pen(255, 255, 255)
BLACK = display.create_pen(0, 0, 0)
RED = display.create_pen(255, 0, 0)
GREEN = display.create_pen(0, 255, 0)
BLUE = display.create_pen(0, 0, 255)
LIGHTBLUE = display.create_pen(173, 216, 230)
LIGHTGREEN = display.create_pen(144, 238, 144)

# === DS18B20 sensor på GPIO 28 ===
ONEWIRE = Pin(config_hw.ONEWIRE_PIN)
ds_sensor = ds18x20.DS18X20(onewire.OneWire(ONEWIRE))
roms = ds_sensor.scan()
temperature_c = None
gc.collect()
temp_history = History(config.MAXLEN)
temp_24h_min = None
temp_24h_max = None

# === GPIO-styrningar ===
COMPRESSOR_LOW = Pin(config_hw.COMPRESSOR_LOW_PIN, Pin.OUT, value=0)
COMPRESSOR_HIGH = Pin(config_hw.COMPRESSOR_HIGH_PIN, Pin.OUT, value=0)
drive = Drive(COMPRESSOR_LOW, COMPRESSOR_HIGH, time)

backlight_pin_20 = Pin(config_hw.BACKLIGHT_PIN, Pin.OUT)  # Tända och släcka skärmen
backlight_pin_20.value(1)

led_red = PWM(Pin(config_hw.LED_RED_PIN))
led_red.freq(1000)
led_red.duty_u16(65535)
led_green = PWM(Pin(config_hw.LED_GREEN_PIN))
led_green.freq(1000)
led_green.duty_u16(65535)
led_blue = PWM(Pin(config_hw.LED_BLUE_PIN))
led_blue.freq(1000)
led_blue.duty_u16(65535)

trigger_pin_12 = Pin(config_hw.BUTTON_A_PIN, Pin.IN, Pin.PULL_UP)  # Pull-up, triggas vid låg (0)
trigger_pin_13 = Pin(config_hw.BUTTON_B_PIN, Pin.IN, Pin.PULL_UP)
trigger_pin_14 = Pin(config_hw.BUTTON_X_PIN, Pin.IN, Pin.PULL_UP)
trigger_pin_15 = Pin(config_hw.BUTTON_Y_PIN, Pin.IN, Pin.PULL_UP)

compressor_high_mode = False  # True om COMPRESSOR_HIGH används för HIGH-styrning, annars False (LOW-styrning på COMPRESSOR_LOW)
alarm_visible = True

# ---------------------------------------------------------
# Kompressor-tidsräkning (NYTT)
# ---------------------------------------------------------
# 1) tid (epoch-sekunder) när kompressorn senast gick OFF
comp_off_since = None
# 2) tid (epoch-sekunder) när kompressorn senast gick ON (LOW eller HIGH)
comp_on_since = None
# 3) antal sekunder kompressorn varit ON (LOW/HIGH) idag (nollas vid nytt dygn)
comp_on_seconds_today = 0
comp_on_seconds_yesterday = 0
comp_on_hours = 0

# Interna hjälpare för ackumulering & dygnsbyte
_comp_last_state = None     # "OFF" / "LOW" / "HIGH"
_comp_last_ts = None        # epoch-sekunder
def _update_comp_tracking(mode):
    """Single day boundary for energy and compressor runtime, in Swedish time."""
    global _comp_last_ts, _comp_last_state, comp_off_since, comp_on_since
    global comp_on_seconds_today, comp_on_hours
    if not time_handler.start_time_s:
        return
    now = time.time()
    if now == _comp_last_ts and mode == _comp_last_state:
        return
    local = time_handler.get_swedish_time_tuple(now)
    day = local[:3]
    if current_day_key is None and restore_power is not None:
        restore_power(day)
    dt = 0 if _comp_last_ts is None else now - _comp_last_ts
    running = _comp_last_state in ('LOW', 'HIGH')
    elapsed = dt if running and 0 < dt < 30 else 0
    if day != current_day_key:
        # Split an interval spanning midnight instead of losing its last seconds.
        after = min(elapsed, local[3]*3600 + local[4]*60 + local[5])
        comp_on_seconds_today += elapsed - after
        roll_daily_if_needed(day)
        elapsed = after
    comp_on_seconds_today += elapsed
    comp_on_hours = comp_on_seconds_today / 3600
    if _comp_last_state is None or running != (mode != 'OFF'):
        stamp = time_handler.timestamp(now)
        comp_off_since = stamp if mode == 'OFF' else None
        comp_on_since = stamp if mode != 'OFF' else None
    _comp_last_ts, _comp_last_state = now, mode


DISPLAY_DATA = {
    "temperature": None,
    "temp_min": None,
    "temp_max": None,
    "temp_min_2h": None,
    "temp_max_2h": None,
    "comp_status": "Okänd",
    "last_fault": "Inget",

    # NYTT: kompressor-tider
    "comp_off_since": None,
    "comp_on_since": None,
    "comp_on_seconds_today": 0,
    "comp_on_seconds_yesterday": 0,
    "comp_on_hours": 0,

    "voltage": None,
    "current": None,
    "power": None,

    # Total
    "charge_ah": 0,
    "energy_wh": 0,
    "avg_current_a": 0,
    "avg_power_w": 0,
    "elapsed_h": 0,

    # Dygn / igår
    "daily_ah": 0,
    "daily_wh": 0,
    "yesterday_ah": 0,
    "yesterday_wh": 0,
    "yesterday_date": None,

    "mem_free_kb": 0,
    "mem_used_kb": 0,
    "time_str": "",
}

# === INA260 setup (I2C på GP26/GP27) ===
i2c = I2C(config_hw.I2C_BUS, scl=Pin(config_hw.I2C_SCL_PIN), sda=Pin(config_hw.I2C_SDA_PIN), freq=config_hw.I2C_FREQ)
INA260_ADDR = config_hw.INA260_ADDR

def read_ina260_register(reg):
    data = i2c.readfrom_mem(INA260_ADDR, reg, 2)
    return (data[0] << 8) | data[1]

def read_voltage():
    raw = read_ina260_register(0x02)
    return raw * 1.25 / 1000.0

def read_current():
    raw = read_ina260_register(0x01)
    # INA260 register 01h is signed, in units of 1.25 mA.
    if raw & 0x8000:
        raw -= 0x10000
    return raw * 1.25 / 1000.0

def read_power():
    raw = read_ina260_register(0x03)
    return raw * 10 / 1000.0


# === Energi / laddning (robust långtid) ===
energy_Wh = 0.0
charge_Ah = 0.0

energy_seconds = 0               # total tid i sekunder
last_energy_ts = None

# === Dygnsförbrukning ===
daily_ms = 0
daily_Ah = 0.0
daily_Wh = 0.0
power_notice = None
restore_power = None
current_day_key = None           # (YYYY,MM,DD) i svensk tid

DAILY_HISTORY_DAYS = 7
daily_history = []               # {"day": (Y,M,D), "Ah": x, "Wh": y}


def roll_daily_if_needed(day_key):
    global current_day_key, daily_Ah, daily_Wh, daily_ms, last_energy_ts
    global comp_on_seconds_today, comp_on_seconds_yesterday, comp_on_hours
    if current_day_key != day_key:
        last_energy_ts = None  # No sample interval spanning two dates.
    if current_day_key is None or current_day_key == day_key:
        current_day_key = day_key
        return
    day, ah, wh = current_day_key, daily_Ah, daily_Wh
    measured = daily_ms
    daily_ms = 0
    seconds = comp_on_seconds_today
    daily_history.append({"day": day, "Ah": ah, "Wh": wh, "ms": measured})
    if len(daily_history) > DAILY_HISTORY_DAYS:
        daily_history.pop(0)
    current_day_key = day_key
    comp_on_seconds_yesterday = seconds
    comp_on_seconds_today = 0
    comp_on_hours = daily_Ah = daily_Wh = 0.0
    try:
        memory_stats.collect('Dygnslogg')
        date_prefix = "%04d-%02d-%02d" % day
        hours = measured / 3600000
        mean_a = f"{ah / hours:.3f}" if measured else "--"
        mean_w = f"{wh / hours:.3f}" if measured else "--"
        with open(f"/data/{date_prefix}_{ah:.2f}Ah_{mean_a}A.txt", "w") as f:
            f.write(f"{date_prefix}\nDagens energiförbrukning {wh} Wh\nDagens strömförbrukning {ah} Ah\n")
            f.write(f"Mättid {measured} ms ({hours:.4f} h)\n")
            f.write(f"Snitt {mean_a} A\nSnitt {mean_w} W\n")
            f.write(f"Kompressor {seconds} sekunder\n")
            f.write(f"Kompressor {seconds / 3600:.3f} timmar\n")
            f.write(f"Kompressor {seconds / 86400 * 100:.1f} %\n")
    except OSError as exc:
        print('Dygnslogg:', repr(exc))
        eventlog.event('Skrivfel i dygnsstatistik')
        DISPLAY_DATA['log_error'] = 'Skrivfel'
        return False
    return True


def get_yesterday_values():
    """Returnerar (date_str, Ah, Wh) för senaste sparade dygn, annars (None, 0, 0)."""
    if not daily_history:
        return None, 0.0, 0.0
    d = daily_history[-1]
    y, m, day = d["day"]
    return f"{y:04d}-{m:02d}-{day:02d}", d["Ah"], d["Wh"]


def update_energy_accumulators(current_A, power_W):
    """
    Robust långtid:
    - Tid i sekunder (int)
    - Ah och Wh integreras korrekt
    - Dygnsförbrukning (svensk dag) uppdateras
    """
    global charge_Ah, energy_Wh, energy_seconds, last_energy_ts
    global daily_Ah, daily_Wh, daily_ms


    now = time.ticks_ms()
    ms = time.ticks_diff(now, last_energy_ts) if last_energy_ts is not None else 0
    dt = ms / 1000
    last_energy_ts = now

    # Skydd mot tids-hopp (t.ex. NTP sync) och konstiga dt
    if dt <= 0 or dt > 10:
        elapsed_h = energy_seconds / 3600.0 if energy_seconds > 0 else 0.0
        avg_A = charge_Ah / elapsed_h if elapsed_h > 0 else 0.0
        avg_W = energy_Wh  / elapsed_h if elapsed_h > 0 else 0.0
        return elapsed_h, avg_A, avg_W

    energy_seconds += dt

    add_Ah = current_A * (dt / 3600.0)
    add_Wh = power_W   * (dt / 3600.0)

    charge_Ah += add_Ah
    energy_Wh  += add_Wh

    if time_handler.start_time_s:
        daily_ms += ms
        daily_Ah += add_Ah
        daily_Wh += add_Wh

    elapsed_h = energy_seconds / 3600.0
    avg_A = charge_Ah / elapsed_h if elapsed_h > 0 else 0.0
    avg_W = energy_Wh  / elapsed_h if elapsed_h > 0 else 0.0

    return elapsed_h, avg_A, avg_W


async def update_temp_history(current_temp):
    global temp_history, temp_24h_min, temp_24h_max, led_green

    temp_24h_min, temp_24h_max = temp_history.append(current_temp)
    if config.MAX_BLINK and temp_history.count == config.MAXLEN:
        led_green.duty_u16(20000)


# === Display-uppdatering ===
def centered(label, y):
    x = (320 - display.measure_text(label, scale=2)) // 2
    display.text(label, x, y, scale=2)


async def update_display():
    import screen
    await screen.update_display()

fault_status = 'Väntar på givare'
last_fault = 'Inget'

def sensor_fault(reason=None):
    global temperature_c, compressor_high_mode, fault_status, last_fault
    drive.stop()
    temperature_c = None
    compressor_high_mode = False
    if reason:
        eventlog.change('sensor',reason,reason)
        fault_status = last_fault = reason
    DISPLAY_DATA['temperature'] = None
    DISPLAY_DATA['comp_status'] = fault_status
    DISPLAY_DATA['last_fault'] = last_fault
    task_handler.HEALTH.pop('temperature', None)

async def read_temperature():
    global temperature_c, compressor_high_mode, roms
    # Keep the original sensor identity after a disconnect.
    sensor = roms[0] if roms else None
    try:
        while True:
            try:
                reading = True
                if sensor is None:
                    roms = ds_sensor.scan()
                    if not roms:
                        raise OSError('DS18B20 missing')
                    sensor = roms[0]
                ds_sensor.convert_temp()
                await asyncio.sleep_ms(750)
                value = ds_sensor.read_temp(sensor)
                if value is None or value == 85 or not -55 <= value <= 125:
                    raise ValueError('invalid DS18B20 sample')
                reading = False
                if eventlog.states.get('sensor'):
                    eventlog.change('sensor',False,'Temperaturmätning återställd')
                temperature_c = value
                mode = drive.update(value, trigger_pin_12.value() == 0)
                compressor_high_mode = mode == 'HIGH'
                await update_temp_history(value)
                task_handler.feed_health('temperature')
            except Exception as exc:
                if isinstance(exc, MemoryError):
                    sensor_fault('Minnesfel - OFF')
                    memory_stats.collect('Minnesfel')
                elif reading and (isinstance(exc, (OSError, ValueError)) or 'CRC' in str(exc)):
                    sensor_fault('Givarfel - OFF')
                else:
                    sensor_fault('Programfel - OFF')
                print('Temp-fel:', repr(exc))
            _update_comp_tracking(drive.mode)
            await asyncio.sleep_ms(config.SAMPLE_MS - 750)
    finally:
        sensor_fault()
