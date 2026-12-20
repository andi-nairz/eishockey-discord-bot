# Eiszeit 🧊🏒: Übergabe-Bericht (Stand 20.12.2026)

Dieser Bericht beschreibt alles, was am Discord-Server **Eiszeit 🧊🏒** gebaut wurde: Aufbau, Rollen, Bots, Datenquellen, Formeln, Betrieb und offene Punkte. Er ist für Admins gedacht, die mit einer eigenen KI weiterarbeiten. Diese Datei kann direkt an eine KI gegeben werden.

> **Sicherheit:** In diesem Dokument stehen keine Passwörter oder Tokens. Der Bot-Token liegt nur im Discord Developer Portal und als GitHub-Secret `DISCORD_TOKEN` im Repo. Das Repo ist öffentlich, deshalb gehört dort niemals ein Token, Webhook-Token oder Passwort hinein.

---

## 1. Eckdaten

| Was | Wert |
|---|---|
| Servername | `Eiszeit 🧊🏒` (vorher „Eishockey Community“) |
| Guild-ID | `1584237795222753472` |
| Besitzer | Andreas |
| Admins | Andreas, tsf (Discord `xtsf_`, ID `688499611110735994`, Rolle 👑 Admin) |
| Dauerhafter Einladungslink | https://discord.gg/nkYR2bCUrn (läuft nie ab) |
| Bot | „Hockeybot“ (Server-Spitzname „🏒 Hockeybot“), App-ID `1584238471193559093`, nicht öffentlich, Rechte: Administrator |
| Automatik-Code | GitHub-Repo `andi-nairz/eishockey-discord-bot` (öffentlich), läuft über GitHub Actions |
| Sprache | Deutsch, anfängerfreundlich, Kanäle mit Emojis |
| Ligen | DEL, DEL2, ICE Hockey League (AT), NHL, National League (CH), Swiss League (CH) |
| Teams | 98 Teams der Saison 2026/27: DEL 14, DEL2 14, ICE 14 (inkl. HC Milano), NHL 32, NL 14, SL 10 |

Discord-Community-Funktionen sind aktiv: Verifizierungsstufe 1, Filter für anstößige Inhalte, Regeln-Screening, Onboarding und Sprache Deutsch. Die Standard-Benachrichtigung des Servers ist „nur @Erwähnungen“.

---

## 2. Grundprinzip: Jeder sieht nur, was er gewählt hat

- Alles ist über **Rollen** gefiltert. `@everyone` sieht die Liga-Kategorien nicht.
- **Liga-Rolle** (z. B. „🇩🇪 DEL-Fan“): Damit sieht man die ganze Liga-Kategorie, also News, Transfers, Spielplan, Ergebnisse, Tabelle, Top-Spieler, Talk und Streams.
- **Team-Rolle** (98 Stück, Emoji + Teamname): Damit sieht man den eigenen Team-Kanal. Zusätzlich sieht man den **Liga-Talk, den Stream-Plan und die Stream-Sprachkanäle** der Liga, aus der das Team kommt. Wer also nur „Black Wings Linz“ wählt, kann im ICE-Talk mitreden.
- **Ping-Rollen** sind freiwillig: 🚨 Tor-Alarm, 🔔 Live-Ticker, 🔔 Transfer-News und 🔔 Highlights.
- Liga-Kanäle wie News, Ergebnisse oder Tabelle sind **schreibgeschützt**, dort postet nur der Bot. Mitreden kann man in den Talk-Kanälen.

