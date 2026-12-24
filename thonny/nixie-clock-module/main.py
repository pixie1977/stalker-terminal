import machine
import neopixel
import sys
import time
import select

# --- 1. НАСТРОЙКА ПИНОВ ЛАМП И КЛЮЧЕЙ ---
sclk = machine.Pin(6)
mosi = machine.Pin(7)
spi = machine.SPI(0, baudrate=500000, polarity=0, phase=0, sck=sclk, mosi=mosi)

latch = machine.Pin(8, machine.Pin.OUT, value=1)
neon_colon = machine.Pin(9, machine.Pin.OUT, value=0)
lamp4_en = machine.Pin(2, machine.Pin.OUT, value=0)  # Разрешение 4-й лампы (20 пин STM8)

# --- 2. НАСТРОЙКА АДРЕСНОЙ ПОДСВЕТКИ (WS2812B НА GP10) ---
NUM_LEDS = 8  # Укажи общее количество диодов в твоей ленте
np = neopixel.NeoPixel(machine.Pin(10), NUM_LEDS)

# --- 3. НАСТРОЙКА ШИНЫ I2C0 ДЛЯ DS3231 (GP0 = SDA, GP1 = SCL) ---
i2c = machine.I2C(0, sda=machine.Pin(0), scl=machine.Pin(1), freq=100000)
RTC_ADDR = 0x68

TOTAL_BYTES = 5
MAP_LAMP_1 = [14, 15, 0, 1, 2, 3, 4, 5, 6, 7]  # Десятки часов (левая)
MAP_LAMP_2 = [20, 21, 22, 23, 8, 9, 10, 11, 12, 13]  # Единицы часов
MAP_LAMP_3 = [26, 27, 28, 29, 30, 31, 16, 17, 18, 19]  # Десятки минут
MAP_LAMP_4 = [32, 33, 34, 35, 36, 37, 38, 39, 24, 25]  # Единицы минут (правая)

# --- 4. ФУНКЦИИ УПРАВЛЕНИЯ ПОДСВЕТКОЙ ---
PRESETS = {
    "OFF": (0, 0, 0),
    "GREEN": (0, 255, 30),  # Радиоактивный зелёный
    "AMBER": (255, 90, 0),  # Тёплый ламповый янтарь
    "RED": (255, 0, 0),  # Тревога / выброс
    "BLUE": (0, 80, 255),  # Холодный синий
    "WHITE": (200, 200, 200),
}


def parse_color(color_str):
    """Разбирает строку цвета (пресет, #RRGGBB или R,G,B) в кортеж (r, g, b)"""
    color_str = color_str.strip()
    if color_str in PRESETS:
        return PRESETS[color_str]
    if color_str.startswith("#") and len(color_str) == 7:
        return (
            int(color_str[1:3], 16),
            int(color_str[3:5], 16),
            int(color_str[5:7], 16),
        )
    parts = [int(x) for x in color_str.split(",")]
    if len(parts) == 3:
        return tuple(max(0, min(255, v)) for v in parts)
    return None


def set_all_leds(r, g, b):
    np.fill((r, g, b))
    np.write()


def handle_setlight(arg):
    """
    Поддерживает форматы:
    - setlight:R,G,B | #RRGGBB | PRESET (вся лента)
    - setlight:INDEX:COLOR (один диод, например setlight:2:255,0,0)
    - setlight:START-END:COLOR (слайс включительно, например setlight:0-3:0,255,30)
    """
    if ":" in arg:
        target, color_part = arg.split(":", 1)
        rgb = parse_color(color_part)
        if not rgb:
            return "ERR:BAD_COLOR"

        # Слайс вида START-END (включительно)
        if "-" in target:
            start_s, end_s = target.split("-", 1)
            start = max(0, int(start_s))
            end = min(NUM_LEDS - 1, int(end_s))
            if start <= end:
                for i in range(start, end + 1):
                    np[i] = rgb
                np.write()
                return f"OK:LIGHT_{start}-{end}:{rgb[0]},{rgb[1]},{rgb[2]}"
            return "ERR:BAD_RANGE"

        # Одиночный диод вида INDEX
        idx = int(target)
        if 0 <= idx < NUM_LEDS:
            np[idx] = rgb
            np.write()
            return f"OK:LIGHT_{idx}:{rgb[0]},{rgb[1]},{rgb[2]}"
        return "ERR:BAD_INDEX"

    # Вся лента целиком
    rgb = parse_color(arg)
    if rgb:
        set_all_leds(*rgb)
        return f"OK:LIGHT_ALL:{rgb[0]},{rgb[1]},{rgb[2]}"

    return "ERR:BAD_LIGHT_FORMAT"


# --- 5. ФУНКЦИИ РАБОТЫ С DS3231 ---
def bcd2dec(bcd):
    return (bcd >> 4) * 10 + (bcd & 0x0F)


