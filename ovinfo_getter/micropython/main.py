# main.py draait automatisch na boot.py.
#
# Toont continu hoeveel minuten tot het volgende vertrek van tramlijn 2
# richting Leidschendam bij halte Buitentuinen (Den Haag).
# Data via de publieke OVapi (http://v0.ovapi.nl/) — HTM realtime tramdata.
#
# Dit is de MicroPython-versie van tram2_leidschendam.py. Verschillen:
#   - urequests  i.p.v. urllib   (HTTP ophalen)
#   - geen datetime/strptime: we rekenen met epoch-seconden en parsen de
#     ISO-tijd zelf, want die modules zitten niet in MicroPython.
#   - de klok van de ESP staat in UTC (zie boot.py), dus we rekenen zelf
#     de Nederlandse tijdzone (winter UTC+1 / zomer UTC+2) erbij.

import time
import gc
import json
import machine
import framebuf
import urequests
from machine import Pin, SPI
from st7735s import ST7735S
import netwerk

# Halte Buitentuinen, perron richting Leidschendam (lijn 2).
TPC = "32001811"
URL = "http://v0.ovapi.nl/tpc/" + TPC
LIJN = "2"
REFRESH_SECONDEN = 30
MAX_FOUTEN = 10  # na zoveel mislukte rondes op rij herstart het bord zichzelf
# Geen vaste eindbestemming meer: dit perron is altijd dezelfde richting, maar
# de tram rijdt soms tot Leidschendam en soms maar tot Den Haag Centraal. We
# tonen daarom de werkelijke bestemming van het eerstvolgende vertrek.


# --- Display (ST7735S, 160x80, SPI) ----------------------------------------
# Bedrading: DIN->GPIO23, CLK->GPIO18, CS->GPIO5, DC->GPIO16, RST->GPIO17, BL->GPIO4
spi = SPI(2, baudrate=20_000_000, polarity=0, phase=0, sck=Pin(18), mosi=Pin(23))
disp = ST7735S(
    spi,
    cs=Pin(5, Pin.OUT),
    dc=Pin(16, Pin.OUT),
    rst=Pin(17, Pin.OUT),
    bl=Pin(4, Pin.OUT),
)
# Framebuffer in RAM: 160x80 pixels x 2 bytes (RGB565) = 25600 bytes.
# We tekenen hierin en sturen het in één keer naar het scherm.
_fbbuf = bytearray(disp.width * disp.height * 2)
fb = framebuf.FrameBuffer(_fbbuf, disp.width, disp.height, framebuf.RGB565)
WIT = 0xFFFF
ZWART = 0x0000


# --- Tijdzone: Europe/Amsterdam --------------------------------------------
# De EU-zomertijd loopt van de laatste zondag van maart (01:00 UTC) tot de
# laatste zondag van oktober (01:00 UTC). Daarbinnen UTC+2, daarbuiten UTC+1.

def _laatste_zondag(jaar, maand):
    """Dag-van-de-maand van de laatste zondag (maart en oktober hebben 31 dagen)."""
    # weekday-index uit localtime: 0=maandag ... 6=zondag
    wd = time.localtime(time.mktime((jaar, maand, 31, 12, 0, 0, 0, 0)))[6]
    return 31 - ((wd + 1) % 7)


def utc_offset(t):
    """Aantal seconden dat Nederlandse tijd vóór ligt op UTC, op tijdstip t
    (een UTC-tijdtuple zoals time.localtime() teruggeeft)."""
    jaar, maand, mday, uur = t[0], t[1], t[2], t[3]
    if maand < 3 or maand > 10:
        return 3600   # winter: UTC+1
    if 3 < maand < 10:
        return 7200   # zomer: UTC+2
    if maand == 3:
        start = _laatste_zondag(jaar, 3)
        return 7200 if (mday > start or (mday == start and uur >= 1)) else 3600
    # maand == 10
    eind = _laatste_zondag(jaar, 10)
    return 3600 if (mday > eind or (mday == eind and uur >= 1)) else 7200


def parse_iso(s):
    """Zet 'YYYY-MM-DDTHH:MM:SS' om naar een tijdtuple voor time.mktime()."""
    datum, klok = s.split("T")
    jaar, maand, dag = (int(x) for x in datum.split("-"))
    uur, minuut, sec = (int(x) for x in klok.split(":"))
    return (jaar, maand, dag, uur, minuut, sec, 0, 0)


# --- OVapi -----------------------------------------------------------------

def _dechunk(data):
    """De-chunkt een 'chunked' HTTP-body (bytes).

    Een chunked body ziet er zo uit:  <hex-lengte>\\r\\n<zoveel bytes data>\\r\\n
    ... herhaald, afgesloten met een chunk van lengte 0. urequests in de
    firmware haalt die lengte-regels er niet uit, dus doen we dat zelf.
    """
    delen = []
    pos = 0
    while pos < len(data):
        nl = data.find(b"\r\n", pos)
        if nl < 0:
            break
        try:
            # lengte is hex; eventuele ';extensie' erachter negeren
            grootte = int(data[pos:nl].split(b";")[0], 16)
        except ValueError:
            break
        if grootte == 0:
            break  # laatste (lege) chunk: klaar
        start = nl + 2
        delen.append(data[start:start + grootte])
        pos = start + grootte + 2  # data + afsluitende \r\n overslaan
    return b"".join(delen)


