# main.py - Лабораторная 4, вариант 10 "Веб-управляемое окно безопасности"
#
# Что делает:
#   * HTTP-сервер на MicroPyServer (порт 80)
#   * /window/open  - открыть окно сервоприводом
#   * /window/close - закрыть окно
#   * /status       - данные датчиков в JSON
#   * DHT11         - температура и влажность
#   * HC-SR04       - если объект ближе 10 см, окно закрывается автоматически
#   * LED           - включён, когда окно открыто
#   * кнопка        - открыть окно вручную
#
# Схема подключения (NodeMCU / Wemos D1 mini, нумерация GPIO):
#   DHT11 DATA  -> D5  (GPIO14)
#   HC-SR04 TRIG-> D6  (GPIO12)
#   HC-SR04 ECHO-> D7  (GPIO13)  (через делитель 1к/2к, ECHO выдаёт 5 В!)
#   Servo       -> D1  (GPIO5)
#   LED         -> D2  (GPIO4)   + резистор 220-330 Ом
#   Кнопка      -> D3  (GPIO0)   второй вывод на GND

import machine
import dht
import time
import socket
import json

from micropyserver import MicroPyServer
from utils import send_response

# ------------------------- конфигурация -------------------------
PIN_DHT = 14       # D5
PIN_TRIG = 12      # D6
PIN_ECHO = 13      # D7
PIN_SERVO = 5      # D1
PIN_LED = 4        # D2
PIN_BUTTON = 0     # D3

ANGLE_CLOSED = 0
ANGLE_OPEN = 90

OBSTACLE_CM = 10      # ближе этого - окно закрывается автоматически
DHT_PERIOD_MS = 2500  # DHT11 нельзя опрашивать чаще ~1 раза в 2 секунды
DIST_PERIOD_MS = 300
SERVO_MOVE_MS = 400   # время хода створки

# ------------------------- железо -------------------------
dht_sensor = dht.DHT11(machine.Pin(PIN_DHT))
trig = machine.Pin(PIN_TRIG, machine.Pin.OUT)   # на ESP8266 у Pin нет аргумента value
trig.value(0)
echo = machine.Pin(PIN_ECHO, machine.Pin.IN)
button = machine.Pin(PIN_BUTTON, machine.Pin.IN, machine.Pin.PULL_UP)
led = machine.Pin(PIN_LED, machine.Pin.OUT)
servo = machine.PWM(machine.Pin(PIN_SERVO), freq=50)

state = {
    "open": False,
    "temperature": None,
    "humidity": None,
    "distance": None,
    "last_event": "boot",
    "auto_close": 0,
}


# ------------------------- сервопривод и индикация -------------------------
def set_servo(angle):
    """Угол 0..180 -> импульс 0.5..2.5 мс при частоте 50 Гц."""
    angle = max(0, min(180, angle))
    pulse_us = 500 + (2000 * angle) // 180
    try:
        servo.duty(pulse_us * 1023 // 20000)      # ESP8266: 10 бит
    except AttributeError:
        servo.duty_u16(pulse_us * 65535 // 20000)  # на будущее для ESP32


def set_leds():
    led.value(1 if state["open"] else 0)


def open_window(reason):
    if state["open"]:
        return
    # Не открывать при препятствии или неисправном датчике.
    distance = read_distance_cm()
    state["distance"] = None if distance is None else round(distance, 1)
    if distance is None or distance < OBSTACLE_CM:
        state["last_event"] = "open_blocked:" + reason
        return
    state["open"] = True
    state["last_event"] = "open:" + reason
    set_servo(ANGLE_OPEN)
    set_leds()
    print("Window OPEN (" + reason + ")")
    time.sleep_ms(SERVO_MOVE_MS)


def close_window(reason):
    if not state["open"]:
        return
    state["open"] = False
    state["last_event"] = "close:" + reason
    set_servo(ANGLE_CLOSED)
    set_leds()
    print("Window CLOSE (" + reason + ")")
    time.sleep_ms(SERVO_MOVE_MS)


# ------------------------- датчики -------------------------
def read_distance_cm():
    """HC-SR04: расстояние в см или None при ошибке."""
    trig.value(0)
    time.sleep_us(3)
    trig.value(1)
    time.sleep_us(10)
    trig.value(0)
    try:
        pulse = machine.time_pulse_us(echo, 1, 30000)
    except OSError:
        return None
    if pulse < 0:
        return None
    dist = pulse / 58.0
    if dist <= 0 or dist > 400:
        return None
    return dist


def read_dht():
    try:
        dht_sensor.measure()
        state["temperature"] = dht_sensor.temperature()
        state["humidity"] = dht_sensor.humidity()
    except OSError:
        state["temperature"] = None
        state["humidity"] = None


_last_dist = 0
_last_dht = 0
button_last = 1
button_time = 0
button_stable = 1


def tick():
    """Периодические задачи: кнопка, датчики, автоматика."""
    global button_last, button_time, button_stable, _last_dist, _last_dht
    now = time.ticks_ms()

    # кнопка: активный низкий уровень + антидребезг 50 мс
    val = button.value()
    if val != button_last:
        button_last = val
        button_time = now
    elif val != button_stable and time.ticks_diff(now, button_time) >= 50:
        button_stable = val
        if val == 0:
            open_window("button")

    # расстояние до препятствия
    if time.ticks_diff(now, _last_dist) >= DIST_PERIOD_MS:
        _last_dist = now
        dist = read_distance_cm()
        state["distance"] = None if dist is None else round(dist, 1)
        if state["open"] and (dist is None or dist < OBSTACLE_CM):
            state["auto_close"] += 1
            close_window("sensor_error" if dist is None else "obstacle")

    # DHT11
    if time.ticks_diff(now, _last_dht) >= DHT_PERIOD_MS:
        _last_dht = now
        read_dht()


# ------------------------- HTTP -------------------------
class PollingServer(MicroPyServer):
    """MicroPyServer с таймаутом accept: между запросами вызывается tick()."""

    def find_route(self, request):
        """Своя маршрутизация: штатная не понимает пути вида /window/open."""
        try:
            line = request.split("\r\n", 1)[0]
            parts = line.split()
            method, path = parts[0], parts[1].split("?")[0]
        except (IndexError, ValueError):
            return None
        for route in self._routes:
            if route["method"] == method and route["path"] == path:
                return route
        return None

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self._host, self._port))
        self._sock.listen(1)
        self._sock.settimeout(0.02)
        print("Server started on port", self._port)
        while True:
            try:
                self._connect, address = self._sock.accept()
            except OSError:
                tick()
                continue

            try:
                self._connect.settimeout(0.3)
                request = self.get_request()
                if len(request) == 0:
                    continue
                route = self.find_route(request)
                if route:
                    route["handler"](request)
                else:
                    self._route_not_found(request)
            except Exception as error:
                print("Request error:", error)
            finally:
                try:
                    self._connect.close()
                except Exception:
                    pass
                self._connect = None

            tick()


