# netwerk.py — gedeelde wifi-helpers (géén side-effects bij import).
# Zowel boot.py (eerste verbinding) als main.py (auto-reconnect tijdens het
# draaien) gebruiken dit, zodat de wifi-gegevens maar op één plek staan.

import network
import time

# ---- Vul hier je eigen wifi-gegevens in -------------------------------------
WIFI_SSID = "Netwerknaam"
WIFI_PASS = "Wachtwoord"
# -----------------------------------------------------------------------------


def sta():
    """Geeft de station-interface terug. network.WLAN is een singleton: je krijgt
    altijd dezelfde interface, ook als boot.py 'm al heeft opgezet."""
    return network.WLAN(network.STA_IF)


def verbind(timeout=20):
    """Verbindt met de wifi en wacht tot het lukt (of tot de timeout).
    Geeft True bij verbinding, anders False."""
    wlan = sta()
    wlan.active(True)
    if wlan.isconnected():
        return True
    print("Wifi verbinden met '%s' ..." % WIFI_SSID)
    wlan.connect(WIFI_SSID, WIFI_PASS)
    start = time.time()
    while not wlan.isconnected():
        if time.time() - start > timeout:
            print("Wifi-verbinding mislukt (timeout).")
            return False
        time.sleep(0.5)
    print("Wifi verbonden. IP:", wlan.ifconfig()[0])
    return True


def zorg_voor_verbinding(timeout=20):
    """Controleert de verbinding en herstelt 'm als hij weg is. Eén poging per
    aanroep; de hoofdlus zorgt voor de tussenpozen. Geeft True als er (weer)
    verbinding is."""
    if sta().isconnected():
        return True
    print("Wifi weg — opnieuw verbinden...")
    return verbind(timeout)
