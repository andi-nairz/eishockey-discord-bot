"""Eiszeit (Eishockey-Discord) – Automatik.

Läuft alle 30 Minuten (GitHub Actions, siehe .github/workflows/bot.yml) oder
überall sonst mit:  DISCORD_TOKEN=... python bot/main.py

Holt News (RSS), Highlights (YouTube-RSS), Spielpläne, Ergebnisse und Tabellen
und postet sie in die passenden Liga- und Team-Kanäle. Was schon gepostet wurde,
merkt sich der Bot in state/state.json.
"""
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "bot", "config.json"), encoding="utf-8"))
STATE_FILE = os.path.join(ROOT, "state", "state.json")
TZ = ZoneInfo("Europe/Berlin")
API = "https://discord.com/api/v10"
TOKEN = os.environ.get("DISCORD_TOKEN", "")
DRY = os.environ.get("DRY_RUN") == "1" or not TOKEN  # ohne Token nur Testlauf (nichts posten)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
NOW = datetime.now(timezone.utc)
MAX_POSTS_PER_RUN = 120         # Schutz vor Spam
FIRST_RUN_ITEMS = 1             # beim allerersten Lauf nur der neueste Eintrag je Quelle
posted = 0
log_lines = []


def log(*a):
    s = " ".join(str(x) for x in a)
    log_lines.append(s)
    print(s, flush=True)


# ---------------------------------------------------------------- state
def load_state():
    try:
        return json.load(open(STATE_FILE, encoding="utf-8"))
    except Exception:
        return {}


S = load_state()
S.setdefault("seen", {})          # key -> timestamp
S.setdefault("games", {})         # game key -> status already posted
S.setdefault("msgs", {})          # key -> discord message id (for edits)
S.setdefault("daily", {})         # key -> date string
S.setdefault("yt", {})            # handle -> channel id
FIRST_RUN = not S.get("initialized")


def save_state():
    cutoff = (NOW - timedelta(days=21)).timestamp()
    S["seen"] = {k: v for k, v in S["seen"].items() if v > cutoff}
    S["games"] = {k: v for k, v in S["games"].items() if v.get("t", 0) > cutoff}
    S["initialized"] = True
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(S, f, ensure_ascii=False, indent=0, sort_keys=True)


def seen(key):
    return key in S["seen"]


def mark(key):
    S["seen"][key] = NOW.timestamp()


# ---------------------------------------------------------------- discord
def dapi(method, path, body=None):
    if DRY:
        log("DRY", method, path, json.dumps(body, ensure_ascii=False)[:200] if body else "")
        return {"id": "dry"}
    for _ in range(6):
        r = requests.request(method, API + path, json=body, timeout=30,
                             headers={"Authorization": "Bot " + TOKEN,
                                      "User-Agent": "DiscordBot (https://github.com, 1.0) EishockeyCommunity"})
        if r.status_code == 429:
            time.sleep(float(r.json().get("retry_after", 1)) + 0.3)
            continue
        if r.status_code >= 400:
            log("Discord-Fehler", r.status_code, path, r.text[:300])
            return None
        return r.json() if r.text else {}
    return None


def full():
    return posted >= MAX_POSTS_PER_RUN


# Absender-Namen je Bereich (per Webhook), damit man sofort sieht, worum es geht
NAMES = {
    "news": "📰 Hockey-News",
    "transfer": "🔁 Transfer-Ticker",
    "highlights": "🎬 Highlights",
    "plan": "📅 Spielplan",
    "live": "🚨 Live-Ticker",
    "result": "🏁 Ergebnisse",
    "stats": "📊 Statistik",
}
AVATAR = "https://raw.githubusercontent.com/andi-nairz/eishockey-discord-bot/main/assets/logo.png"
HOOKS = {}   # channel -> (id, token); nur im Speicher, nie in state.json (Repo ist öffentlich)


def hook(channel):
    if channel in HOOKS:
        return HOOKS[channel]
    HOOKS[channel] = None
    hs = dapi("GET", f"/channels/{channel}/webhooks") or []
    h = next((x for x in hs if isinstance(x, dict) and x.get("name") == "Hockeybot" and x.get("token")), None)
    if not h:
        h = dapi("POST", f"/channels/{channel}/webhooks", {"name": "Hockeybot"})
    if h and h.get("token"):
        HOOKS[channel] = (h["id"], h["token"])
    return HOOKS[channel]


def send(channel, content=None, embed=None, kind=None, embeds=None):
    global posted
    if full():
        return None
    body = {"allowed_mentions": {"parse": ["roles"]}}
    if content:
        body["content"] = content[:2000]
    if embed:
        body["embeds"] = [embed]
    if embeds:
        body["embeds"] = embeds[:10]
    m = None
    h = hook(channel) if (kind and not DRY) else None
    if h:
        m = dapi("POST", f"/webhooks/{h[0]}/{h[1]}?wait=true",
                 dict(body, username=NAMES.get(kind, "Hockeybot"), avatar_url=AVATAR))
        if m:
            m["_hook"] = True
    if not m:
        m = dapi("POST", f"/channels/{channel}/messages", body)
    if m:
        posted += 1
    return m


def edit(channel, mid, body):
    """Nachricht bearbeiten – egal ob vom Bot selbst oder per Webhook gepostet."""
    h = HOOKS.get(channel) if channel in HOOKS else hook(channel)
    if h and str(S["msgs"].get("hook:" + mid)) == "1":
        return dapi("PATCH", f"/webhooks/{h[0]}/{h[1]}/messages/{mid}", body)
    return dapi("PATCH", f"/channels/{channel}/messages/{mid}", body)


def remember_hook(m):
    if m and m.get("_hook") and m.get("id"):
        S["msgs"]["hook:" + m["id"]] = 1


def upsert(key, channel, embed, kind="stats"):
    """Eine feste Nachricht pro Kanal pflegen (z. B. Tabelle) statt immer neu zu posten."""
    mid = S["msgs"].get(key)
    if mid:
        r = edit(channel, mid, {"embeds": [embed]})
        if r:
            return
    m = send(channel, embed=embed, kind=kind)
    if m and m.get("id"):
        remember_hook(m)
        S["msgs"][key] = m["id"]
        dapi("PUT", f"/channels/{channel}/pins/{m['id']}")