### Rollen (IDs)
| Rolle | ID |
|---|---|
| 👑 Admin (Administrator) | 1584240266842218668 |
| 🛡️ Moderator | 1584240269040156705 |
| 🏒 Mitglied | 1584240274157076611 |
| 🔔 Live-Ticker (Ping bei Spielbeginn) | 1584240278435528775 |
| 🔔 Transfer-News | 1584240281975390372 |
| 🔔 Highlights | 1584240284621865030 |
| 🚨 Tor-Alarm | 1584264682900815942 |
| Liga-Rollen DEL / DEL2 / ICE / NHL / NL / SL | 1584240287306223769 / 1584240327840112640 / 1584240375541796884 / 1584240407964029072 / 1584240491682336859 / 1584240527736442901 |
| Team-Rollen | stehen in `bot/config.json` → `leagues.<LIGA>.teams[].role` |

---

## 3. Kanal-Struktur

**🏁 HIER STARTEN**
- 👋│willkommen: Willkommensgrafik, 3-Schritte-Anleitung und „Wo finde ich was?“
- 👋│neu-dabei: Systemkanal für Beitrittsmeldungen (ID 1584252981618942003), schreibgeschützt, damit #allgemein frei bleibt
- 📜│regeln: Regelgrafik und 10 Regeln
- 🎯│team-auswahl: Anleitung und **Team-Assistent** mit Klick-Buttons (siehe 5.2)
- 📢│ankündigungen (Ankündigungskanal)
- ❓│hilfe-und-fragen

**💬 COMMUNITY**
allgemein, vorstellung, eishockey-talk, highlights-clips, transfers-gerüchte (Plauderkanal für alle Ligen), tippspiel-umfragen, memes, stadion-fotos

**🔊 SPRACHKANÄLE**
Stammtisch, Spieltag-Talk 1 und 2, Watchparty, Stream 1 und 2, AFK

**Pro Liga eine Kategorie** (z. B. „🇩🇪 DEL“), immer gleich aufgebaut:
| Kanal | Inhalt | Wer schreibt |
|---|---|---|
| 📰│del-news | News (Ankündigungskanal) | Bot |
| 🔁│del-transfers | Transfers und Gerüchte mit Eliteprospects-Link | Bot |
| 📅│del-spielplan | Tagesplan ab 07:00 Uhr, montags Wochenplan | Bot |
| 🏁│del-ergebnisse | Live-Tafel, Spielbeginn, Endergebnisse | Bot |
| 📊│del-tabelle-statistiken | angepinnte Tabelle, wird laufend bearbeitet | Bot |
| ⭐│del-top-spieler | MVP, Torschütze, Vorlagengeber, Spieler des Spieltags | Bot |
| 💬│del-talk | Diskussion | Mitglieder |
| 📺│del-stream-plan | Stream-Termine | Mitglieder |
| 📺 DEL Stream 1/2 | Sprachkanäle für Bildschirmübertragung | Mitglieder |
| `<emoji>│<team>` | ein Kanal pro Team: News, Highlights, Spieltag, Tore, Ergebnisse | Bot |

Für Streams gibt es also zwei allgemeine Kanäle und pro Liga zwei weitere, jeweils nach Rolle gefiltert.

**🔒 SERVER-TEAM**: mod-chat und mod-log. mod-log ist der Kanal für Community-Updates von Discord.

Alle Kanal-IDs stehen in `bot/config.json`, unter `channels` für die allgemeinen Kanäle und unter `leagues.<LIGA>.channels` mit `news`, `tr`, `plan`, `res`, `stats`, `mvp`, `talk` und `stream`.

---

## 4. Beitritt (Onboarding und Regeln)

1. **Regeln akzeptieren**: Das ist in den Discord-Servereinstellungen unter „Zugriff“ eingestellt, mit 5 Kurzregeln. Der Beitrittsmodus ist „Nur auf Einladung“.
2. **Geführte Maske** (Discord-Onboarding) mit 3 Schritten direkt beim Beitreten:
   - Schritt 1 (Pflicht): 🏆 Welche Ligen? Vergibt die Liga-Rollen.
   - Schritt 2: 💬 Was möchtest du in der Community sehen? Highlights, Transfers, Tippspiel, Memes, Stadion-Fotos und Sprachkanäle. Hier werden Kanäle freigeschaltet, keine Rollen vergeben.
   - Schritt 3: 🔔 Pings, also Tor-Alarm, Live-Ticker, Transfer-News und Highlights.
