# boot.py - подключение к Wi-Fi при старте ESP8266
#
# ВАЖНО: впишите свои SSID и пароль в переменные ниже.

import network
import time
import gc

SSID = "YOUR_WIFI_NAME"
PASSWORD = "YOUR_WIFI_PASSWORD"

def wifi_connect(ssid=SSID, password=PASSWORD):
    """Запустить подключение к Wi-Fi без задержки загрузки программы."""
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if wlan.isconnected():
        print("WiFi already connected; ESP IP:", wlan.ifconfig()[0])
    else:
        print("Connecting to WiFi in background...")
        wlan.connect(ssid, password)
    return wlan


wlan = wifi_connect()
gc.collect()