# ---------------------------------------------------------------- helpers
def norm(s):
    s = (s or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


STOP = {"ec", "ehc", "hc", "sc", "ev", "erc", "eg", "hk", "fc", "ftc", "the", "av19", "twk", "hcb", "de"}
TEAMS = []  # (league, team)
for lk, lg in CFG["leagues"].items():
    for t in lg["teams"]:
        words = [w for w in norm(t["name"]).split() if w not in STOP and len(w) > 2]
        keys = {norm(t["name"])} | {norm(a) for a in t.get("aliases", [])}
        # eindeutige Kurzformen, z. B. "Mannheim", "Haie", "Kraken"
        keys |= {w for w in words if len(w) >= 4}
        TEAMS.append((lk, t, keys))
# Wörter, die in mehreren Teamnamen vorkommen, sind nicht eindeutig
from collections import Counter
_cnt = Counter(k for _, _, ks in TEAMS for k in ks)
TEAMS = [(lk, t, {k for k in ks if _cnt[k] == 1 or k == norm(t["name"])}) for lk, t, ks in TEAMS]
GENERIC = {"tigers", "lions", "capitals", "panther", "pinguine", "eisbaeren", "devils", "red bull", "stars",
           "wings", "kings", "wild", "blues", "jets", "flames", "sharks", "haie", "loewen", "indians"}


def find_teams(text, league=None):
    n = " " + norm(text) + " " + norm(unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()) + " "
    out = []
    for lk, t, keys in TEAMS:
        if league and lk != league:
            continue
        for k in keys:
            if k in GENERIC and k != norm(t["name"]):
                continue
            if f" {k} " in n:
                out.append((lk, t))
                break
    return out


def get(url, **kw):
    try:
        r = requests.get(url, headers=kw.pop("headers", UA), timeout=25, **kw)
        if r.status_code != 200:
            log("HTTP", r.status_code, url[:120])
            return None
        return r
    except Exception as e:
        log("Fehler", url[:120], e)
        return None


def parse_feed(xml_text):
    items = []
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return items
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
          "media": "http://search.yahoo.com/mrss/"}
    for it in root.iter("item"):
        items.append({"title": html.unescape(it.findtext("title") or "").strip(),
                      "link": (it.findtext("link") or "").strip(),
                      "id": (it.findtext("guid") or it.findtext("link") or "").strip(),
                      "date": it.findtext("pubDate") or "",
                      "source": (it.find("source").text if it.find("source") is not None else ""),
                      "desc": re.sub("<[^>]+>", "", html.unescape(it.findtext("description") or ""))[:300]})
    for e in root.findall("a:entry", ns):
        link = e.find("a:link", ns)
        items.append({"title": html.unescape(e.findtext("a:title", "", ns)).strip(),
                      "link": link.get("href") if link is not None else "",
                      "id": e.findtext("yt:videoId", "", ns) or e.findtext("a:id", "", ns),
                      "date": e.findtext("a:published", "", ns),
                      "source": "", "desc": "",
                      "thumb": (e.find("media:group/media:thumbnail", ns).get("url")
                                if e.find("media:group/media:thumbnail", ns) is not None else None)})
    return items


def fresh(items, n_default=8):
    return items[:FIRST_RUN_ITEMS] if FIRST_RUN else items[:n_default]


# ---------------------------------------------------------------- transfers
TRANSFER_WORDS = ["transfer", "verpflichtet", "verpflichtung", "wechselt", "wechsel", "unterschreibt",
                  "verlaengert", "vertrag", "neuzugang", "abgang", "holt ", "trennt sich", "signs", "signed",
                  "trade", "traded", "acquire", "acquired", "waivers", "extension", "contract", "geruecht"]
NAME_RE = re.compile(r"\b([A-ZÄÖÜ][a-zäöüéèáíóúçšžćčñ'\-]+(?:\s+(?:van|von|de|der|af)\s+)?\s+[A-ZÄÖÜ][a-zäöüéèáíóúçšžćčñ'\-]{2,})\b")
NOT_NAMES = set(norm(t["name"]) for _, t, _ in TEAMS) | {"red bull", "ice hockey", "hockey league", "national league",
                                                       "swiss league", "penny del", "stanley cup"}


def is_transfer(title):
    n = " " + norm(title) + " "
    return any((" " + norm(w).strip() + " ") in n or norm(w) in n for w in TRANSFER_WORDS)


def ep_links(title):
    links = []
    for m in NAME_RE.finditer(title):
        name = m.group(1)
        if norm(name) in NOT_NAMES or any(norm(name) in k for _, _, ks in TEAMS for k in ks):
            continue
        if any(norm(w) in {"der", "die", "das", "und", "mit", "nach", "the", "for", "new", "stuermer", "verteidiger",
                            "torhueter", "goalie", "angreifer", "center", "trainer", "coach", "kapitaen",
                            "forward", "defenseman", "goaltender", "neuer", "neuzugang"} for w in name.split()):
            continue
        q = urllib.parse.quote(name)
        links.append(f"[{name} auf Eliteprospects](https://www.eliteprospects.com/search/player?q={q})")
        if len(links) >= 3:
            break
    return links


# ---------------------------------------------------------------- news
def google_news(query, lang):
    if lang == "en":
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}+when:2d&hl=en-US&gl=US&ceid=US:en"
    else:
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}+when:2d&hl=de&gl=DE&ceid=DE:de"
    time.sleep(0.6)
    r = get(url)
    if r is None:
        time.sleep(5)
        r = get(url)
    return parse_feed(r.text) if r else []


def news_embed(item, color, league, team=None):
    title = item["title"]
    src = item.get("source") or ""
    if src and title.endswith(" - " + src):
        title = title[: -len(src) - 3]
    e = {"title": title[:250], "url": item["link"], "color": color,
         "footer": {"text": f"{league['flag']} {league['name']}" + (f" · {team['name']}" if team else "") +
                    (f" · Quelle: {src}" if src else "")}}
    if item.get("desc") and not item["link"].startswith("https://news.google.com"):
        e["description"] = item["desc"][:280]
    return e


