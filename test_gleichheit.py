"""Prüft, dass die Browser-Analyse (static/analyse.js) genau wie analyse.py rechnet."""
import json
import shutil
import subprocess
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from analyse import analysiere

BASIS = Path(__file__).resolve().parent
JS = """
const {analysiere} = require(process.argv[1]);
const inp = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const o = inp.opts; o.erlaubte_anbieter = o.erlaubte_anbieter ? new Set(o.erlaubte_anbieter) : null;
process.stdout.write(JSON.stringify(analysiere(inp.events, o)));
"""


def gleich(a, b, pfad=""):
    if isinstance(a, float) or isinstance(b, float):
        assert isinstance(a, (int, float)) and isinstance(b, (int, float)), pfad
        assert abs(a - b) <= 0.011, f"{pfad}: {a} != {b}"
    elif isinstance(a, dict):
        assert set(a) == set(b), f"{pfad}: {sorted(set(a) ^ set(b))}"
        for k in a:
            gleich(a[k], b[k], f"{pfad}.{k}")
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), f"{pfad}: Länge {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            gleich(x, y, f"{pfad}[{i}]")
    else:
        assert a == b, f"{pfad}: {a!r} != {b!r}"


@unittest.skipUnless(shutil.which("node"), "Node.js nicht installiert")
class Gleichheit(unittest.TestCase):
    def vergleiche(self, events, **opts):
        basis = dict(einsatz_budget=250, kelly_anteil=0.5, max_anteil=0.1, min_value=0.0)
        basis.update(opts)
        py_opts = dict(basis)
        if py_opts.get("abrufzeit"):
            py_opts["abrufzeit"] = datetime.fromisoformat(py_opts["abrufzeit"])
        py_opts["erlaubte_anbieter"] = set(basis.get("erlaubte_anbieter") or []) or None
        py = json.loads(json.dumps(analysiere(events, **py_opts)))
        js_out = subprocess.run(["node", "-e", JS, str(BASIS / "static" / "analyse.js")],
                                input=json.dumps({"events": events, "opts": basis}),
                                capture_output=True, text=True, check=True).stdout
        js = json.loads(js_out)
        py.pop("zeitpunkt"); js.pop("zeitpunkt")
        gleich(py, js)
        return py

    def test_beispieldaten(self):
        events = json.loads((BASIS / "data" / "beispiel_bundesliga.json").read_text())
        r = self.vergleiche(events, auch_laufende=True)
        self.assertTrue(r["value_bets"] or r["surebets"])

    def test_mit_abrufzeit_und_kontofilter(self):
        events = json.loads((BASIS / "data" / "beispiel_bundesliga.json").read_text())
        verschiebung = timedelta(days=3650)  # Spiele in die Zukunft legen, damit der Zeitfilter greift
        for e in events:
            t = datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00")) + verschiebung
            e["commence_time"] = t.isoformat().replace("+00:00", "Z")
        abruf = max(m["last_update"] for e in events for b in e["bookmakers"] for m in b["markets"])
        self.vergleiche(events, abrufzeit=abruf.replace("Z", "+00:00"),
                        erlaubte_anbieter=["Tipico", "Betfair", "Winamax (DE)", "Unibet (NL)", "Betsson"])


if __name__ == "__main__":
    unittest.main()