server = PollingServer()


def page():
    if state["open"]:
        window_state = "ОТКРЫТО"
        color = "#1a7f37"
    else:
        window_state = "ЗАКРЫТО"
        color = "#b42318"

    temp = "--" if state["temperature"] is None else "%s" % state["temperature"]
    hum = "--" if state["humidity"] is None else "%s" % state["humidity"]
    dist = "--" if state["distance"] is None else "%s" % state["distance"]

    return """<!DOCTYPE html><html><head><meta charset="utf-8">
<meta http-equiv="refresh" content="3">
<title>Окно безопасности</title></head>
<body style="font-family:sans-serif;max-width:520px;margin:24px auto">
<h1>Веб-управляемое окно</h1>
<h2 style="color:%s">Состояние: %s</h2>
<p>Температура: <b>%s &deg;C</b><br>
Влажность: <b>%s %%</b><br>
Расстояние до объекта: <b>%s см</b></p>
<p><a href="/window/open"><button style="padding:10px 18px">ОТКРЫТЬ</button></a>
&nbsp;
<a href="/window/close"><button style="padding:10px 18px">ЗАКРЫТЬ</button></a></p>
<p style="color:#666">Порог авто-закрытия: %d см. Авто-закрытий: %d.<br>
Последнее событие: %s<br>
<a href="/status">/status</a> - данные в JSON</p>
</body></html>""" % (
        color, window_state, temp, hum, dist,
        OBSTACLE_CM, state["auto_close"], state["last_event"])


def handler_root(request):
    send_response(server, page())


def handler_open(request):
    open_window("http")
    send_response(server, "", http_code=302, extend_headers=["Location: /"])


def handler_close(request):
    close_window("http")
    send_response(server, "", http_code=302, extend_headers=["Location: /"])


def handler_status(request):
    data = {
        "window": "open" if state["open"] else "closed",
        "temperature": state["temperature"],
        "humidity": state["humidity"],
        "distance_cm": state["distance"],
        "auto_close": state["auto_close"],
        "last_event": state["last_event"],
    }
    send_response(server, json.dumps(data), content_type="application/json")


server.add_route("/", handler_root)
server.add_route("/window/open", handler_open)
server.add_route("/window/close", handler_close)
server.add_route("/status", handler_status)


# ------------------------- запуск -------------------------
def run():
    global _last_dht
    set_servo(ANGLE_CLOSED)
    set_leds()
    read_dht()  # чтобы на странице сразу были данные, а не "--"
    _last_dht = time.ticks_ms()  # следующий опрос не раньше DHT_PERIOD_MS
    print("Variant 10: window security system")
    try:
        import network
        wlan = network.WLAN(network.STA_IF)
        if wlan.isconnected():
            print("Open http://%s/ in browser" % wlan.ifconfig()[0])
        else:
            print("WiFi is not connected - check boot.py")
    except Exception:
        pass
    server.start()


run()