def run_news():
    for lk, lg in CFG["leagues"].items():
        lcolor = 0x1D6FB8
        # 1) Liga-Feeds (z. B. hockey-news.info für die ICE) + Google News zur Liga
        items = []
        for f in lg.get("feeds", []):
            r = get(f)
            if r:
                items += [dict(i, source=i.get("source") or urllib.parse.urlparse(f).netloc.replace("www.", ""))
                          for i in parse_feed(r.text)]
        q = {"DEL": '"PENNY DEL" OR "DEL" Eishockey', "DEL2": "DEL2 Eishockey", "ICE": '"ICE Hockey League" OR ICEHL',
             "NHL": "NHL", "NL": '"National League" Eishockey', "SL": '"Swiss League" Eishockey'}[lk]
        items += google_news(q, lg["news_lang"])
        for it in fresh(items, 10):
            if full():
                return
            key = "n:" + (it["link"] or it["title"])
            tkey = "t:" + norm(it["title"])[:80]
            if seen(key) or seen(tkey):
                continue
            mark(key); mark(tkey)
            send(lg["channels"]["news"], embed=news_embed(it, lcolor, lg), kind="news")
            for tlk, t in find_teams(it["title"], lk):
                send(t["channel"], embed=news_embed(it, int(t["color"][1:], 16), lg, t), kind="news")
            post_transfer(it, lg)
        # 2) Team-News über Google News (nur jede volle Stunde, spart GitHub-Minuten)
        if NOW.minute >= 30 and not FIRST_RUN and os.environ.get("ALL_NEWS") != "1":
            continue
        for t in lg["teams"]:
            q = f'"{t["name"]}"' + ("" if lk == "NHL" else " Eishockey")
            for it in fresh(google_news(q, lg["news_lang"]), 5):
                if full():
                    return
                key = "n:" + it["link"]
                tkey = "t:" + norm(it["title"])[:80]
                tk = f"{tkey}:{t['slug']}"
                if seen(key + t["slug"]) or seen(tk):
                    continue
                mark(key + t["slug"]); mark(tk)
                send(t["channel"], embed=news_embed(it, int(t["color"][1:], 16), lg, t), kind="news")
                post_transfer(it, lg)


def post_transfer(it, lg):
    if not is_transfer(it["title"]):
        return
    key = "tr:" + norm(it["title"])[:80]
    if seen(key):
        return
    mark(key)
    links = ep_links(it["title"])
    e = news_embed(it, 0xF59E0B, lg)
    e["title"] = "🔁 " + e["title"]
    e["description"] = ("👤 " + " · ".join(links)) if links else "👤 Spielerprofil: [Eliteprospects-Suche](https://www.eliteprospects.com/search)"
    role = CFG["roles"].get("transfer")
    # Transfer-Meldungen pro Liga (Fallback: allgemeiner Transfer-Kanal)
    send(lg["channels"].get("tr") or CFG["channels"]["tr"], content=f"<@&{role}>" if role else None, embed=e,
         kind="transfer")


# ---------------------------------------------------------------- youtube highlights
YT = {  # Liga -> Kanal-IDs oder @Handles
    "DEL": ["UCvXPupYUxWt5KeFgK1z0e3A", "@MAGENTASPORT"],
    "DEL2": ["@spradetv"],
    "ICE": [],
    "NHL": ["UCqFMzb-4AUf6WAIbl132QKA"],
    "NL": ["UC3gbVJf7c_mMEP473YeWTKA"],
    "SL": ["UC3gbVJf7c_mMEP473YeWTKA"],
}
HL_WORDS = ["highlight", "tore", "goals", "recap", "zusammenfassung", "best of", "spielbericht", "game recap", "top 10"]
LEAGUE_WORDS = {"DEL": ["del", "penny"], "DEL2": ["del2"], "ICE": ["ice", "icehl", "win2day"], "NHL": [""],
                "NL": ["national league", "nl "], "SL": ["swiss league", "sl "]}


def yt_id(x):
    if x.startswith("UC"):
        return x
    if x in S["yt"]:
        return S["yt"][x]
    r = get(f"https://www.youtube.com/{x}")
    if not r:
        return None
    m = re.search(r'"(?:channelId|externalId)":"(UC[\w-]{22})"', r.text)
    if m:
        S["yt"][x] = m.group(1)
        return m.group(1)
    return None


def run_highlights():
    for lk, lg in CFG["leagues"].items():
        for src in YT.get(lk, []):
            cid = yt_id(src)
            if not cid:
                continue
            r = get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
            if not r:
                continue
            for it in fresh(parse_feed(r.text), 6):
                if full():
                    return
                title = it["title"]
                n = norm(title)
                if not any(w in n for w in HL_WORDS):
                    continue
                teams = find_teams(title, lk)
                # Gemischte Kanäle (z. B. MySports zeigt NL und SL): nur posten, wenn ein Team der Liga erkannt wird
                if src in ("UC3gbVJf7c_mMEP473YeWTKA", "@MAGENTASPORT") and not teams:
                    continue
                key = f"yt:{lk}:{it['id']}"
                if seen(key):
                    continue
                mark(key)
                e = {"title": "🎥 " + title[:240], "url": it["link"], "color": 0xE63946,
                     "footer": {"text": f"{lg['flag']} {lg['name']} · Highlights"}}
                if it.get("thumb"):
                    e["image"] = {"url": it["thumb"]}
                send(lg["channels"]["news"], embed=e, kind="highlights")
                for _, t in teams:
                    send(t["channel"], embed=dict(e, color=int(t["color"][1:], 16)), kind="highlights")


# ---------------------------------------------------------------- Spiele: gemeinsame Ausgabe
def team_obj(lk, name):
    hits = find_teams(name, lk)
    return hits[0][1] if hits else None


def fmt_team(lk, name):
    t = team_obj(lk, name)
    return f"{t['emoji']} {t['name']}" if t else name


def game_line(g):
    tm = g["start"].astimezone(TZ).strftime("%H:%M")
    return f"`{tm}` {fmt_team(g['league'], g['home'])} – {fmt_team(g['league'], g['away'])}"


