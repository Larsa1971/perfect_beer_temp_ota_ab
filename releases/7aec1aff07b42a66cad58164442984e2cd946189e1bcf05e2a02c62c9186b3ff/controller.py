"""Hardware and user interface, loaded only during selftest."""
from picographics import PicoGraphics, DISPLAY_PICO_DISPLAY_2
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
display = PicoGraphics(display=DISPLAY_PICO_DISPLAY_2, rotate=0)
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
last_energy_ts = time.ticks_ms()

# === Dygnsförbrukning ===
daily_Ah = 0.0
daily_Wh = 0.0
current_day_key = None           # (YYYY,MM,DD) i svensk tid

DAILY_HISTORY_DAYS = 7
daily_history = []               # {"day": (Y,M,D), "Ah": x, "Wh": y}


def roll_daily_if_needed(day_key):
    global current_day_key, daily_Ah, daily_Wh
    global comp_on_seconds_today, comp_on_seconds_yesterday, comp_on_hours
    if current_day_key is None or current_day_key == day_key:
        current_day_key = day_key
        return
    day, ah, wh = current_day_key, daily_Ah, daily_Wh
    seconds = comp_on_seconds_today
    daily_history.append({"day": day, "Ah": ah, "Wh": wh})
    if len(daily_history) > DAILY_HISTORY_DAYS:
        daily_history.pop(0)
    current_day_key = day_key
    comp_on_seconds_yesterday = seconds
    comp_on_seconds_today = 0
    comp_on_hours = daily_Ah = daily_Wh = 0.0
    try:
        memory_stats.collect('Dygnslogg')
        date_prefix = "%04d-%02d-%02d" % day
        with open(f"/data/{date_prefix}_{ah:.2f}Ah_{ah / 24.0:.2f}A.txt", "w") as f:
            f.write(f"{date_prefix}\nFörbrukat {ah} Ah\nFörbrukat {wh} Wh\n")
            f.write(f"Snitt {ah / 24.0} A\nSnitt {wh / 24.0} W\n")
            f.write(f"Kompressor {seconds} sekunder\n")
            f.write(f"Kompressor {seconds / 3600:.3f} timmar\n")
            f.write(f"Kompressor {seconds / 86400 * 100:.1f} %\n")
    except OSError as exc:
        print('Dygnslogg:', repr(exc))
        eventlog.event('Skrivfel i dygnsstatistik')
        DISPLAY_DATA['log_error'] = 'Skrivfel'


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
    global daily_Ah, daily_Wh


    now = time.ticks_ms()
    dt = time.ticks_diff(now, last_energy_ts) / 1000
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
    ina_error = False
    global alarm_visible, compressor_high_mode
    global trigger_pin_12, trigger_pin_13, trigger_pin_14, trigger_pin_15, backlight_pin_20
    global temperature_c, temp_24h_min, temp_24h_max, led_red, led_green, led_blue, DISPLAY_DATA
    global charge_Ah, energy_Wh, daily_Ah, daily_Wh
    global comp_off_since, comp_on_since, comp_on_seconds_today, comp_on_seconds_yesterday, comp_on_hours

    display.set_font("bitmap8")

    min_th = 0
    max_th = 0
    comp_str = "Okänd"
    voltage = 0
    current = 0
    power = 0
    mem_free = 0
    mem_alloc = 0
    time_str = ""

    local_ver = "v" + task_handler.version + " / Slot " + task_handler.system.get("slot","?")
    shown_revision = -1
    last_second = last_delay = last_free = last_gc = None
    last_temp = last_min = last_max = None
    min_label = config.MAX_TIME + " Min: --°C"
    max_label = config.MAX_TIME + " Max: --°C"
    last_day = None
    y_date, y_Ah, y_Wh = get_yesterday_values()
    elapsed_h = avg_A = avg_W = 0.0
    data = DISPLAY_DATA

    while True:
        if shown_revision != settings.revision:
            shown_revision = settings.revision
            limits = ("Styr Min: %.2f°C Max: %.2f°C" % (config.LOW_TEMP_MIN, config.LOW_TEMP_MAX),
                      "Styr Min: %.2f°C Max: %.2f°C" % (config.HIGH_TEMP_MIN, config.HIGH_TEMP_MAX))
            alarm_str = "LARM TEMP OVER : %s°C" % config.HIGH_TEMP_ALARM
        if trigger_pin_14.value() == 0 and backlight_pin_20.value() == 1:
            backlight_pin_20.value(0)
            await asyncio.sleep(0.5)
        elif trigger_pin_14.value() == 0 and backlight_pin_20.value() == 0:
            backlight_pin_20.value(1)
            await asyncio.sleep(0.5)

        display.set_pen(BLACK)
        display.clear()

        # Tid
        second = time.time() if time_handler.start_time_s else 0
        if last_second != second:
            time_str = time_handler.timestamp()
            last_second = second
        display.set_pen(WHITE)
        x = (320 - display.measure_text(time_str, scale=3)) // 2
        display.text(time_str, x, 1, scale=3)

        remaining = drive.remaining_seconds()
        if remaining != last_delay:
            delay = "%02d:%02d" % (remaining // 60, remaining % 60) if remaining else "Ingen"
            delay_label = "Startspärr " + delay
            last_delay = remaining
        if temperature_c is not None:
            min_th = config.HIGH_TEMP_MIN if compressor_high_mode else config.LOW_TEMP_MIN
            max_th = config.HIGH_TEMP_MAX if compressor_high_mode else config.LOW_TEMP_MAX

            if temperature_c <= min_th:
                temp_pen = LIGHTBLUE
            elif temperature_c >= max_th:
                temp_pen = RED
            else:
                temp_pen = GREEN

            if temperature_c != last_temp:
                temp_str = "Temp: %.2f°C" % temperature_c
                last_temp = temperature_c
            x = (320 - display.measure_text(temp_str, scale=3)) // 2
            display.set_pen(temp_pen)
            display.text(temp_str, x, 30, scale=3)

            # Kompressorstatus
            comp_str = (
                "Komp: High" if compressor_high_mode and COMPRESSOR_HIGH.value() == 1 else
                "Komp: Off!!" if compressor_high_mode else
                "Komp: Low" if COMPRESSOR_LOW.value() == 1 else
                "Komp: Off"
            )
            x = (320 - display.measure_text(comp_str, scale=3)) // 2

            if comp_str == "Komp: High":
                display.set_pen(BLUE)
                led_red.duty_u16(20000)
                led_green.duty_u16(65535)
                led_blue.duty_u16(65535)
            elif comp_str == "Komp: Low":
                display.set_pen(LIGHTBLUE)
                led_red.duty_u16(65535)
                led_green.duty_u16(65535)
                led_blue.duty_u16(20000)
            elif comp_str == "Komp: Off":
                display.set_pen(LIGHTGREEN)
                led_red.duty_u16(65535)
                led_green.duty_u16(65535)
                led_blue.duty_u16(65535)

            if remaining:
                label = delay_label
                x = (320 - display.measure_text(label, scale=2)) // 2
                display.text(label, x, 60, scale=2)
            else:
                display.text(comp_str, x, 60, scale=3)

            if trigger_pin_15.value() == 1 and trigger_pin_13.value() == 1:  # Visa vanliga infon

                if comp_off_since != None:
                    komp_tid_str = f"AV: {comp_off_since}"
                    x = (320 - display.measure_text(komp_tid_str, scale=2)) // 2
                    display.set_pen(WHITE)
                    display.text(komp_tid_str, x, 90, scale=2)
                else:
                    komp_tid_str = "Väntar på tid" if not comp_on_since else f"PÅ: {comp_on_since}"
                    x = (320 - display.measure_text(komp_tid_str, scale=2)) // 2
                    display.set_pen(WHITE)
                    display.text(komp_tid_str, x, 90, scale=2)

                if last_min != temp_24h_min:
                    min_label = "%s Min: %.2f°C" % (config.MAX_TIME, temp_24h_min)
                    last_min = temp_24h_min
                if last_max != temp_24h_max:
                    max_label = "%s Max: %.2f°C" % (config.MAX_TIME, temp_24h_max)
                    last_max = temp_24h_max
                centered(limits[1 if compressor_high_mode else 0], 110)
                centered(min_label, 130)
                centered(max_label, 150)

            if trigger_pin_13.value() == 0:  # Visa status1 i stället
                energy_text = f"Tot Ah:{charge_Ah:.3f} Wh:{energy_Wh:.2f}"
                x = (320 - display.measure_text(energy_text, scale=2)) // 2
                display.set_pen(WHITE)
                display.text(energy_text, x, 90, scale=2)

                energy_text2 = f"Snitt A:{avg_A:.2f} W:{avg_W:.1f}"
                x = (320 - display.measure_text(energy_text2, scale=2)) // 2
                display.set_pen(WHITE)
                display.text(energy_text2, x, 110, scale=2)

                daily_text = f"Dygn Ah:{daily_Ah:.3f} Wh:{daily_Wh:.2f}"
                x = (320 - display.measure_text(daily_text, scale=2)) // 2
                display.set_pen(WHITE)
                display.text(daily_text, x, 130, scale=2)

                if y_date is None:
                    y_text = "Igår: --"
                else:
                    y_text = f"{y_date} Ah:{y_Ah:.3f} Wh:{y_Wh:.2f}"
                x = (320 - display.measure_text(y_text, scale=2)) // 2
                display.set_pen(WHITE)
                display.text(y_text, x, 150, scale=2)

            if trigger_pin_15.value() == 0:  # Visa status2 i stället
                uptime_str = time_handler.get_uptime() + " " + wlan.ifconfig()[0]
                x = (320 - display.measure_text(uptime_str, scale=2)) // 2
                display.set_pen(WHITE)
                display.text(uptime_str, x, 90, scale=2)

                tasks_str = f"{task_handler.running_tasks()} körs, omstart {task_handler.restarted_nr}"
                x = (320 - display.measure_text(tasks_str, scale=2)) // 2
                display.set_pen(WHITE)
                display.text(tasks_str, x, 110, scale=2)

                x = (320 - display.measure_text(local_ver, scale=2)) // 2
                display.set_pen(WHITE)
                display.text(local_ver, x, 130, scale=2)

                github_ver = "OTA: " + task_handler.status[:24]
                x = (320 - display.measure_text(github_ver, scale=2)) // 2
                display.set_pen(WHITE)
                display.text(github_ver, x, 150, scale=2)

            # Larm
            if temperature_c >= config.HIGH_TEMP_ALARM and alarm_visible:
                x = (320 - display.measure_text(alarm_str, scale=2)) // 2
                display.set_pen(RED)
                display.text(alarm_str, x, 174, scale=2)

        else:
            comp_str = fault_status
            display.set_pen(RED)
            display.text(comp_str, 16, 80, scale=2)

        _update_comp_tracking(drive.mode)
        # INA260 + Energi/Ah/Wh + Dygn + Igår
        try:
            voltage = read_voltage()
            current = read_current()
            power = read_power()
            if ina_error:
                eventlog.event('INA260 fungerar igen')
                ina_error = False
            task_handler.feed_health("energy")

            elapsed_h, avg_A, avg_W = update_energy_accumulators(current, power)
            if last_day != current_day_key:
                y_date, y_Ah, y_Wh = get_yesterday_values()
                last_day = current_day_key

            ina_text = f"V:{voltage:.2f}V I:{current:.2f}A P:{power:.2f}W"
        except Exception as e:
            task_handler.HEALTH.pop("energy", None)
            if not ina_error:
                eventlog.event('INA260 läsfel')
                ina_error = True
            print("INA260-fel:", e)
            ina_text = "INA260 error"

        x = (320 - display.measure_text(ina_text, scale=2)) // 2
        display.set_pen(WHITE)
        display.text(ina_text, x, 200, scale=2)

        # Minnesinfo
        mem_free = memory_stats.sample()
        mem_alloc = gc.mem_alloc()
        free_kib = mem_free // 1024
        gc_count = memory_stats.stats['gc_count']
        if last_free != free_kib or last_gc != gc_count:
            mem_text = memory_stats.display_label(free_kib)
            last_free, last_gc = free_kib, gc_count
        x = (320 - display.measure_text(mem_text, scale=2)) // 2
        display.text(mem_text, x, 225, scale=2)

        # Knapparna
        display.set_pen(WHITE)
        display.text("Kyla", 0, 55, scale=2)
        display.text("Lyse", 280, 55, scale=2)
        display.text("Stat1", 0, 182, scale=2)
        display.text("Stat2", 270, 182, scale=2)

        display.update()
        alarm_visible = not alarm_visible

        # No await during the snapshot, so web readers see a complete frame.
        data["temperature"] = temperature_c
        data["last_fault"] = last_fault
        data["temp_min"] = min_th
        data["temp_max"] = max_th
        data["temp_min_2h"] = temp_24h_min
        data["temp_max_2h"] = temp_24h_max
        data["comp_status"] = comp_str
        data["delay_seconds"] = remaining
        data["start_delay"] = delay
        data["history_count"] = temp_history.count
        data["comp_off_since"] = comp_off_since
        data["comp_on_since"] = comp_on_since
        data["comp_on_seconds_today"] = comp_on_seconds_today
        data["comp_on_seconds_yesterday"] = comp_on_seconds_yesterday
        data["comp_on_hours"] = comp_on_hours
        data["voltage"] = voltage
        data["current"] = current
        data["power"] = power
        data["charge_ah"] = charge_Ah
        data["energy_wh"] = energy_Wh
        data["avg_current_a"] = avg_A
        data["avg_power_w"] = avg_W
        data["elapsed_h"] = elapsed_h
        data["daily_ah"] = daily_Ah
        data["daily_wh"] = daily_Wh
        data["yesterday_ah"] = y_Ah
        data["yesterday_wh"] = y_Wh
        data["yesterday_date"] = y_date
        data["mem_free_kb"] = free_kib
        data["mem_used_kb"] = mem_alloc // 1024
        data["time_str"] = time_str
        data["gc_free_kb"] = memory_stats.last_free_kib()

        task_handler.feed_health("display")
        await asyncio.sleep(0.2)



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