3. **Standardkanäle** für alle: willkommen, neu-dabei, regeln, team-auswahl, ankündigungen, hilfe, allgemein, vorstellung und eishockey-talk.
4. Danach führt die Anleitung in **#team-auswahl** zum Team-Assistenten, um die Lieblingsteams anzuklicken. Zusätzlich gibt es 12 Team-Fragen unter „Kanäle & Rollen“.

**Discord-Grenzen, die man kennen muss:** Im Beitritt sind höchstens 4 Fragen möglich, pro Frage höchstens 12 Antworten und insgesamt höchstens 15 Fragen. Mit 3 Beitrittsfragen und 12 Team-Fragen ist das Limit von 15 schon erreicht. Das Onboarding wird über `PUT /guilds/{id}/onboarding` geändert. Dabei braucht jede Frage und jede Option eine `id`; für neue Einträge kann man eine zufällige Snowflake-Zahl nehmen.

---

## 5. Bots und Mechanismen

Alles läuft in **einem** Python-Prozess im GitHub-Repo `andi-nairz/eishockey-discord-bot`:

```
bot/main.py       Automatik: News, Transfers, Highlights, Spielplan, Ergebnisse, Tabellen, Top-Spieler, Live-Ticker
bot/assistant.py  Team-Assistent: Klick-Buttons und Auswahlmenüs (Discord-Gateway-Verbindung)
bot/config.json   alle IDs: Kanäle, Rollen, Ligen, Teams mit Alias-Namen, Quellen
state/state.json  Gedächtnis: was schon gepostet wurde, Nachrichten-IDs, Spielstände, Top-Spieler-Daten
assets/logo.png   Avatar für die Webhook-Absender
.github/workflows/bot.yml  Zeitplan und Start
```

### 5.1 Betrieb über GitHub Actions
- Der Workflow „Eishockey-Bot“ startet per Cron alle 20 Minuten. Wegen der `concurrency`-Gruppe `eishockey-bot` läuft immer nur ein Durchlauf gleichzeitig.
- Jeder Durchlauf dauert etwa 5,7 Stunden (`RUN_MINUTES: "340"`, Timeout 358 Min.). Danach startet automatisch der nächste.
- Im Durchlauf werden News, Tabellen, Spielpläne und Top-Spieler **alle 15 Minuten** aktualisiert, der **Live-Ticker jede Minute** (alle 3 Minuten, wenn kein Spiel läuft oder bald beginnt).
- `state/state.json` wird alle 5 Minuten und am Ende ins Repo committet („state update [skip ci]“).
- Das Repo ist **öffentlich**, weil GitHub Actions für öffentliche Repos kostenlos und unbegrenzt ist. Private Repos haben nur 2000 Minuten im Monat.
- **Neu starten**, z. B. nach Code-Änderungen: Den laufenden Run unter GitHub → Actions abbrechen und „Run workflow“ drücken. Per API geht das mit `POST /repos/andi-nairz/eishockey-discord-bot/actions/runs/{id}/cancel` und anschließend `POST .../actions/workflows/bot.yml/dispatches` mit `ref=main`.
- Beim Neustart ist der Bot etwa eine Minute offline. In dieser Zeit zeigen Klicks im Team-Assistenten „Interaktion fehlgeschlagen“.
- Ohne Token oder mit `DRY_RUN=1` läuft alles als Testlauf und postet nichts.
- **Umzug auf einen eigenen PC oder Server:** `pip install -r requirements.txt` und dann `DISCORD_TOKEN=... RUN_MINUTES=0 python bot/main.py`. Bei `RUN_MINUTES=0` gibt es nur einen Durchlauf, ohne Live-Schleife und ohne Assistent. Für Dauerbetrieb zum Beispiel `RUN_MINUTES=100000` setzen. Die Datei `state/state.json` muss mit umziehen.