def handle_games(lk, games, standings=None):
    """games: Liste von dicts mit id, start (datetime), home, away, hs, as, status (pre/live/final), extra"""
    lg = CFG["leagues"][lk]
    ch = lg["channels"]
    today = NOW.astimezone(TZ).date()
    # Tagesvorschau einmal am Tag (ab 7 Uhr)
    dkey = f"plan:{lk}:{today.isoformat()}"
    if NOW.astimezone(TZ).hour >= 7 and S["daily"].get(dkey) != "1":
        todays = sorted([g for g in games if g["start"].astimezone(TZ).date() == today], key=lambda g: g["start"])
        if todays:
            e = {"title": f"📅 Heute in der {lg['name']} – {today.strftime('%d.%m.%Y')}",
                 "description": "\n".join(game_line(g) for g in todays), "color": 0x1D6FB8,
                 "footer": {"text": "Alle Zeiten in deutscher Zeit (MEZ)"}}
            send(ch["plan"], embed=e, kind="plan")
            for g in todays:
                for side in (g["home"], g["away"]):
                    t = team_obj(lk, side)
                    if t:
                        send(t["channel"], embed={"title": "📅 Heute ist Spieltag!",
                                                  "description": game_line(g), "color": int(t["color"][1:], 16)}, kind="plan")
        S["daily"][dkey] = "1"
    # Wochenvorschau montags
    wkey = f"week:{lk}:{today.isocalendar()[0]}-{today.isocalendar()[1]}"
    if today.weekday() == 0 and NOW.astimezone(TZ).hour >= 7 and S["daily"].get(wkey) != "1":
        week = sorted([g for g in games if 0 <= (g["start"].astimezone(TZ).date() - today).days < 7],
                      key=lambda g: g["start"])
        if week:
            lines, last = [], None
            for g in week:
                d = g["start"].astimezone(TZ).strftime("%A, %d.%m.")
                if d != last:
                    lines.append(f"\n**{d}**")
                    last = d
                lines.append(game_line(g))
            send(ch["plan"], embed={"title": f"🗓️ Spielplan dieser Woche – {lg['name']}",
                                    "description": "\n".join(lines)[:4000], "color": 0x0A1628}, kind="plan")
        S["daily"][wkey] = "1"
    # Live: Spielbeginn und Endergebnis
    for g in games:
        gk = f"{lk}:{g['id']}"
        prev = S["games"].get(gk, {}).get("s")
        if g["status"] == "live" and prev not in ("live", "final"):
            S["games"][gk] = {"s": "live", "t": NOW.timestamp()}
            if not FIRST_RUN:
                msg = f"🟢 **Spielbeginn!** {fmt_team(lk, g['home'])} – {fmt_team(lk, g['away'])}"
                live = CFG["roles"].get("live")
                send(ch["res"], content=(f"<@&{live}> " if live else "") + msg, kind="live")
                for side in (g["home"], g["away"]):
                    t = team_obj(lk, side)
                    if t:
                        send(t["channel"], content=msg, kind="live")
        if g["status"] == "final" and prev != "final":
            S["games"][gk] = {"s": "final", "t": NOW.timestamp()}
            if FIRST_RUN or (NOW - g["start"]).days > 1:
                continue
            res = f"{fmt_team(lk, g['home'])} **{g['hs']} : {g['as']}** {fmt_team(lk, g['away'])}"
            if g.get("extra"):
                res += f" ({g['extra']})"
            e = {"title": "🏁 Endergebnis", "description": res, "color": 0x22C55E,
                 "footer": {"text": f"{lg['flag']} {lg['name']}"}}
            if g.get("details"):
                e["fields"] = g["details"][:6]
            if g.get("url"):
                e["url"] = g["url"]
            send(ch["res"], embed=e, kind="result")
            for side in (g["home"], g["away"]):
                t = team_obj(lk, side)
                if t:
                    send(t["channel"], embed=dict(e, color=int(t["color"][1:], 16)), kind="result")
    if standings:
        upsert(f"table:{lk}", ch["stats"], standings)


def table_embed(lk, rows, title=None, extra_fields=None):
    lg = CFG["leagues"][lk]
    lines = ["`#  Team                      Sp  Pkt  Tore`"]
    for r in rows:
        name = r["team"][:24]
        lines.append(f"`{r['pos']:>2} {name:<25} {r['gp']:>3} {r['pts']:>4} {r.get('gd',''):>5}`")
    e = {"title": title or f"📊 Tabelle {lg['name']}", "description": "\n".join(lines)[:4000], "color": 0x1D6FB8,
         "footer": {"text": "Wird automatisch aktualisiert · Stand " + NOW.astimezone(TZ).strftime("%d.%m.%Y %H:%M")}}
    if extra_fields:
        e["fields"] = extra_fields
    return e