def haal_passages():
    """Haalt de geplande/realtime passages voor de halte op."""
    r = urequests.get(URL, headers={"User-Agent": "esp-tram2-getter"})
    try:
        body = r.content  # rauwe bytes, inclusief eventuele chunk-markers
    finally:
        r.close()  # belangrijk op de ESP: geeft geheugen weer vrij
    if body.lstrip()[:1] != b"{":   # geen schone JSON (eerste karakter geen '{') -> chunked: eerst de-chunken
        body = _dechunk(body)
    data = json.loads(body.decode())
    return data.get(TPC, {}).get("Passes", {})


def volgende_vertrek():
    """(minuten, bestemming) voor het eerstvolgende vertrek van lijn 2 op dit
    perron, of None als er niets (meer) komt. De bestemming wisselt: soms
    Leidschendam, soms alleen tot Den Haag Centraal."""
    passages = haal_passages()
    now = time.time()                          # UTC-epoch
    offset = utc_offset(time.localtime(now))   # NL-offset t.o.v. UTC
    best_min = None
    best_bestemming = None
    for p in passages.values():
        if p.get("LinePublicNumber") != LIJN:
            continue
        # ExpectedDepartureTime is realtime (incl. vertraging); val terug op gepland.
        tijd_str = p.get("ExpectedDepartureTime") or p.get("TargetDepartureTime")
        if not tijd_str:
            continue
        try:
            # De API-tijd is Nederlandse lokale tijd. mktime() rekent met de
            # UTC-klok, dus trek de offset eraf om echte UTC-epoch te krijgen.
            vertrek_utc = time.mktime(parse_iso(tijd_str)) - offset
        except Exception:
            continue
        if vertrek_utc < now:
            continue
        minuten = (vertrek_utc - now) / 60
        if best_min is None or minuten < best_min:
            best_min = minuten
            best_bestemming = p.get("DestinationName50", "?")
    if best_min is None:
        return None
    return best_min, best_bestemming


# --- Tekenen op het scherm -------------------------------------------------

def _teken_groot(tekst, x, y, kleur, schaal):
    """Tekent tekst met het ingebouwde 8x8-font, vergroot met factor `schaal`.
    Zo krijgen we grote cijfers zonder een apart font-bestand nodig te hebben."""
    breedte = 8 * len(tekst)
    tmpbuf = bytearray(((breedte + 7) // 8) * 8)
    tmp = framebuf.FrameBuffer(tmpbuf, breedte, 8, framebuf.MONO_HLSB)
    tmp.fill(0)
    tmp.text(tekst, 0, 0, 1)
    for ty in range(8):
        for tx in range(breedte):
            if tmp.pixel(tx, ty):
                fb.fill_rect(x + tx * schaal, y + ty * schaal, schaal, schaal, kleur)


def toon_op_scherm(minuten, bestemming):
    """Tekent het hele scherm opnieuw: lijn + bestemming + grote minuten."""
    fb.fill(ZWART)
    fb.text("Tram 2 ->", 4, 3, WIT)
    # 8x8-font: 20 tekens passen op 160px breed, dus afkappen.
    fb.text(bestemming[:20], 4, 14, WIT)
    if minuten is None:
        _teken_groot("--", 40, 34, WIT, 5)
    else:
        m = int(minuten + 0.5)  # afronden naar hele minuten
        _teken_groot("%d" % m, 8, 30, WIT, 6)
        fb.text("min", 120, 56, WIT)
    disp.blit(_fbbuf)


def main():
    print("Tram %s @ Buitentuinen  (Ctrl+C om te stoppen)\n" % LIJN)
    toon_op_scherm(None, "...")  # iets laten zien tijdens het eerste ophalen
    fouten = 0  # aantal mislukte rondes op rij
    while True:
        try:
            # Zorg dat de wifi er (weer) is voordat we iets ophalen.
            if not netwerk.zorg_voor_verbinding():
                raise OSError("geen wifi")
            resultaat = volgende_vertrek()
            if resultaat is None:
                print("Geen vertrek gevonden (rijdt de tram nog?).")
                toon_op_scherm(None, "geen tram")
            else:
                minuten, bestemming = resultaat
                print("Volgende tram %s -> %s: over %.1f min" % (LIJN, bestemming, minuten))
                toon_op_scherm(minuten, bestemming)
            fouten = 0  # gelukt — teller weer op nul
        except Exception as e:  # netwerk/parse hikt soms
            fouten += 1
            print("Fout bij ophalen (%d/%d):" % (fouten, MAX_FOUTEN), e)
            toon_op_scherm(None, "geen wifi")
            if fouten >= MAX_FOUTEN:
                # Noodrem: na te veel fouten op rij de hele boel herstarten,
                # voor het geval de netwerkstack vastzit.
                print("Te veel fouten op rij — bord herstarten...")
                time.sleep(1)
                machine.reset()
        gc.collect()  # ruim geheugen op na elke ronde
        time.sleep(REFRESH_SECONDEN)


main()
