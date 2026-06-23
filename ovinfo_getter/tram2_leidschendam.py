#!/usr/bin/env python3
"""Toont continu hoeveel minuten tot het volgende vertrek van tramlijn 2
richting Leidschendam bij halte Buitentuinen (Den Haag).

Data via de publieke OVapi (http://v0.ovapi.nl/) — HTM realtime tramdata.
"""

import time
import urllib.request
import json
from datetime import datetime

# Halte Buitentuinen, perron richting Leidschendam (lijn 2).
# Gevonden via http://v0.ovapi.nl/stopareacode/1810
TPC = "32001811"
URL = f"http://v0.ovapi.nl/tpc/{TPC}"
LIJN = "2"
BESTEMMING = "Leidschendam"
REFRESH_SECONDEN = 20


def haal_passages():
    """Haalt de geplande/realtime passages voor de halte op."""
    req = urllib.request.Request(URL, headers={"User-Agent": "tram2-getter"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.load(resp)
    return data.get(TPC, {}).get("Passes", {})


def volgende_vertrek(passages):
    """Geeft (minuten, vertrektijd) voor het eerstvolgende vertrek van lijn 2
    richting Leidschendam, of None als er niets (meer) komt."""
    nu = datetime.now()
    kandidaten = []
    for p in passages.values():
        if p.get("LinePublicNumber") != LIJN:
            continue
        if BESTEMMING.lower() not in p.get("DestinationName50", "").lower():
            continue
        # ExpectedDepartureTime is realtime (incl. vertraging); val terug op gepland.
        tijd_str = p.get("ExpectedDepartureTime") or p.get("TargetDepartureTime")
        if not tijd_str:
            continue
        try:
            vertrek = datetime.strptime(tijd_str, "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue
        if vertrek >= nu:
            kandidaten.append(vertrek)

    if not kandidaten:
        return None
    vertrek = min(kandidaten)
    minuten = (vertrek - nu).total_seconds() / 60
    return minuten, vertrek


def main():
    print(f"Tram {LIJN} -> {BESTEMMING} @ Buitentuinen  (Ctrl+C om te stoppen)\n")
    while True:
        try:
            passages = haal_passages()
            resultaat = volgende_vertrek(passages)
            stempel = datetime.now().strftime("%H:%M:%S")
            if resultaat is None:
                print(f"[{stempel}] Geen vertrek gevonden (rijdt de tram nog?).")
            else:
                minuten, vertrek = resultaat
                print(
                    f"[{stempel}] Volgende tram {LIJN} -> {BESTEMMING}: "
                    f"over {minuten:.1f} min  (om {vertrek.strftime('%H:%M')})"
                )
        except Exception as e:  # netwerk/parse hikt soms — gewoon doorgaan
            print(f"[{datetime.now():%H:%M:%S}] Fout bij ophalen: {e}")

        time.sleep(REFRESH_SECONDEN)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nGestopt.")