# ---------------------------------------------------------------- NHL (offizielle API)
def run_nhl():
    games = []
    for day in (NOW.astimezone(ZoneInfo("America/New_York")).date() - timedelta(days=1),):
        r = get(f"https://api-web.nhle.com/v1/schedule/{day.isoformat()}", headers={})
        if not r:
            return
        for wk in r.json().get("gameWeek", []):
            for g in wk.get("games", []):
                st = g.get("gameState")
                status = "final" if st in ("FINAL", "OFF") else "live" if st in ("LIVE", "CRIT") else "pre"
                extra = (g.get("gameOutcome") or {}).get("lastPeriodType")
                games.append({"id": g["id"], "league": "NHL",
                              "start": datetime.fromisoformat(g["startTimeUTC"].replace("Z", "+00:00")),
                              "home": g["homeTeam"].get("placeName", {}).get("default", "") + " " +
                                      g["homeTeam"].get("commonName", {}).get("default", ""),
                              "away": g["awayTeam"].get("placeName", {}).get("default", "") + " " +
                                      g["awayTeam"].get("commonName", {}).get("default", ""),
                              "hs": g["homeTeam"].get("score"), "as": g["awayTeam"].get("score"),
                              "status": status, "extra": {"OT": "n. V.", "SO": "n. P."}.get(extra),
                              "url": f"https://www.nhl.com/gamecenter/{g['id']}"})
    # Endergebnisse mit Torschützen
    for g in games:
        if g["status"] == "final" and S["games"].get(f"NHL:{g['id']}", {}).get("s") != "final" and not FIRST_RUN:
            r = get(f"https://api-web.nhle.com/v1/gamecenter/{g['id']}/landing", headers={})
            if r:
                fields = []
                for p in r.json().get("summary", {}).get("scoring", []):
                    goals = [f"{x.get('teamAbbrev',{}).get('default','')} {x.get('firstName',{}).get('default','')[:1]}. "
                             f"{x.get('lastName',{}).get('default','')} ({x.get('timeInPeriod','')})"
                             for x in p.get("goals", [])]
                    if goals:
                        fields.append({"name": f"{p.get('periodDescriptor',{}).get('number','')}. Drittel" if
                                       p.get('periodDescriptor', {}).get('periodType') == 'REG' else
                                       p.get('periodDescriptor', {}).get('periodType', ''),
                                       "value": "\n".join(goals)[:1000], "inline": False})
                g["details"] = fields
    st = None
    r = get("https://api-web.nhle.com/v1/standings/now", headers={})
    if r:
        rows = []
        for i, t in enumerate(sorted(r.json().get("standings", []), key=lambda x: (-x["points"], x["gamesPlayed"]))):
            rows.append({"pos": i + 1, "team": t["teamName"]["default"], "gp": t["gamesPlayed"], "pts": t["points"],
                         "gd": f"{t['goalDifferential']:+d}"})
        st = table_embed("NHL", rows, "📊 NHL – Gesamttabelle (Punkte)")
    handle_games("NHL", games, st)


# ---------------------------------------------------------------- Europa (LiveScore)
LS = "https://prod-public-api.livescore.com/v1/api/app"


def ls_time(esd):
    return datetime.strptime(str(esd), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)


def run_livescore(lk):
    lg = CFG["leagues"][lk]
    path = lg.get("livescore")
    if not path:
        return
    r = get(f"{LS}/stage/hockey/{path}/0?MD=1")
    if not r:
        log("LiveScore nicht erreichbar für", lk)
        return
    stages = r.json().get("Stages", [])
    events = [e for s in stages for e in s.get("Events", [])]
    games = []
    for ev in events:
        epr = ev.get("Epr", 0)
        eps = (ev.get("Eps") or "").upper()
        status = "final" if epr == 2 else "live" if epr == 1 else "pre"
        if eps in ("POSTP", "CANC", "ABD"):
            continue
        extra = "n. V." if eps in ("OT", "AET") else "n. P." if eps in ("AP", "PEN", "SO", "AP.") else None
        home = (ev.get("T1") or [{}])[0].get("Nm", "")
        away = (ev.get("T2") or [{}])[0].get("Nm", "")
        g = {"id": ev["Eid"], "league": lk, "start": ls_time(ev["Esd"]), "home": home, "away": away,
             "hs": ev.get("Tr1"), "as": ev.get("Tr2"), "status": status, "extra": extra,
             "url": f"https://www.livescore.com/en/hockey/{path}/"}
        periods = [(ev.get(f"Tr1{p}"), ev.get(f"Tr2{p}")) for p in ("Pe1", "Pe2", "Pe3")]
        if status == "final" and all(a is not None for a, b in periods):
            g["details"] = [{"name": "Drittel", "value": " | ".join(f"{a}:{b}" for a, b in periods), "inline": True}]
        games.append(g)
    # Tabelle aus allen beendeten Spielen berechnen (3 Punkte Sieg, 2 Sieg n. V./P., 1 Niederlage n. V./P.)
    tab = {}
    for g in games:
        if g["status"] != "final" or g["hs"] in (None, "") or g["as"] in (None, ""):
            continue
        try:
            hs, as_ = int(g["hs"]), int(g["as"])
        except ValueError:
            continue
        for name in (g["home"], g["away"]):
            tab.setdefault(name, {"gp": 0, "pts": 0, "gf": 0, "ga": 0})
        h, a = tab[g["home"]], tab[g["away"]]
        h["gp"] += 1; a["gp"] += 1
        h["gf"] += hs; h["ga"] += as_; a["gf"] += as_; a["ga"] += hs
        ot = bool(g["extra"])
        win, lose = (h, a) if hs > as_ else (a, h)
        win["pts"] += 2 if ot else 3
        lose["pts"] += 1 if ot else 0
    st = None
    if tab:
        order = sorted(tab.items(), key=lambda kv: (-kv[1]["pts"], -(kv[1]["gf"] - kv[1]["ga"]), -kv[1]["gf"]))
        rows = []
        for i, (name, v) in enumerate(order):
            t = team_obj(lk, name)
            rows.append({"pos": i + 1, "team": t["name"] if t else name, "gp": v["gp"], "pts": v["pts"],
                         "gd": f"{v['gf']}:{v['ga']}"})
        st = table_embed(lk, rows, f"📊 Tabelle {lg['name']} (Hauptrunde, berechnet)")
        # Form der letzten 5 Spiele + nächstes Spiel je Team in die Team-Kanäle? -> Formtabelle als Feld
        last = sorted([g for g in games if g["status"] == "final"], key=lambda g: g["start"])[-8:]
        nxt = sorted([g for g in games if g["status"] == "pre" and g["start"] > NOW], key=lambda g: g["start"])[:8]
        if last:
            st["fields"] = [{"name": "🏁 Letzte Ergebnisse", "inline": False, "value": "\n".join(
                f"{fmt_team(lk, g['home'])} {g['hs']}:{g['as']} {fmt_team(lk, g['away'])}" for g in reversed(last))[:1024]}]
        if nxt:
            st.setdefault("fields", []).append({"name": "📅 Nächste Spiele", "inline": False, "value": "\n".join(
                g["start"].astimezone(TZ).strftime("%d.%m. %H:%M") + f" {fmt_team(lk, g['home'])} – {fmt_team(lk, g['away'])}"
                for g in nxt)[:1024]})
    unknown = sorted({n for g in games for n in (g["home"], g["away"]) if not team_obj(lk, n)})
    if unknown:
        log("Unbekannte Teamnamen", lk, unknown)
    recent = [g for g in games if abs((g["start"] - NOW).days) <= 8]
    handle_games(lk, recent, st)