def dec2bcd(dec):
    return ((dec // 10) << 4) | (dec % 10)


def rtc_read_time():
    try:
        data = i2c.readfrom_mem(RTC_ADDR, 0x00, 3)
        sec = bcd2dec(data[0] & 0x7F)
        minute = bcd2dec(data[1])
        hour = bcd2dec(data[2] & 0x3F)
        return hour, minute, sec
    except Exception as e:
        print("RTC Read Error:", e)
        return None


def rtc_write_time(hour, minute, sec=0):
    try:
        buf = bytearray([dec2bcd(sec), dec2bcd(minute), dec2bcd(hour)])
        i2c.writeto_mem(RTC_ADDR, 0x00, buf)
        return True
    except Exception as e:
        print("RTC Write Error:", e)
        return False


def rtc_read_temp():
    try:
        data = i2c.readfrom_mem(RTC_ADDR, 0x11, 2)
        return data[0] + (data[1] >> 6) * 0.25
    except Exception:
        return None


# --- 6. УПРАВЛЕНИЕ ИНДИКАЦИЕЙ ---
def display_digits(d1, d2, d3, d4):
    lamp4_en.value(0)
    bits = (MAP_LAMP_1[d1], MAP_LAMP_2[d2], MAP_LAMP_3[d3], MAP_LAMP_4[d4])
    buffer = bytearray(TOTAL_BYTES)
    for b in bits:
        buffer[b // 8] |= (1 << (b % 8))

    latch.value(0)
    spi.write(buffer)
    time.sleep_us(20)
    latch.value(1)


def display_time(hours, minutes):
    display_digits(hours // 10, hours % 10, minutes // 10, minutes % 10)


def clear_display():
    latch.value(0)
    spi.write(bytearray(TOTAL_BYTES))
    time.sleep_us(20)
    latch.value(1)
    neon_colon.value(0)
    lamp4_en.value(1)
    set_all_leds(0, 0, 0)


# --- 7. ЗАПУСК И ОСНОВНОЙ ЦИКЛ ---
select_poll = select.poll()
select_poll.register(sys.stdin, select.POLLIN)

print("=== NIXIE TERMINAL + DS3231 + NEOPIXEL ONLINE ===")
set_all_leds(0, 80, 15)

current = rtc_read_time()
if current:
    last_h, last_m, s = current
    print(f"Loaded from DS3231: {last_h:02d}:{last_m:02d}:{s:02d}")
else:
    last_h, last_m = 12, 34

display_time(last_h, last_m)
last_poll_ms = time.ticks_ms()
auto_blink = True

temp_display_active = False
temp_display_deadline = 0
TEMP_TIMEOUT_MS = 10000

try:
    while True:
        now = time.ticks_ms()

        if select_poll.poll(5):
            line_in = sys.stdin.readline().strip()
            cmd_upper = line_in.upper()
            try:
                if cmd_upper.startswith("SETTIME:"):
                    t_str = cmd_upper.split(":")[1]
                    if len(t_str) in (4, 6) and t_str.isdigit():
                        h = int(t_str[0:2])
                        m = int(t_str[2:4])
                        s = int(t_str[4:6]) if len(t_str) == 6 else 0
                        if 0 <= h <= 23 and 0 <= m <= 59 and 0 <= s <= 59:
                            if rtc_write_time(h, m, s):
                                last_h, last_m = h, m
                                temp_display_active = False
                                display_time(last_h, last_m)
                                print(f"OK:RTC_SET:{h:02d}:{m:02d}:{s:02d}")

                elif cmd_upper.startswith("LAMP:"):
                    d_str = cmd_upper.split(":")[1]
                    if len(d_str) == 4 and d_str.isdigit():
                        display_digits(int(d_str[0]), int(d_str[1]), int(d_str[2]), int(d_str[3]))
                        temp_display_active = True
                        temp_display_deadline = time.ticks_add(now, TEMP_TIMEOUT_MS)
                        print(f"OK:TEMP_LAMP:{d_str}")

                elif cmd_upper.startswith("SETLIGHT:"):
                    arg = cmd_upper.split(":", 1)[1].strip()
                    print(handle_setlight(arg))

                elif cmd_upper == "GET":
                    t = rtc_read_time()
                    temp = rtc_read_temp()
                    mode = "TEMP_LAMP" if temp_display_active else "RTC_CLOCK"
                    if t:
                        print(f"RTC_TIME:{t[0]:02d}:{t[1]:02d}:{t[2]:02d}|MODE:{mode}|TEMP:{temp}C")

                elif cmd_upper.startswith("DOT:"):
                    val = cmd_upper.split(":")[1]
                    if val == "AUTO":
                        auto_blink = True
                    elif val in ("0", "1"):
                        auto_blink = False
                        neon_colon.value(int(val))

                elif cmd_upper == "SHUTDOWN":
                    temp_display_active = False
                    clear_display()
                    print("OK:SHUTDOWN")
            except Exception as e:
                print("ERR:", e)

        if temp_display_active and time.ticks_diff(now, temp_display_deadline) >= 0:
            temp_display_active = False
            t = rtc_read_time()
            if t:
                last_h, last_m, _ = t
            display_time(last_h, last_m)

        if time.ticks_diff(now, last_poll_ms) >= 250:
            last_poll_ms = now
            t = rtc_read_time()
            if t:
                h, m, s = t
                if auto_blink:
                    neon_colon.value(1 if (s % 2 == 0) else 0)
                if not temp_display_active and (h != last_h or m != last_m):
                    last_h, last_m = h, m
                    display_time(last_h, last_m)

except KeyboardInterrupt:
    clear_display()
    print("Nixie tubes off.")