### 5.2 Team-Assistent (`bot/assistant.py`)
- Verbindet sich per WebSocket mit dem Discord-Gateway (Paket `websocket-client`, Intent `GUILDS`) und läuft als Hintergrund-Thread im Actions-Durchlauf.
- Beim Start legt er die Panel-Nachricht in #team-auswahl an oder aktualisiert sie. Die Nachrichten-ID steht in `state.json` unter `assistant.panel`.
- Das Panel hat 6 Liga-Buttons sowie „🏆 Meine Ligen“, „🔔 Benachrichtigungen“ und „📋 Was habe ich gewählt?“.
- Ein Klick öffnet ein **nur für den Nutzer sichtbares** Auswahlmenü mit allen Teams der Liga; bereits gewählte Teams sind vorausgewählt. In der NHL gibt es zwei Menüs, weil Discord höchstens 25 Optionen pro Menü erlaubt.
- Nach dem Absenden vergibt oder entfernt der Bot die passenden Rollen per REST und zeigt die neue Auswahl mit Links zu den Team-Kanälen.
- Die Custom-IDs sind `ta:lg:<LIGA>`, `ta:leagues`, `ta:notif`, `ta:mine` und `ta:sel:<LIGA|LEAGUES|NOTIF>:<teil>`.

### 5.3 Absender-Namen (Webhooks)
- Neue Posts kommen über einen Webhook namens „Hockeybot“ pro Kanal, jeweils mit eigenem Anzeigenamen: 📰 Hockey-News, 🔁 Transfer-Ticker, 🎬 Highlights, 📅 Spielplan, 🚨 Live-Ticker, 🏁 Ergebnisse und 📊 Statistik.
- Die Webhook-Tokens werden **nur zur Laufzeit** abgefragt und nie gespeichert. Welche Nachrichten per Webhook kamen, steht in `state.msgs["hook:<id>"]`; nur solche Nachrichten werden über den Webhook-Endpunkt bearbeitet.
- Hinweis: Der Bot hat keinen Message-Content-Intent und kann deshalb Webhook-Nachrichten über den normalen Kanal-Endpunkt nicht lesen. Zum Lesen muss man `GET /webhooks/{id}/{token}/messages/{mid}` nutzen.

### 5.4 Was automatisch gepostet wird
| Funktion | Ablauf |
|---|---|
| **News** | RSS-Feeds pro Liga plus Google-News-RSS pro Liga, pro Team nur in den ersten 30 Minuten jeder Stunde. Team-Erkennung über Namen, Aliase und eindeutige Stichwörter, auch ohne Umlaute. Die Posts gehen in die Liga-News und in passende Team-Kanäle. |
| **Transfers** | Werden über eine Stichwortliste in News-Titeln erkannt (Wechsel, verpflichtet, signs, Gerüchte …). Die Posts gehen in **🔁│<liga>-transfers** mit Ping auf die Rolle Transfer-News. Immer dabei: ein **Eliteprospects-Link** pro erkanntem Spielernamen (`https://www.eliteprospects.com/search/player?q=Name`), wobei Positionswörter herausgefiltert werden. |
| **Highlights** | YouTube-RSS, gefiltert nach Wörtern wie highlight, tore, recap usw. Die Posts gehen in die Liga-News und in die Team-Kanäle. |
| **Spielplan** | Täglich ab 07:00 Uhr der Tagesplan, montags der Wochenplan. Team-Kanäle bekommen „📅 Heute ist Spieltag!“. |
| **Spielbeginn** | Post in den Ergebnis-Kanal mit Ping auf die Rolle Live-Ticker sowie in beide Team-Kanäle. |
| **Live-Tafel** | Eine Nachricht pro Liga und Tag im Ergebnis-Kanal, die jede Minute bearbeitet wird. Symbole: 🔴 live, ✅ beendet, ⏳ noch nicht begonnen. |
| **Tor-Alarm** | Wenn sich der Spielstand ändert, kommt „🚨 TOR für …“ in **beide Team-Kanäle**, mit Ping auf 🚨 Tor-Alarm. Den Ping bekommt nur, wer die Rolle Tor-Alarm hat **und** das Team gewählt hat, weil Discord Rollen-Pings nur an Leute schickt, die den Kanal sehen. |
| **Endergebnis** | Mit Dritteln (Europa) bzw. Torschützen (NHL), in die Liga und in beide Team-Kanäle. |
| **Tabelle** | Eine angepinnte Nachricht, die immer wieder bearbeitet wird. Bei LiveScore-Ligen kommen „Letzte Ergebnisse“ und „Nächste Spiele“ dazu. |
| **Top-Spieler** | Siehe Abschnitt 6. |