# ---------------------------------------------------------------- Live-Ticker
def live_board(lk, games):
    """Ein Live-Spielstand pro Liga und Tag im Ergebnis-Kanal, wird laufend bearbeitet."""
    lg = CFG["leagues"][lk]
    today = NOW.astimezone(TZ).date().isoformat()
    todays = sorted([g for g in games if g["start"].astimezone(TZ).date().isoformat() == today
                     or g["status"] == "live"], key=lambda g: g["start"])
    if not todays:
        return
    lines = []
    for g in todays:
        if g["status"] == "live":
            icon, score = "🔴", f"**{g['hs']} : {g['as']}**  `{g.get('clock') or 'live'}`"
        elif g["status"] == "final":
            icon, score = "✅", f"**{g['hs']} : {g['as']}**" + (f" ({g['extra']})" if g.get("extra") else "")
        else:
            icon, score = "⏳", "`" + g["start"].astimezone(TZ).strftime("%H:%M") + "`"
        lines.append(f"{icon} {fmt_team(lk, g['home'])} {score} {fmt_team(lk, g['away'])}")
    anylive = any(g["status"] == "live" for g in todays)
    e = {"title": f"{'🔴 LIVE' if anylive else '📋 Spieltag'} – {lg['flag']} {lg['name']} {NOW.astimezone(TZ).strftime('%d.%m.%Y')}",
         "description": "\n".join(lines)[:4000], "color": 0xE63946 if anylive else 0x1D6FB8,
         "footer": {"text": "Aktualisiert " + datetime.now(timezone.utc).astimezone(TZ).strftime("%H:%M:%S")}}
    key = f"live:{lk}:{today}"
    if S["msgs"].get(key + ":sig") == e["description"]:
        return
    S["msgs"][key + ":sig"] = e["description"]
    mid = S["msgs"].get(key)
    if mid and edit(lg["channels"]["res"], mid, {"embeds": [e]}):
        return
    m = send(lg["channels"]["res"], embed=e, kind="live")
    if m and m.get("id"):
        remember_hook(m)
        S["msgs"][key] = m["id"]


def goal_alerts(lk, games):
    for g in games:
        if g["status"] != "live":
            continue
        gk = f"score:{lk}:{g['id']}"
        cur = f"{g['hs']}:{g['as']}"
        prev = S["msgs"].get(gk)
        S["msgs"][gk] = cur
        if prev is None or prev == cur:
            continue
        try:
            ph, pa = (int(x) for x in prev.split(":"))
            hs, as_ = int(g["hs"]), int(g["as"])
        except (ValueError, TypeError):
            continue
        scorer = g["home"] if hs > ph else g["away"] if as_ > pa else None
        if not scorer:
            continue
        st = team_obj(lk, scorer)
        msg = (f"🚨 **TOR für {fmt_team(lk, scorer)}!**  {fmt_team(lk, g['home'])} **{hs} : {as_}** "
               f"{fmt_team(lk, g['away'])}" + (f"  `{g['clock']}`" if g.get("clock") else ""))
        ping = CFG["roles"].get("goal")
        for side in (g["home"], g["away"]):
            t = team_obj(lk, side)
            if t:
                # Ping erreicht nur, wer Tor-Alarm an hat UND dieses Team gewählt hat (sonst sieht man den Kanal nicht)
                send(t["channel"], content=(f"<@&{ping}> " if ping else "") + msg, kind="live")


def live_nhl():
    r = get("https://api-web.nhle.com/v1/score/now", headers={})
    if not r:
        return []
    games = []
    for g in r.json().get("games", []):
        st = g.get("gameState")
        status = "final" if st in ("FINAL", "OFF") else "live" if st in ("LIVE", "CRIT") else "pre"
        pd = (g.get("periodDescriptor") or {})
        clock = (g.get("clock") or {})
        cl = None
        if status == "live":
            per = {"OT": "OT", "SO": "Penalty"}.get(pd.get("periodType"), f"{pd.get('number','')}. Drittel")
            cl = f"{per} {clock.get('timeRemaining','')}" + (" Pause" if clock.get("inIntermission") else "")
        extra = (g.get("gameOutcome") or {}).get("lastPeriodType")
        games.append({"id": g["id"], "league": "NHL",
                      "start": datetime.fromisoformat(g["startTimeUTC"].replace("Z", "+00:00")),
                      "home": g["homeTeam"]["name"]["default"], "away": g["awayTeam"]["name"]["default"],
                      "hs": g["homeTeam"].get("score"), "as": g["awayTeam"].get("score"),
                      "status": status, "clock": cl, "extra": {"OT": "n. V.", "SO": "n. P."}.get(extra),
                      "url": f"https://www.nhl.com/gamecenter/{g['id']}"})
    return games


def live_europe():
    out = {}
    want = {v["livescore"]: k for k, v in CFG["leagues"].items() if v.get("livescore")}
    for d in {NOW.astimezone(TZ).date(), (NOW.astimezone(TZ) - timedelta(hours=6)).date()}:
        r = get(f"{LS}/date/hockey/{d.strftime('%Y%m%d')}/0?MD=1")
        if not r:
            continue
        for s in r.json().get("Stages", []):
            lk = want.get(f"{s.get('Ccd')}/{s.get('Scd')}")
            if not lk:
                continue
            for ev in s.get("Events", []):
                epr, eps = ev.get("Epr", 0), (ev.get("Eps") or "")
                status = "final" if epr == 2 else "live" if epr == 1 else "pre"
                extra = "n. V." if eps.upper() in ("OT", "AET") else "n. P." if eps.upper() in ("AP", "PEN", "SO") else None
                clock = None
                if status == "live":
                    clock = {"1ST": "1. Drittel", "2ND": "2. Drittel", "3RD": "3. Drittel", "BREAK": "Pause",
                             "OT": "Verlängerung", "PEN": "Penaltyschießen"}.get(eps.upper(), eps)
                out.setdefault(lk, {})[ev["Eid"]] = {
                    "id": ev["Eid"], "league": lk, "start": ls_time(ev["Esd"]),
                    "home": (ev.get("T1") or [{}])[0].get("Nm", ""), "away": (ev.get("T2") or [{}])[0].get("Nm", ""),
                    "hs": ev.get("Tr1"), "as": ev.get("Tr2"), "status": status, "extra": extra, "clock": clock}
    return {k: list(v.values()) for k, v in out.items()}


