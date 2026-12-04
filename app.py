#!/usr/bin/env python3
"""Fußball-Wett-Tipps: vergleicht Quoten vieler Buchmacher und findet Value-Bets und Surebets.

Start:   ODDS_API_KEY=dein_schluessel python3 app.py        -> http://localhost:8000
Demo:    python3 app.py --demo                               (gespeicherte Beispieldaten, kein Key nötig)
Konsole: ODDS_API_KEY=... python3 app.py --cli --budget 100
Export:  ODDS_API_KEY=... python3 app.py --export site/quoten.json   (für GitHub Pages)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from analyse import analysiere

BASIS = Path(__file__).resolve().parent
API = "https://api.the-odds-api.com/v4"

LIGEN = {
    "soccer_germany_bundesliga": "Bundesliga",
    "soccer_germany_bundesliga2": "2. Bundesliga",
    "soccer_germany_liga3": "3. Liga",
    "soccer_epl": "Premier League",
    "soccer_spain_la_liga": "La Liga",
    "soccer_italy_serie_a": "Serie A",
    "soccer_france_ligue_one": "Ligue 1",
    "soccer_netherlands_eredivisie": "Eredivisie",
    "soccer_portugal_primeira_liga": "Primeira Liga",
    "soccer_uefa_champs_league": "Champions League",
    "soccer_uefa_europa_league": "Europa League",
    "soccer_uefa_europa_conference_league": "Conference League",
    "soccer_efl_champ": "Championship",
    "soccer_turkey_super_league": "Süper Lig",
    "soccer_austria_bundesliga": "Österr. Bundesliga",
    "soccer_switzerland_superleague": "Schweizer Super League",
}
STANDARD_LIGEN = ["soccer_germany_bundesliga", "soccer_germany_bundesliga2", "soccer_epl",
                  "soccer_spain_la_liga", "soccer_italy_serie_a", "soccer_france_ligue_one",
                  "soccer_uefa_champs_league"]
CACHE_SEKUNDEN = 15 * 60  # schont das API-Kontingent (500 Anfragen/Monat im Gratis-Tarif)


class QuotenQuelle:
    def __init__(self, api_key: str | None, demo: bool, regionen: str):
        self.api_key, self.demo, self.regionen = api_key, demo, regionen
        self.cache: dict[str, tuple[float, list]] = {}
        self.kontingent = {"verbleibend": None, "verbraucht": None}
        self.lock = threading.Lock()

    def lade(self, liga: str, erzwingen: bool = False) -> list:
        if self.demo:
            return json.loads((BASIS / "data" / "beispiel_bundesliga.json").read_text()) \
                if liga == "soccer_germany_bundesliga" else []
        with self.lock:
            treffer = self.cache.get(liga)
            if treffer and not erzwingen and time.time() - treffer[0] < CACHE_SEKUNDEN:
                return treffer[1]
        params = urllib.parse.urlencode({"regions": self.regionen, "markets": "h2h,totals",
                                         "oddsFormat": "decimal", "dateFormat": "iso"})
        req = urllib.request.Request(f"{API}/sports/{liga}/odds?{params}",
                                     headers={"x-api-key": self.api_key or "", "User-Agent": "fussball-tipps/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                daten = json.load(r)
                self.kontingent = {"verbleibend": r.headers.get("x-requests-remaining"),
                                   "verbraucht": r.headers.get("x-requests-used")}
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")[:300]
            if e.code == 404:  # Liga aktuell ohne Spiele (z. B. Sommerpause)
                return []
            raise RuntimeError(f"Odds API Fehler {e.code} für {liga}: {text}") from e
        with self.lock:
            self.cache[liga] = (time.time(), daten)
        return daten

    def alle(self, ligen: list[str], erzwingen: bool = False) -> tuple[list, list]:
        events, fehler = [], []
        for liga in ligen:
            try:
                events.extend(self.lade(liga, erzwingen))
            except Exception as e:  # eine kaputte Liga soll nicht alles blockieren
                fehler.append(str(e))
        return events, fehler

    def abrufzeit(self, ligen: list[str]) -> datetime:
        """Ältester Abrufzeitpunkt der genutzten Ligen (Bezug für das Quoten-Alter)."""
        zeiten = [self.cache[l][0] for l in ligen if l in self.cache]
        return datetime.fromtimestamp(min(zeiten), timezone.utc) if zeiten else datetime.now(timezone.utc)

    def paket(self, ligen: list[str], erzwingen: bool = False) -> dict:
        """Rohdaten + Metadaten; die Analyse läuft im Browser (static/analyse.js)."""
        events, fehler = self.alle(ligen, erzwingen)
        return {"events": events, "fehler": fehler, "kontingent": self.kontingent, "demo": self.demo,
                "abrufzeit": self.abrufzeit(ligen).isoformat(), "ligen": {l: LIGEN[l] for l in ligen}}


def handler_fabrik(quelle: QuotenQuelle):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body: bytes, typ: str):
            self.send_response(code)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(url.query)
            dateien = {"/": ("index.html", "text/html; charset=utf-8"),
                       "/index.html": ("index.html", "text/html; charset=utf-8"),
                       "/analyse.js": ("analyse.js", "text/javascript; charset=utf-8")}
            if url.path in dateien:
                name, typ = dateien[url.path]
                return self._send(200, (BASIS / "static" / name).read_bytes(), typ)
            if url.path == "/api/ligen":
                return self._send(200, json.dumps({"ligen": LIGEN, "standard": STANDARD_LIGEN,
                                                   "demo": quelle.demo}).encode(), "application/json")
            if url.path == "/api/quoten":
                ligen = [l for l in q.get("ligen", [",".join(STANDARD_LIGEN)])[0].split(",") if l in LIGEN]
                paket = quelle.paket(ligen, erzwingen=q.get("neu", ["0"])[0] == "1")
                return self._send(200, json.dumps(paket, ensure_ascii=False).encode(), "application/json")
            self._send(404, b"not found", "text/plain")

        def log_message(self, *a):
            pass
    return Handler


def euro(x):
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def cli(quelle: QuotenQuelle, args):
    ligen = args.ligen.split(",") if args.ligen else STANDARD_LIGEN
    events, fehler = quelle.alle(ligen)
    res = analysiere(events, einsatz_budget=args.budget, kelly_anteil=0.25, max_anteil=0.05,
                     min_value=args.min_value, erlaubte_anbieter=None, auch_laufende=quelle.demo,
                     abrufzeit=quelle.abrufzeit(ligen))
    for f in fehler:
        print("WARNUNG:", f, file=sys.stderr)
    print(f"{len(res['spiele'])} Spiele, {len(res['anbieter'])} Buchmacher: {', '.join(res['anbieter'])}\n")
    print("=== SUREBETS (Gewinn bei jedem Ausgang) ===")
    for s in res["surebets"][:10]:
        print(f"{s['spiel']} | {s['markt']} {s['linie'] or ''} | Rendite {s['rendite']:.2%}")
        for v in s["verteilung"]:
            print(f"   -> {euro(v['einsatz'])} auf {v['label']} bei {v['anbieter']} @ {v['quote']}")
    if not res["surebets"]:
        print("   keine gefunden")
    print("\n=== VALUE-BETS (positiver Erwartungswert) ===")
    for v in res["value_bets"][:15]:
        print(f"{v['spiel']} ({v['anstoss'][:16].replace('T', ' ')} UTC)\n"
              f"   -> {euro(v['einsatz'])} auf {v['label']} bei {v['anbieter']} @ {v['quote']} "
              f"(fair {v['faire_quote']}, Vorteil {v['ev']:+.1%})")
    if not res["value_bets"]:
        print("   keine gefunden")
    if quelle.kontingent["verbleibend"]:
        print(f"\nAPI-Kontingent verbleibend: {quelle.kontingent['verbleibend']}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo", action="store_true", help="Beispieldaten statt Live-Quoten")
    p.add_argument("--cli", action="store_true", help="Ergebnis in der Konsole ausgeben")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    p.add_argument("--regionen", default="eu", help="Odds-API-Regionen, z. B. eu oder eu,uk (jede kostet Kontingent)")
    p.add_argument("--budget", type=float, default=100.0)
    p.add_argument("--min-value", type=float, default=0.02)
    p.add_argument("--ligen", default=os.environ.get("LIGEN", ""), help="kommagetrennte Liga-Keys")
    p.add_argument("--export", metavar="DATEI", help="Quoten als JSON für die statische Website speichern")
    p.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    args = p.parse_args()

    key = os.environ.get("ODDS_API_KEY")
    if not key and not args.demo:
        sys.exit("Bitte ODDS_API_KEY setzen (kostenlos: https://the-odds-api.com) oder --demo verwenden.")
    quelle = QuotenQuelle(key, args.demo, args.regionen)
    if args.cli:
        return cli(quelle, args)
    if args.export:
        ligen = [l for l in (args.ligen.split(",") if args.ligen else STANDARD_LIGEN) if l in LIGEN]
        paket = quelle.paket(ligen)
        if not paket["events"] and paket["fehler"]:
            sys.exit("Export fehlgeschlagen:\n" + "\n".join(paket["fehler"]))
        Path(args.export).parent.mkdir(parents=True, exist_ok=True)
        Path(args.export).write_text(json.dumps(paket, ensure_ascii=False))
        anbieter = {b["title"] for e in paket["events"] for b in e["bookmakers"]}
        print(f"{len(paket['events'])} Spiele, {len(anbieter)} Buchmacher -> {args.export} "
              f"(Kontingent übrig: {quelle.kontingent['verbleibend']})")
        return
    server = ThreadingHTTPServer((args.host, args.port), handler_fabrik(quelle))
    print(f"Läuft auf http://localhost:{args.port}  {'(DEMO)' if args.demo else ''}")
    server.serve_forever()


if __name__ == "__main__":
    main()