Schutzmechanismen:
- höchstens 120 Posts pro Durchlauf
- beim allerersten Lauf nur der neueste Eintrag pro Quelle
- bereits Gepostetes steht 21 Tage in `state.seen`

---

## 6. Formeln und Berechnungen

- **Tabelle der Europa-Ligen** (selbst berechnet aus allen beendeten Spielen der Saison):
  - Sieg nach regulärer Spielzeit = **3 Punkte**
  - Sieg nach Verlängerung oder Penaltyschießen = **2 Punkte**
  - Niederlage nach Verlängerung oder Penaltyschießen = **1 Punkt**
  - Niederlage nach regulärer Spielzeit = **0 Punkte**
  - Sortierung nach Punkten, dann Tordifferenz. Gezeigt werden Spiele, Punkte und Tordifferenz.
- **NHL-Tabelle**: offizielle Standings, sortiert nach Punkten, bei Gleichstand nach weniger Spielen.
- **Top-Spieler** (⭐-Kanäle):
  - **Punkte = Tore + Vorlagen**.
  - **MVP** ist der Spieler mit den meisten Punkten; bei Gleichstand gewinnt, wer mehr Tore hat.
  - **Bester Torschütze** = meiste Tore, **bester Vorlagengeber** = meiste Vorlagen.
  - **Spieler des Spieltags** = meiste Punkte an diesem Tag.
  - Dazu kommen Top-5-Listen für Punkte, Tore und Vorlagen.
  - **Europa:** Der Bot summiert alle Spielberichte der Saison selbst. Dazu ruft er für jedes beendete Spiel den LiveScore-Endpunkt `incidents/hockey/{Eid}` ab:
    - Die Perioden-Schlüssel 10, 11, 12 und 13 sind die drei Drittel und die Verlängerung. Ab 14 beginnt das Penaltyschießen, das nicht zählt.
    - Die Ereignis-Typen (`IT`) 63 und 64 sind die erste und zweite Vorlage, alles andere in der Torgruppe ist der Torschütze.
    - Bereits verarbeitete Spiele stehen in `state.mvp.<LIGA>.done`; pro Durchlauf kommen höchstens 80 neue dazu.
    - Gepostet wird, wenn alle Spiele des Tages beendet sind.
    - Weil es keine frei abrufbaren Spielerfotos gibt, nutzen diese Posts das **Teamlogo**.
  - **NHL:** offizielle API `skater-stats-leaders` mit **Spielerfotos**, ein Post täglich ab 09:00 Uhr.
  - Jeder Name verlinkt auf die Eliteprospects-Suche.
- **Tor-Erkennung im Live-Ticker:** Es wird der vorherige mit dem aktuellen Spielstand verglichen (`state.msgs["score:<liga>:<spiel>"]`). Steigt der Heim-Wert, hat das Heimteam getroffen, sonst das Gastteam.

---

## 7. Datenquellen