def live_tick():
    global NOW
    NOW = datetime.now(timezone.utc)
    allg = {"NHL": live_nhl()}
    allg.update(live_europe())
    anything = False
    for lk, games in allg.items():
        if not games:
            continue
        goal_alerts(lk, games)
        live_board(lk, games)
        handle_games(lk, games, None)
        if any(g["status"] == "live" or (g["status"] == "pre" and 0 <= (g["start"] - NOW).total_seconds() < 5400)
               for g in games):
            anything = True
    return anything


def commit_state():
    save_state()
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    import subprocess
    sh = lambda c: subprocess.run(c, shell=True, cwd=ROOT, capture_output=True, text=True)
    sh('git config user.name "eishockey-bot"; git config user.email "actions@users.noreply.github.com"')
    sh("git add state/state.json")
    if sh("git diff --cached --quiet").returncode != 0:
        sh('git commit -m "state update [skip ci]"')
        if sh("git push").returncode != 0:
            sh("git pull --rebase -X ours && git push")



# ---------------------------------------------------------------- Top-Spieler / MVP
def ep_url(name):
    return "https://www.eliteprospects.com/search/player?q=" + urllib.parse.quote(name)


def mvp_embed(icon, title, p, value_txt, text, color, thumb=None, team_line=""):
    e = {"title": f"{icon} {title}", "color": color,
         "description": f"**[{p['n']}]({ep_url(p['n'])})**{team_line}\n{value_txt}\n\n{text}\n\n"
                        f"🔎 [Profil auf Eliteprospects]({ep_url(p['n'])})"}
    if thumb:
        e["thumbnail"] = {"url": thumb}
    return e


def top_list(players, key, n=5):
    rows = sorted(players, key=lambda x: (-x[key], -x["g"], x["n"]))[:n]
    medals = ["🥇", "🥈", "🥉", "4.", "5."]
    return "\n".join(f"{medals[i]} [{r['n']}]({ep_url(r['n'])}) – {r['t']} · **{r[key]}**" for i, r in enumerate(rows))


def post_mvp(lk, players, day_players, thumbs, stand):
    lg = CFG["leagues"][lk]
    ch = lg["channels"].get("mvp")
    if not ch or not players:
        return
    for x in players:
        x["p"] = x["g"] + x["a"]
    best = max(players, key=lambda x: (x["p"], x["g"]))
    gs = max(players, key=lambda x: (x["g"], x["p"]))
    ast = max(players, key=lambda x: (x["a"], x["p"]))
    tl = lambda x: f"  ·  {fmt_team(lk, x['t'])}"
    embeds = [
        {"title": f"⭐ Top-Spieler {lg['flag']} {lg['name']} – Stand {stand}", "color": 0xF4C430,
         "description": "Die besten Scorer der Saison – nach jedem Spieltag neu. "
                        "Namen anklicken = Eliteprospects-Profil.",
         "fields": [{"name": "🏆 Top 5 Scorer (Punkte)", "value": top_list(players, "p")[:1024], "inline": False},
                    {"name": "🎯 Top 5 Torschützen", "value": top_list(players, "g")[:1024], "inline": False},
                    {"name": "🅰️ Top 5 Vorlagengeber", "value": top_list(players, "a")[:1024], "inline": False}]},
        mvp_embed("👑", "MVP – Topscorer", best, f"**{best['p']} Punkte** ({best['g']} Tore, {best['a']} Vorlagen)",
                  f"{best['n']} führt die Scorerliste der {lg['name']} an und ist damit aktuell der wertvollste Spieler der Liga.",
                  0xF4C430, thumbs.get(best["n"]) or thumbs.get(best["t"]), tl(best)),
        mvp_embed("🎯", "Bester Torschütze", gs, f"**{gs['g']} Tore**",
                  f"Niemand hat in der {lg['name']} öfter getroffen als {gs['n']}.", 0xE63946,
                  thumbs.get(gs["n"]) or thumbs.get(gs["t"]), tl(gs)),
        mvp_embed("🅰️", "Bester Vorlagengeber", ast, f"**{ast['a']} Vorlagen**",
                  f"{ast['n']} ist der beste Vorbereiter der {lg['name']}.", 0x1D6FB8,
                  thumbs.get(ast["n"]) or thumbs.get(ast["t"]), tl(ast)),
    ]
    if day_players:
        for x in day_players:
            x["p"] = x["g"] + x["a"]
        d = max(day_players, key=lambda x: (x["p"], x["g"]))
        if d["p"] > 0:
            embeds.append(mvp_embed("🔥", "Spieler des Spieltags", d, f"**{d['p']} Punkte** heute ({d['g']} Tore, {d['a']} Vorlagen)",
                                    f"{d['n']} war am Spieltag der auffälligste Scorer.", 0xFF8C00,
                                    thumbs.get(d["n"]) or thumbs.get(d["t"]), tl(d)))
    send(ch, embeds=embeds, kind="stats")


