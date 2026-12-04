# ⚽ Fußball-Wett-Tipps

Vergleicht die Fußball-Quoten von über 20 Buchmachern (u. a. Tipico, Winamax, Betfair, Unibet, Betsson, 888sport, LeoVegas, 1xBet, Pinnacle) und sagt konkret:
**„Setze X € auf Y bei Anbieter Z zur Quote Q“.**

- **Value-Bets:** Quote liegt über der fairen Quote (aus margenbereinigten Pinnacle-Quoten oder dem Marktkonsens). Der Einsatz folgt dem Kelly-Kriterium (¼-Kelly, höchstens 5 % des Budgets).
- **Surebets:** Das Budget wird so auf alle Ausgänge bei verschiedenen Anbietern verteilt, dass bei jedem Ergebnis Gewinn entsteht.
- **Alle Spiele:** Quotentabelle aller Anbieter, beste Quote je Ausgang und Tipp (wahrscheinlichster Ausgang).
- Märkte: 1X2 und Über/Unter-Tore. Ligen: Bundesliga, 2. und 3. Liga, Premier League, La Liga, Serie A, Ligue 1, Champions League und weitere.
- Filter „Meine Buchmacher-Konten“: Empfehlungen nur für Anbieter, bei denen du ein Konto hast.

## Auf GitHub

### Variante 1: GitHub Pages, automatisch täglich aktualisiert
1. **Settings → Secrets and variables → Actions → New repository secret**, Name `ODDS_API_KEY`, als Wert deinen Schlüssel von the-odds-api.com.
2. **Settings → Pages → Build and deployment → Source: „GitHub Actions“**.
3. **Actions → „Quoten laden & Seite veröffentlichen“ → Run workflow**. Danach läuft es täglich um 11:17 Uhr (MEZ) von selbst.
4. Die Seite erscheint unter `https://<benutzer>.github.io/fussball-wetten/`.

Die Rechnung (Budget, Anbieter-Filter, Mindest-Vorteil) läuft im Browser, der API-Schlüssel bleibt geheim in GitHub.
Andere Ligen: Repository-Variable `LIGEN` anlegen (Settings → Secrets and variables → Actions → Variables), z. B. `soccer_germany_bundesliga,soccer_epl`.

> Mit einem kostenlosen GitHub-Konto ist eine Pages-Seite öffentlich, also für jeden mit dem Link sichtbar. Für Pages muss das Repository dort außerdem öffentlich sein.

### Variante 2: Codespaces, Live-Quoten auf Knopfdruck
1. Einmalig unter **github.com/settings/codespaces → New secret** `ODDS_API_KEY` anlegen und dieses Repository freigeben.
2. Im Repository **Code → Codespaces → Create codespace on main**.
3. Die App startet automatisch und öffnet sich im Browser. Ohne Secret startet der Demo-Modus.

Gratis-Kontingent: 60 Stunden pro Monat. Der Codespace stoppt nach 30 Minuten Inaktivität.

**Kontingent der Odds API:** Die Action verbraucht mit 7 Ligen ca. 14 Anfragen pro Tag, also etwa 430 im Monat. Beide Varianten teilen sich die 500 Gratis-Anfragen. Wer den Codespace viel nutzt, sollte die Ligenzahl über `LIGEN` verkleinern.

## Lokal starten
Nur Python 3.9+ nötig, keine Zusatzpakete.

```bash
# kostenlosen Key holen: https://the-odds-api.com (500 Anfragen/Monat gratis)
export ODDS_API_KEY=dein_key
python3 app.py                 # Web-App: http://localhost:8000
python3 app.py --cli           # Ausgabe in der Konsole
python3 app.py --demo          # ohne Key, mit gespeicherten Beispielquoten
python3 -m unittest -v         # Tests (inkl. Abgleich Python ↔ Browser-Rechnung, braucht Node.js)
```

Kontingent: Jede geladene Liga kostet 2 Anfragen (Region eu, Märkte 1X2 und Über/Unter). Die Ergebnisse werden 15 Minuten zwischengespeichert, „Neu laden“ umgeht den Zwischenspeicher.

## Grenzen (ehrlich)
- Keine Wette ist sicher. Value-Bets lohnen sich nur im Schnitt über viele Wetten, einzelne gehen oft verloren.
- Surebets verschwinden oft nach Minuten. Quoten vor dem Wetten beim Anbieter prüfen. Wer regelmäßig Surebets oder Value-Bets spielt, wird von Buchmachern häufig limitiert.
- Die deutsche Wettsteuer von 5,3 % ist nicht eingerechnet. Bei Börsen (Betfair, Matchbook) ist die Provision eingerechnet.
- Viele aufgeführte Anbieter (z. B. 1xBet, Unibet SE/FR, PMU) sind in Deutschland nicht lizenziert. In Deutschland nur bei Anbietern auf der GGL-Whitelist wetten.
- 18+. Hilfe: BZgA 0800 1 37 27 00 · check-dein-spiel.de
