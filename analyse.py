"""Quoten-Analyse: faire Wahrscheinlichkeiten, Value-Bets und Surebets (Arbitrage).

Reine Funktionen ohne Netzwerkzugriff, damit sie mit gespeicherten Daten testbar sind.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timezone

# Börsen nehmen Provision auf den Nettogewinn -> effektive Quote ist niedriger.
BOERSEN_PROVISION = {"betfair_ex_eu": 0.05, "betfair_ex_uk": 0.05, "matchbook": 0.02}

# Scharfer Buchmacher: seine Quoten gelten als beste Schätzung der wahren Wahrscheinlichkeit.
REFERENZ_BUCHMACHER = "pinnacle"

MARKT_NAMEN = {"h2h": "Spielausgang (1X2)", "totals": "Über/Unter Tore"}


def effektive_quote(bookmaker_key: str, quote: float) -> float:
    prov = BOERSEN_PROVISION.get(bookmaker_key, 0.0)
    return 1 + (quote - 1) * (1 - prov)


def _ohne_marge(quoten: dict[str, float]) -> dict[str, float]:
    """Wandelt Quoten eines Buchmachers in Wahrscheinlichkeiten ohne Buchmacher-Marge um."""
    roh = {k: 1 / v for k, v in quoten.items() if v and v > 1}
    summe = sum(roh.values())
    return {k: p / summe for k, p in roh.items()}


MAX_QUOTEN_ALTER_MIN = 60  # ältere Quoten sind oft nicht mehr verfügbar -> ignorieren


def _zu_alt(iso: str | None, jetzt: datetime) -> bool:
    if not iso:
        return False
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return False
    return (jetzt - t).total_seconds() > MAX_QUOTEN_ALTER_MIN * 60


def _maerkte_sammeln(event: dict, referenz: datetime | None) -> dict:
    """Gruppiert alle Quoten eines Spiels nach Markt (+ Torlinie).

    Rückgabe: {(markt, linie): {buchmacher_key: {"titel":..., "update":..., "quoten": {ausgang: quote}}}}
    """
    maerkte: dict = {}
    for bm in event.get("bookmakers", []):
        for m in bm.get("markets", []):
            if m["key"] not in MARKT_NAMEN:
                continue
            if referenz and _zu_alt(m.get("last_update") or bm.get("last_update"), referenz):
                continue
            nach_linie: dict = {}
            for o in m.get("outcomes", []):
                linie = o.get("point")
                nach_linie.setdefault(linie, {})[o["name"]] = float(o["price"])
            for linie, quoten in nach_linie.items():
                maerkte.setdefault((m["key"], linie), {})[bm["key"]] = {
                    "titel": bm["title"],
                    "update": m.get("last_update") or bm.get("last_update"),
                    "quoten": quoten,
                }
    return maerkte


def _faire_wahrscheinlichkeiten(anbieter: dict, ausgaenge: list[str]):
    """Pinnacle ohne Marge, sonst Median der margenbereinigten Quoten aller Anbieter."""
    vollstaendig = {k: v for k, v in anbieter.items() if set(v["quoten"]) >= set(ausgaenge)}
    if REFERENZ_BUCHMACHER in vollstaendig:
        return _ohne_marge(vollstaendig[REFERENZ_BUCHMACHER]["quoten"]), "Pinnacle (margenbereinigt)"
    if len(vollstaendig) < 3:
        return None, None
    probs = [_ohne_marge(v["quoten"]) for v in vollstaendig.values()]
    median = {a: statistics.median(p[a] for p in probs) for a in ausgaenge}
    summe = sum(median.values())
    return {a: p / summe for a, p in median.items()}, f"Marktkonsens ({len(vollstaendig)} Anbieter)"


def _ausgang_label(markt: str, linie, ausgang: str, heim: str, gast: str) -> str:
    if markt == "h2h":
        if ausgang == "Draw":
            return "Unentschieden (X)"
        if ausgang == heim:
            return f"Sieg {heim} (1)"
        if ausgang == gast:
            return f"Sieg {gast} (2)"
        return ausgang
    if markt == "totals":
        return f"{'Über' if ausgang == 'Over' else 'Unter'} {linie} Tore"
    return ausgang


def analysiere_spiel(event: dict, *, einsatz_budget: float, kelly_anteil: float, max_anteil: float,
                     min_value: float, erlaubte_anbieter: set[str] | None, min_anbieter: int = 5,
                     referenz: datetime | None = None) -> dict:
    """referenz: Abrufzeitpunkt der Quoten; Quoten, die da schon > 60 Min. alt waren, fallen raus."""
    heim, gast = event["home_team"], event["away_team"]
    ergebnis = {
        "id": event["id"], "liga": event.get("sport_title", ""), "liga_key": event.get("sport_key", ""),
        "heim": heim, "gast": gast, "anstoss": event["commence_time"],
        "anbieter_anzahl": len(event.get("bookmakers", [])),
        "anbieter": sorted({b["title"] for b in event.get("bookmakers", [])}),
        "maerkte": [], "value_bets": [], "surebets": [], "tipp": None,
    }
    for (markt, linie), anbieter_alle in _maerkte_sammeln(event, referenz).items():
        ausgaenge = sorted({a for v in anbieter_alle.values() for a in v["quoten"]})
        if markt == "h2h" and len(ausgaenge) != 3:
            continue
        if markt == "totals" and len(ausgaenge) != 2:
            continue
        if len(anbieter_alle) < min_anbieter:
            continue
        fair, quelle = _faire_wahrscheinlichkeiten(anbieter_alle, ausgaenge)
        if fair is None:
            continue

        # Beste Quote je Ausgang – nur bei Anbietern, bei denen der Nutzer ein Konto hat.
        nutzbar = {k: v for k, v in anbieter_alle.items() if not erlaubte_anbieter or v["titel"] in erlaubte_anbieter}
        beste = {}
        for a in ausgaenge:
            kandidaten = [(effektive_quote(k, v["quoten"][a]), v["quoten"][a], k, v["titel"])
                          for k, v in nutzbar.items() if a in v["quoten"]]
            if kandidaten:
                eff, roh, key, titel = max(kandidaten)
                beste[a] = {"quote": roh, "effektiv": round(eff, 3), "anbieter": titel, "anbieter_key": key}

        zeilen = []
        for a in ausgaenge:
            quoten_liste = sorted(((v["titel"], v["quoten"][a]) for v in anbieter_alle.values() if a in v["quoten"]),
                                  key=lambda x: -x[1])
            b = beste.get(a)
            ev = (fair[a] * b["effektiv"] - 1) if b else None
            zeilen.append({
                "ausgang": a, "label": _ausgang_label(markt, linie, a, heim, gast),
                "fair_prob": round(fair[a], 4), "faire_quote": round(1 / fair[a], 2),
                "beste": b, "ev": round(ev, 4) if ev is not None else None,
                "alle_quoten": quoten_liste,
            })
            if b and ev is not None and ev >= min_value:
                # Kelly-Kriterium: f* = (b*p - q) / b, mit b = Quote - 1
                bq = b["effektiv"] - 1
                kelly = (bq * fair[a] - (1 - fair[a])) / bq
                anteil = max(0.0, min(kelly * kelly_anteil, max_anteil))
                einsatz = round(einsatz_budget * anteil, 2)
                if einsatz >= 1:
                    ergebnis["value_bets"].append({
                        "markt": MARKT_NAMEN[markt], "linie": linie, "label": zeilen[-1]["label"],
                        "anbieter": b["anbieter"], "quote": b["quote"], "faire_quote": round(1 / fair[a], 2),
                        "fair_prob": round(fair[a], 4), "ev": round(ev, 4), "einsatz": einsatz,
                        "erwarteter_gewinn": round(einsatz * ev, 2),
                        "moeglicher_gewinn": round(einsatz * (b["effektiv"] - 1), 2),
                        "quelle": quelle, "anzahl_quoten": len(quoten_liste),
                    })

        # Surebet: Summe der Kehrwerte der besten Quoten < 1 -> Gewinn bei jedem Ausgang.
        if len(beste) == len(ausgaenge):
            summe = sum(1 / beste[a]["effektiv"] for a in ausgaenge)
            if summe < 1:
                verteilung = []
                for a in ausgaenge:
                    e = round(einsatz_budget * (1 / beste[a]["effektiv"]) / summe, 2)
                    verteilung.append({"label": _ausgang_label(markt, linie, a, heim, gast),
                                       "anbieter": beste[a]["anbieter"], "quote": beste[a]["quote"], "einsatz": e,
                                       "auszahlung": round(e * beste[a]["effektiv"], 2)})
                gesamt = sum(v["einsatz"] for v in verteilung)
                ergebnis["surebets"].append({
                    "markt": MARKT_NAMEN[markt], "linie": linie, "rendite": round(1 / summe - 1, 4),
                    "gesamteinsatz": round(gesamt, 2),
                    "garantierter_gewinn": round(min(v["auszahlung"] for v in verteilung) - gesamt, 2),
                    "verteilung": verteilung,
                })

        ergebnis["maerkte"].append({"markt": MARKT_NAMEN[markt], "markt_key": markt, "linie": linie,
                                    "quelle": quelle, "anbieter_anzahl": len(anbieter_alle), "zeilen": zeilen})

        if markt == "h2h":
            fav = max(zeilen, key=lambda z: z["fair_prob"])
            if fav["beste"]:
                ergebnis["tipp"] = {"label": fav["label"], "wahrscheinlichkeit": fav["fair_prob"],
                                    "anbieter": fav["beste"]["anbieter"], "quote": fav["beste"]["quote"],
                                    "ev": fav["ev"]}

    ergebnis["maerkte"].sort(key=lambda m: (m["markt_key"] != "h2h", m["linie"] or 0))
    ergebnis["value_bets"].sort(key=lambda v: -v["ev"])
    ergebnis["surebets"].sort(key=lambda s: -s["rendite"])
    return ergebnis


def analysiere(events: list[dict], abrufzeit: datetime | None = None, auch_laufende: bool = False,
               **opts) -> dict:
    jetzt = datetime.now(timezone.utc)
    referenz = None if auch_laufende else (abrufzeit or jetzt)
    spiele = []
    for ev in events:
        try:
            anstoss = datetime.fromisoformat(ev["commence_time"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        if anstoss <= jetzt and not auch_laufende:
            continue  # Live-Quoten ändern sich zu schnell für verlässliche Empfehlungen
        spiele.append(analysiere_spiel(ev, **opts, referenz=referenz))
    spiele.sort(key=lambda s: s["anstoss"])

    value = [dict(v, spiel=f"{s['heim']} – {s['gast']}", liga=s["liga"], anstoss=s["anstoss"])
             for s in spiele for v in s["value_bets"]]
    value.sort(key=lambda v: -v["ev"])
    sure = [dict(v, spiel=f"{s['heim']} – {s['gast']}", liga=s["liga"], anstoss=s["anstoss"])
            for s in spiele for v in s["surebets"]]
    sure.sort(key=lambda v: -v["rendite"])
    alle_anbieter = sorted({a for s in spiele for a in s["anbieter"]})
    return {"spiele": spiele, "value_bets": value, "surebets": sure, "anbieter": alle_anbieter,
            "zeitpunkt": jetzt.isoformat()}