def run_mvp_nhl():
    st = S.setdefault("mvp", {}).setdefault("NHL", {})
    today = NOW.astimezone(TZ).date().isoformat()
    if st.get("posted") == today or NOW.astimezone(TZ).hour < 9:
        return
    r = get("https://api-web.nhle.com/v1/skater-stats-leaders/current?categories=points,goals,assists&limit=50", headers={})
    if not r:
        return
    d = r.json()
    pl, thumbs = {}, {}
    for cat, key in (("points", "p"), ("goals", "g"), ("assists", "a")):
        for x in d.get(cat, []):
            n = f"{x['firstName']['default']} {x['lastName']['default']}"
            t = f"{x.get('teamName', {}).get('default', '')}"
            team = next((tt["name"] for tt in CFG["leagues"]["NHL"]["teams"] if t and t in tt["name"]), t)
            e = pl.setdefault(n, {"n": n, "t": team, "g": 0, "a": 0, "pp": None})
            if key == "p":
                e["pp"] = x["value"]
            else:
                e[key] = x["value"]
            thumbs[n] = x.get("headshot")
    players = list(pl.values())
    for x in players:   # fehlende Werte aus Punkten ergänzen
        if x["pp"] is not None and x["g"] + x["a"] < x["pp"]:
            if x["a"] == 0:
                x["a"] = x["pp"] - x["g"]
            elif x["g"] == 0:
                x["g"] = x["pp"] - x["a"]
    post_mvp("NHL", players, None, thumbs, NOW.astimezone(TZ).strftime("%d.%m.%Y"))
    st["posted"] = today


LS_IMG = "https://lsm-static-prod.livescore.com/medium/"


def run_mvp_europe(lk):
    lg = CFG["leagues"][lk]
    path = lg.get("livescore")
    if not path or not lg["channels"].get("mvp"):
        return
    st = S.setdefault("mvp", {}).setdefault(lk, {"done": [], "p": {}, "day": {}})
    r = get(f"{LS}/stage/hockey/{path}/0?MD=1")
    if not r:
        return
    events = [e for s in r.json().get("Stages", []) for e in s.get("Events", [])]
    thumbs = {}
    for ev in events:
        for k in ("T1", "T2"):
            t = (ev.get(k) or [{}])[0]
            if t.get("Img"):
                thumbs[t["Nm"]] = LS_IMG + t["Img"]
    done = set(st["done"])
    finished = [e for e in events if e.get("Epr") == 2]
    todo = [e for e in finished if e["Eid"] not in done]
    today = NOW.astimezone(TZ).date()
    budget = 80
    for ev in todo[:budget]:
        rr = get(f"{LS}/incidents/hockey/{ev['Eid']}?locale=en&MD=1", headers={})
        time.sleep(0.15)
        if not rr:
            continue
        names = {1: (ev.get("T1") or [{}])[0].get("Nm", ""), 2: (ev.get("T2") or [{}])[0].get("Nm", "")}
        day = ls_time(ev["Esd"]).astimezone(TZ).date().isoformat()
        for per, groups in (rr.json().get("Incs") or {}).items():
            if per not in ("10", "11", "12", "13"):   # 14+ = Penaltyschießen (zählt nicht)
                continue
            for gr in groups:
                subs = gr.get("Incs")
                if not subs:
                    continue
                team = names.get(gr.get("Nm"), "")
                for i in subs:
                    n = i.get("Pn")
                    if not n:
                        continue
                    key = "a" if i.get("IT") in (63, 64) else "g"
                    for bucket in (st["p"], st["day"].setdefault(day, {})):
                        e = bucket.setdefault(n, {"n": n, "t": team, "g": 0, "a": 0})
                        e["t"] = team
                        e[key] += 1
        st["done"].append(ev["Eid"])
    # nur die letzten 10 Spieltage merken
    for k in sorted(st["day"])[:-10]:
        del st["day"][k]
    if len(todo) > budget:
        log("MVP", lk, "holt noch", len(todo) - budget, "Spiele nach")
        return
    # Posten, wenn heute gespielt wurde und alle Spiele des Tages beendet sind (bzw. beim ersten Mal sofort)
    todays = [e for e in events if ls_time(e["Esd"]).astimezone(TZ).date() == today]
    tkey = today.isoformat()
    first = not st.get("posted")
    if first or (todays and all(e.get("Epr") == 2 for e in todays) and st.get("posted") != tkey):
        lastday = tkey if todays else (sorted(st["day"])[-1] if st["day"] else None)
        dayp = list(st["day"].get(lastday, {}).values()) if lastday else None
        post_mvp(lk, [dict(v) for v in st["p"].values()], [dict(v) for v in dayp] if dayp else None, thumbs,
                 NOW.astimezone(TZ).strftime("%d.%m.%Y"))
        st["posted"] = tkey


# ---------------------------------------------------------------- main
def main():
    global NOW
    NOW = datetime.now(timezone.utc)
    if DRY:
        log("TESTLAUF ohne Posten (DISCORD_TOKEN fehlt oder DRY_RUN=1)")
    steps = [("NHL", run_nhl)] + [(lk, (lambda k=lk: run_livescore(k))) for lk in ("DEL", "DEL2", "ICE", "NL", "SL")] + \
            [("Highlights", run_highlights), ("News", run_news), ("MVP-NHL", run_mvp_nhl)] + \
            [("MVP-" + lk, (lambda k=lk: run_mvp_europe(k))) for lk in ("DEL", "DEL2", "ICE", "NL", "SL")]
    only = os.environ.get("ONLY")
    for name, fn in steps:
        if only and name not in only.split(","):
            continue
        try:
            fn()
            log("ok", name)
        except Exception as e:
            log("FEHLER in", name, repr(e))
    log(f"{posted} Nachrichten gepostet{' (erster Lauf)' if FIRST_RUN else ''}")
    if not DRY:
        commit_state()


def loop():
    """Dauerbetrieb: Live-Ticker jede Minute, alles andere alle 15 Minuten."""
    global posted, FIRST_RUN
    minutes = float(os.environ.get("RUN_MINUTES", "0"))
    end = time.time() + minutes * 60
    if minutes > 0:
        import assistant  # Klick-Menüs in #team-auswahl (nur im Dauerbetrieb)
        assistant.start(S.setdefault("assistant", {}))
    last_full = 0
    last_save = time.time()
    while True:
        if time.time() - last_full > 15 * 60:
            posted = 0
            main()
            FIRST_RUN = False
            last_full = time.time()
        posted = 0
        try:
            busy = live_tick()
        except Exception as e:
            log("FEHLER Live", repr(e))
            busy = False
        if time.time() - last_save > 300 and not DRY:
            commit_state()
            last_save = time.time()
        if time.time() > end:
            break
        time.sleep(60 if busy else 180)
    if not DRY:
        commit_state()


if __name__ == "__main__":
    loop()
