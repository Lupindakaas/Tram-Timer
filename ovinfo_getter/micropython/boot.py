# boot.py draait automatisch als eerste bij het opstarten van de ESP32.
# Hier regelen we de basis: verbinden met wifi en de klok gelijkzetten via NTP.
#
# De wifi-gegevens en -helpers staan in netwerk.py, zodat main.py ze ook kan
# gebruiken om tijdens het draaien automatisch te herverbinden.
# (main.py draait daarna en doet het echte werk.)

import time
import netwerk


def zet_klok():
    """Zet de interne klok (RTC) gelijk via NTP. Let op: dit is UTC-tijd.
    De omrekening naar Nederlandse tijd doen we in main.py."""
    import ntptime
    try:
        ntptime.settime()
        print("Klok gelijkgezet via NTP (UTC):", time.localtime())
    except Exception as e:
        print("NTP mislukt:", e)


# Bij het opstarten meteen verbinden en de klok zetten.
if netwerk.verbind():
    zet_klok()
