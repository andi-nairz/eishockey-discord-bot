# Eishockey Community – Discord-Automatik

Postet automatisch in den Discord-Server **Eishockey Community**:

| Was | Wohin | Quelle |
|---|---|---|
| 📰 News pro Liga | `📰│<liga>-news` | Google News, hockey-news.info (ICE) |
| 📰 News pro Team | Team-Kanal | Google News |
| 🔁 Transfers (mit Eliteprospects-Link) | `🔁│transfers-gerüchte` | aus den News erkannt |
| 🎥 Highlights | Liga-News + Team-Kanal | YouTube (PENNY DEL, NHL, MySports, …) |
| 📅 Spielplan heute / Woche | `📅│<liga>-spielplan` + Team-Kanal | NHL-API, SofaScore |
| 🟢 Spielbeginn / 🏁 Endergebnis | `🏁│<liga>-ergebnisse` + Team-Kanal | NHL-API, SofaScore |
| 📊 Tabelle + Topscorer | `📊│<liga>-tabelle-statistiken` (angepinnt, wird aktualisiert) | NHL-API, SofaScore |

## Wo läuft das?
GitHub Actions, alle 30 Minuten (`.github/workflows/bot.yml`). Kein eigener PC nötig.

## Einrichtung
1. Repo → **Settings → Secrets and variables → Actions → New repository secret**
   Name: `DISCORD_TOKEN`, Wert: der Bot-Token aus dem Discord Developer Portal.
2. **Actions → Eishockey-Bot → Run workflow** zum ersten Test.

## Umzug auf einen anderen PC/Server
```
pip install -r requirements.txt
DISCORD_TOKEN=... python bot/main.py     # z. B. per Aufgabenplanung/cron alle 10–30 Minuten
```
`state/state.json` mitnehmen, damit nichts doppelt gepostet wird.

## Anpassen
`bot/config.json`: Ligen, Teams, Kanal-IDs, zusätzliche RSS-Feeds (`feeds`).
