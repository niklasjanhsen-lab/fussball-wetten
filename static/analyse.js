// Quoten-Analyse im Browser – 1:1-Übertragung von analyse.py (test_gleichheit.py prüft, dass beide gleich rechnen).
(function (root) {
  const BOERSEN_PROVISION = { betfair_ex_eu: 0.05, betfair_ex_uk: 0.05, matchbook: 0.02 };
  const REFERENZ_BUCHMACHER = 'pinnacle';
  const MARKT_NAMEN = { h2h: 'Spielausgang (1X2)', totals: 'Über/Unter Tore' };
  const MAX_QUOTEN_ALTER_MIN = 60;

  const r = (x, n) => { const f = 10 ** n; return Math.round((x + Number.EPSILON * Math.sign(x)) * f) / f; };
  const effektiveQuote = (key, q) => 1 + (q - 1) * (1 - (BOERSEN_PROVISION[key] || 0));
  const median = a => { const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

  function ohneMarge(quoten) {
    const roh = {};
    for (const [k, v] of Object.entries(quoten)) if (v && v > 1) roh[k] = 1 / v;
    const summe = Object.values(roh).reduce((a, b) => a + b, 0);
    const out = {};
    for (const [k, p] of Object.entries(roh)) out[k] = p / summe;
    return out;
  }

  function zuAlt(iso, referenz) {
    if (!iso) return false;
    const t = Date.parse(iso);
    if (isNaN(t)) return false;
    return (referenz - t) / 1000 > MAX_QUOTEN_ALTER_MIN * 60;
  }

  // Map-Schlüssel: "markt|linie"
  function maerkteSammeln(event, referenz) {
    const maerkte = new Map();
    for (const bm of event.bookmakers || []) {
      for (const m of bm.markets || []) {
        if (!(m.key in MARKT_NAMEN)) continue;
        const upd = m.last_update || bm.last_update;
        if (referenz && zuAlt(upd, referenz)) continue;
        const nachLinie = new Map();
        for (const o of m.outcomes || []) {
          const linie = o.point ?? null;
          if (!nachLinie.has(linie)) nachLinie.set(linie, {});
          nachLinie.get(linie)[o.name] = Number(o.price);
        }
        for (const [linie, quoten] of nachLinie) {
          const k = m.key + '|' + linie;
          if (!maerkte.has(k)) maerkte.set(k, { markt: m.key, linie, anbieter: new Map() });
          maerkte.get(k).anbieter.set(bm.key, { titel: bm.title, update: upd, quoten });
        }
      }
    }
    return maerkte;
  }

  function faireWahrscheinlichkeiten(anbieter, ausgaenge) {
    const vollst = [...anbieter].filter(([, v]) => ausgaenge.every(a => a in v.quoten));
    const ref = vollst.find(([k]) => k === REFERENZ_BUCHMACHER);
    if (ref) return [ohneMarge(ref[1].quoten), 'Pinnacle (margenbereinigt)'];
    if (vollst.length < 3) return [null, null];
    const probs = vollst.map(([, v]) => ohneMarge(v.quoten));
    const med = {};
    for (const a of ausgaenge) med[a] = median(probs.map(p => p[a]));
    const summe = Object.values(med).reduce((x, y) => x + y, 0);
    for (const a of ausgaenge) med[a] /= summe;
    return [med, `Marktkonsens (${vollst.length} Anbieter)`];
  }

  function ausgangLabel(markt, linie, a, heim, gast) {
    if (markt === 'h2h') {
      if (a === 'Draw') return 'Unentschieden (X)';
      if (a === heim) return `Sieg ${heim} (1)`;
      if (a === gast) return `Sieg ${gast} (2)`;
      return a;
    }
    if (markt === 'totals') return `${a === 'Over' ? 'Über' : 'Unter'} ${linie} Tore`;
    return a;
  }

  // Python vergleicht Tupel (eff, roh, key, titel) lexikografisch – gleiche Reihenfolge hier.
  const tupelGroesser = (x, y) => { for (let i = 0; i < x.length; i++) { if (x[i] > y[i]) return true; if (x[i] < y[i]) return false; } return false; };

  function analysiereSpiel(event, o) {
    const heim = event.home_team, gast = event.away_team;
    const erg = {
      id: event.id, liga: event.sport_title || '', liga_key: event.sport_key || '', heim, gast,
      anstoss: event.commence_time, anbieter_anzahl: (event.bookmakers || []).length,
      anbieter: [...new Set((event.bookmakers || []).map(b => b.title))].sort(),
      maerkte: [], value_bets: [], surebets: [], tipp: null,
    };
    const minAnbieter = o.min_anbieter ?? 5;
    for (const { markt, linie, anbieter: alle } of maerkteSammeln(event, o.referenz).values()) {
      const ausgaenge = [...new Set([...alle.values()].flatMap(v => Object.keys(v.quoten)))].sort();
      if (markt === 'h2h' && ausgaenge.length !== 3) continue;
      if (markt === 'totals' && ausgaenge.length !== 2) continue;
      if (alle.size < minAnbieter) continue;
      const [fair, quelle] = faireWahrscheinlichkeiten(alle, ausgaenge);
      if (!fair) continue;

      const nutzbar = [...alle].filter(([, v]) => !o.erlaubte_anbieter || o.erlaubte_anbieter.has(v.titel));
      const beste = {};
      for (const a of ausgaenge) {
        let best = null;
        for (const [k, v] of nutzbar) {
          if (!(a in v.quoten)) continue;
          const t = [effektiveQuote(k, v.quoten[a]), v.quoten[a], k, v.titel];
          if (!best || tupelGroesser(t, best)) best = t;
        }
        if (best) beste[a] = { quote: best[1], effektiv: r(best[0], 3), anbieter: best[3], anbieter_key: best[2] };
      }

      const zeilen = [];
      for (const a of ausgaenge) {
        const liste = [...alle.values()].filter(v => a in v.quoten).map(v => [v.titel, v.quoten[a]]);
        liste.sort((x, y) => y[1] - x[1]); // stabil wie Python sorted(key=-quote)
        const b = beste[a];
        const ev = b ? fair[a] * b.effektiv - 1 : null;
        const label = ausgangLabel(markt, linie, a, heim, gast);
        zeilen.push({ ausgang: a, label, fair_prob: r(fair[a], 4), faire_quote: r(1 / fair[a], 2), beste: b || null,
                      ev: ev !== null ? r(ev, 4) : null, alle_quoten: liste });
        if (b && ev !== null && ev >= o.min_value) {
          const bq = b.effektiv - 1;
          const kelly = (bq * fair[a] - (1 - fair[a])) / bq;
          const anteil = Math.max(0, Math.min(kelly * o.kelly_anteil, o.max_anteil));
          const einsatz = r(o.einsatz_budget * anteil, 2);
          if (einsatz >= 1) erg.value_bets.push({
            markt: MARKT_NAMEN[markt], linie, label, anbieter: b.anbieter, quote: b.quote, faire_quote: r(1 / fair[a], 2),
            fair_prob: r(fair[a], 4), ev: r(ev, 4), einsatz, erwarteter_gewinn: r(einsatz * ev, 2),
            moeglicher_gewinn: r(einsatz * (b.effektiv - 1), 2), quelle, anzahl_quoten: liste.length,
          });
        }
      }

      if (Object.keys(beste).length === ausgaenge.length) {
        const summe = ausgaenge.reduce((s, a) => s + 1 / beste[a].effektiv, 0);
        if (summe < 1) {
          const verteilung = ausgaenge.map(a => {
            const e = r(o.einsatz_budget * (1 / beste[a].effektiv) / summe, 2);
            return { label: ausgangLabel(markt, linie, a, heim, gast), anbieter: beste[a].anbieter, quote: beste[a].quote,
                     einsatz: e, auszahlung: r(e * beste[a].effektiv, 2) };
          });
          const gesamt = verteilung.reduce((s, v) => s + v.einsatz, 0);
          erg.surebets.push({ markt: MARKT_NAMEN[markt], linie, rendite: r(1 / summe - 1, 4), gesamteinsatz: r(gesamt, 2),
            garantierter_gewinn: r(Math.min(...verteilung.map(v => v.auszahlung)) - gesamt, 2), verteilung });
        }
      }

      erg.maerkte.push({ markt: MARKT_NAMEN[markt], markt_key: markt, linie, quelle, anbieter_anzahl: alle.size, zeilen });
      if (markt === 'h2h') {
        let fav = zeilen[0];
        for (const z of zeilen) if (z.fair_prob > fav.fair_prob) fav = z;
        if (fav.beste) erg.tipp = { label: fav.label, wahrscheinlichkeit: fav.fair_prob, anbieter: fav.beste.anbieter,
                                    quote: fav.beste.quote, ev: fav.ev };
      }
    }
    const sortKey = m => [m.markt_key !== 'h2h' ? 1 : 0, m.linie || 0];
    erg.maerkte.sort((a, b) => { const x = sortKey(a), y = sortKey(b); return x[0] - y[0] || x[1] - y[1]; });
    erg.value_bets.sort((a, b) => b.ev - a.ev);
    erg.surebets.sort((a, b) => b.rendite - a.rendite);
    return erg;
  }

  // opts: einsatz_budget, kelly_anteil, max_anteil, min_value, erlaubte_anbieter (Set|null), abrufzeit (ISO|null), auch_laufende
  function analysiere(events, opts) {
    const jetzt = opts.jetzt ? Date.parse(opts.jetzt) : Date.now();
    const referenz = opts.auch_laufende ? null : (opts.abrufzeit ? Date.parse(opts.abrufzeit) : jetzt);
    const spiele = [];
    for (const ev of events) {
      const anstoss = Date.parse(ev.commence_time);
      if (isNaN(anstoss)) continue;
      if (anstoss <= jetzt && !opts.auch_laufende) continue;
      spiele.push(analysiereSpiel(ev, { ...opts, referenz }));
    }
    spiele.sort((a, b) => (a.anstoss < b.anstoss ? -1 : a.anstoss > b.anstoss ? 1 : 0));
    const mit = (s, v) => ({ ...v, spiel: `${s.heim} – ${s.gast}`, liga: s.liga, anstoss: s.anstoss });
    const value = spiele.flatMap(s => s.value_bets.map(v => mit(s, v))).sort((a, b) => b.ev - a.ev);
    const sure = spiele.flatMap(s => s.surebets.map(v => mit(s, v))).sort((a, b) => b.rendite - a.rendite);
    const anbieter = [...new Set(spiele.flatMap(s => s.anbieter))].sort();
    return { spiele, value_bets: value, surebets: sure, anbieter, zeitpunkt: new Date(jetzt).toISOString() };
  }

  root.Analyse = { analysiere };
  if (typeof module !== 'undefined') module.exports = { analysiere };
})(typeof window !== 'undefined' ? window : globalThis);
