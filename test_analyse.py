"""Prüft die Wett-Mathematik mit konstruierten Quoten.  Start: python3 -m unittest -v"""
import unittest
from datetime import datetime, timedelta, timezone
from analyse import analysiere

def spiel(quoten_je_anbieter):
    zukunft = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    jetzt = datetime.now(timezone.utc).isoformat()
    return {"id": "x", "sport_title": "Test", "home_team": "A", "away_team": "B", "commence_time": zukunft,
            "bookmakers": [{"key": k.lower(), "title": k, "last_update": jetzt, "markets": [{"key": "h2h", "last_update": jetzt,
                "outcomes": [{"name": "A", "price": a}, {"name": "Draw", "price": d}, {"name": "B", "price": b}]}]}
                for k, (a, d, b) in quoten_je_anbieter.items()]}

OPTS = dict(einsatz_budget=100, kelly_anteil=0.25, max_anteil=0.05, min_value=0.02, erlaubte_anbieter=None)

class Tests(unittest.TestCase):
    def test_value_bet_gegen_pinnacle(self):
        r = analysiere([spiel({"Pinnacle": (2.0, 3.5, 4.0), "X1": (2.3, 3.3, 3.8), "X2": (1.95, 3.4, 3.9),
                               "X3": (1.9, 3.3, 3.9), "X4": (1.95, 3.4, 3.7)})], **OPTS)
        v = r["value_bets"][0]
        self.assertEqual((v["anbieter"], v["quote"]), ("X1", 2.3))
        self.assertGreater(v["ev"], 0.1)
        self.assertLessEqual(v["einsatz"], 5)

    def test_surebet_garantiert_gewinn(self):
        r = analysiere([spiel({"Pinnacle": (2.0, 3.5, 4.0), "X1": (2.3, 3.3, 3.8), "X2": (2.0, 4.0, 3.9),
                               "X3": (1.9, 3.3, 4.8), "X4": (1.95, 3.4, 3.7)})], **OPTS)
        s = r["surebets"][0]
        self.assertGreater(s["garantierter_gewinn"], 0)
        for v in s["verteilung"]:
            self.assertGreaterEqual(v["auszahlung"], s["gesamteinsatz"])

    def test_kontofilter(self):
        r = analysiere([spiel({"Pinnacle": (2.0, 3.5, 4.0), "X1": (2.3, 3.3, 3.8), "X2": (1.95, 3.4, 3.9),
                               "X3": (1.9, 3.3, 3.9), "X4": (1.95, 3.4, 3.7)})], **{**OPTS, "erlaubte_anbieter": {"X2"}})
        self.assertFalse([v for v in r["value_bets"] if v["anbieter"] != "X2"])

    def test_zu_wenige_anbieter_ignoriert(self):
        r = analysiere([spiel({"Pinnacle": (2.0, 3.5, 4.0), "X1": (2.5, 3.3, 3.8)})], **OPTS)
        self.assertEqual(r["value_bets"], [])

if __name__ == "__main__":
    unittest.main()