| Liga | Spiele, Ergebnisse, Tabelle, Live | News | Highlights |
|---|---|---|---|
| NHL | offizielle API `api-web.nhle.com`: `/v1/schedule`, `/v1/score/now`, `/v1/standings/now`, `/v1/gamecenter/{id}/landing`, `/v1/skater-stats-leaders/current` | Google News (en) | YouTube NHL |
| DEL, DEL2, ICE, NL, SL | LiveScore (inoffiziell): `prod-public-api.livescore.com/v1/api/app/stage/hockey/<pfad>/0?MD=1` für die Saison und `/date/hockey/YYYYMMDD/0?MD=1` für live. Felder: `Epr` (0 vor dem Spiel, 1 live, 2 beendet), `Tr1/Tr2` (Tore), `Tr1Pe1..3` (Drittel), `Esd` (Anstoß, UTC) | Google News (de); ICE zusätzlich **hockey-news.info** (Wunsch von Andreas) | YouTube PENNY DEL / MAGENTA SPORT, SpradeTV (DEL2), MySports (CH). Für die ICE gibt es keinen YouTube-Kanal. |

**Nicht nutzbar:**
- SofaScore blockt GitHub-Server (Fehler 403).
- Eliteprospects und eurohockey.com blocken automatische Abrufe (Cloudflare). Eliteprospects wird deshalb nur verlinkt.

---

## 8. Grafiken
Alle Grafiken liegen im Projektordner unter `grafiken/`:
- **Logo**: E-Sport-Wappen (`logo-emblem.png`) mit Schläger, Puck, Eissplittern und Stern
- **Animierte Version**: `logo-emblem-animiert.gif`. Wird erst mit **Server-Boost Stufe 1** nutzbar.
- **Banner** „EISZEIT – Die Eishockey-Community“ (`banner.png`, 1920×1080). Discord zeigt Banner erst ab **Boost Stufe 2**, den Einladungs-Hintergrund (`splash.png`) ab Stufe 1.
- **Kanalgrafiken**: `welcome.png`, `rules.png` und `roles.png` (1600×400), gepostet in willkommen, regeln und team-auswahl
- Farben: Dunkelblau `#0a1a36`/`#16407e`, Eisblau `#8fd0ff`, Rot `#e63946`. Schriften: Anton und Oswald.
- Andreas mag **keinen KI- oder Foto-Look**. Klare, dynamische Grafiken kommen besser an.

---

## 9. Offene Punkte und Ideen
- **Server-Entdeckung (Suche):** Dafür braucht der Server mindestens 1.000 Mitglieder, muss mindestens 8 Wochen alt sein (frühestens ab dem 14.02.2027) und für Moderatoren 2FA vorschreiben. Bis dahin läuft der Zugang über den Einladungslink.
- **Server-Boosts:** Für das animierte Logo und den Einladungs-Hintergrund braucht es Stufe 1, für das Banner Stufe 2.
- Wenn der Server deutlich größer wird, lohnt sich ein eigener 24/7-Host, z. B. Andreas' Reserve-PC. Dann gibt es keine Neustart-Lücke mehr.
- Für Europa fehlen Spielerfotos, weil es keine freie Quelle gibt.
- Mögliche nächste Schritte:
  - Tippspiel automatisieren
  - Auto-Moderation feiner einstellen
  - Willkommens-DM verschicken (braucht den privilegierten Intent „Server Members“ im Developer Portal)

## 10. Sicherheit
- **Bot-Token** steht nur im Discord Developer Portal und im GitHub-Secret `DISCORD_TOKEN`. Token tauschen: Developer Portal → Bot → Reset Token, dann GitHub-Secret aktualisieren und Workflow neu starten.
- Nie ein Token, Webhook-Token oder Passwort in das öffentliche Repo committen.
- Moderations-Kanäle (mod-chat, mod-log) sind nur für das Server-Team sichtbar.
