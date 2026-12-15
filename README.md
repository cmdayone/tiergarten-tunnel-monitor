# Tiergartentunnel (B96) Monitor

Ueberwacht den [Bluesky-Feed von VIZ Berlin](https://bsky.app/profile/vizberlin.bsky.social) auf Meldungen zum Tiergartentunnel und sendet Push-Benachrichtigungen ueber [ntfy.sh](https://ntfy.sh).

## Setup

### 1. GitHub Repo erstellen

```bash
cd tiergarten-tunnel-monitor
git init
git add .
git commit -m "Initial commit: Tiergartentunnel monitor"
```

Erstelle ein neues Repo auf GitHub und pushe:

```bash
gh repo create tiergarten-tunnel-monitor --private --source=. --push
```

### 2. GitHub Secret setzen

```bash
gh secret set NTFY_TOPIC --body "<dein-zufaelliges-topic>"
```

(Oder ueber GitHub UI: Settings > Secrets and variables > Actions > New repository secret)

### 3. Fertig

Der Workflow laeuft automatisch:
- Alle 15 Minuten (Minute 7, 22, 37, 52), rund um die Uhr
- **Manuell**: ueber "Run workflow" im Actions-Tab

### 4. ntfy.sh Benachrichtigungen empfangen

Installiere die [ntfy App](https://ntfy.sh) und abonniere das Topic:
```
<dein-zufaelliges-topic>
```

## Lokal testen

```bash
pip install -r requirements.txt
python monitor.py
```

## Anpassen

Variablen in `monitor.py`:
- `ACTOR` - Bluesky-Account zum Ueberwachen
- `TIME_WINDOW_MINUTES` - Zeitfenster fuer relevante Posts (Standard: 70 Min)
- `KEYWORDS_*` - Suchbegriffe fuer Tunnel/Sperrung/Oeffnung
# tiergartentunner-monitor
