# Tram-Timer

Toont het aantal minuten tot het eerstvolgende vertrek van **tramlijn 2** bij halte
**Buitentuinen** (Den Haag), richting Leidschendam/Centraal. Data via de publieke
[OVapi](http://v0.ovapi.nl/) (HTM realtime tramdata).

Twee varianten:

| Map / bestand | Draait op | Output |
|---|---|---|
| `tram2_leidschendam.py` | je PC (CPython) | seriële/terminal-print |
| `micropython/` | ESP32 (MicroPython) | ST7735S-schermpje + serieel |

## PC-versie

```bash
python3 tram2_leidschendam.py
```
Haalt elke 20s de data op en print de minuten tot het volgende vertrek.

## ESP32-versie (MicroPython)

Standalone bordje: ESP32 haalt zelf via wifi de data op, zet de klok via NTP, en
toont lijn + bestemming + minuten groot op een Waveshare 0.96" ST7735S-display.

### Bestanden
- `boot.py` — verbindt wifi + zet de klok via NTP (draait bij opstarten).
- `netwerk.py` — wifi-gegevens + helpers (incl. auto-reconnect). **Vul hier je SSID/wachtwoord in.**
- `main.py` — haalt OVapi op, parset, en tekent het scherm; herverbinden + reset-noodrem.
- `st7735s.py` — minimale driver voor het 160×80 SPI-display.

### Bedrading (ESP32-WROOM-32 → display)
| Display | ESP32 |
|---|---|
| VCC / GND | 3V3 / GND |
| DIN (MOSI) | GPIO23 |
| CLK (SCK) | GPIO18 |
| CS | GPIO5 |
| DC | GPIO16 |
| RST | GPIO17 |
| BL | GPIO4 |

### Installeren
1. Flash MicroPython (firmware `ESP32_GENERIC` van micropython.org) naar het bord.
2. Vul je wifi in `netwerk.py` in.
3. Upload de vier bestanden (eerst `netwerk.py`):
   ```bash
   mpremote connect /dev/ttyUSB0 fs cp micropython/netwerk.py :netwerk.py
   mpremote connect /dev/ttyUSB0 fs cp micropython/boot.py :boot.py
   mpremote connect /dev/ttyUSB0 fs cp micropython/main.py :main.py
   mpremote connect /dev/ttyUSB0 fs cp micropython/st7735s.py :st7735s.py
   ```
   (of in Thonny elk *Save as → MicroPython device*). Daarna resetten.
4. Output bekijken: `mpremote connect /dev/ttyUSB0 repl` (of de Thonny-shell).

### Een andere halte/lijn
Pas in `main.py` de constanten `TPC` en `LIJN` aan. Een `TPC` (TimingPointCode) is
richtingsgebonden en vind je via `http://v0.ovapi.nl/stopareacode/<code>`.
