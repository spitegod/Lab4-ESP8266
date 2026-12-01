# boot.py - подключение к Wi-Fi при старте ESP8266
#
# ВАЖНО: впишите свои SSID и пароль в переменные ниже.

import network
import time
import gc

SSID = "YOUR_WIFI_NAME"
PASSWORD = "YOUR_WIFI_PASSWORD"

# Сколько секунд ждать подключения, прежде чем продолжить загрузку
CONNECT_TIMEOUT = 20


def wifi_connect(ssid=SSID, password=PASSWORD, timeout=CONNECT_TIMEOUT):
    """Подключение к Wi-Fi. Возвращает объект WLAN."""
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)

    if wlan.isconnected():
        print("WiFi already connected")
        print("ESP IP:", wlan.ifconfig()[0])
        return wlan

    print("Connecting to WiFi...")
    wlan.connect(ssid, password)

    start = time.ticks_ms()
    while not wlan.isconnected():
        if time.ticks_diff(time.ticks_ms(), start) > timeout * 1000:
            print("WiFi: timeout, check SSID/password")
            break
        time.sleep_ms(500)

    if wlan.isconnected():
        print("Connected to WiFi")
        print("ESP IP:", wlan.ifconfig()[0])
    else:
        print("WiFi NOT connected - work without network")

    return wlan


wlan = wifi_connect()
gc.collect()
