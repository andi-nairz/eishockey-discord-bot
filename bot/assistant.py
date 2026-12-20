"""Team-Assistent: Klick-Menüs im Kanal #team-auswahl.

Verbindet sich mit dem Discord-Gateway und beantwortet Klicks auf die Buttons
und Auswahlmenüs der Team-Assistent-Nachricht. Läuft als Hintergrund-Thread
neben dem Live-Ticker (siehe main.py). Ohne Token passiert nichts.
"""
import json
import os
import threading
import time

import requests
import websocket  # Paket: websocket-client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "bot", "config.json"), encoding="utf-8"))
API = "https://discord.com/api/v10"
TOKEN = os.environ.get("DISCORD_TOKEN", "")
G = CFG["guild"]
HDR = {"Authorization": "Bot " + TOKEN,
       "User-Agent": "DiscordBot (https://github.com, 1.0) EishockeyCommunity"}
EPHEMERAL = 64
LEAGUE_ORDER = ["DEL", "DEL2", "ICE", "NHL", "NL", "SL"]
NOTIF = [("goal", "🚨", "Tor-Alarm", "Ping bei jedem Tor deiner gewählten Teams"),
         ("live", "🔴", "Live-Ticker", "Ping bei Spielbeginn"),
         ("transfer", "🔁", "Transfer-News", "Ping bei neuen Transfers"),
         ("highlights", "🎬", "Highlights", "Ping bei neuen Highlight-Videos")]


def log(*a):
    print("[Assistent]", *a, flush=True)


def rest(method, path, body=None):
    for _ in range(5):
        r = requests.request(method, API + path, json=body, headers=HDR, timeout=20)
        if r.status_code == 429:
            time.sleep(float(r.json().get("retry_after", 1)) + 0.2)
            continue
        if r.status_code >= 400:
            log("Fehler", r.status_code, path, r.text[:200])
        return r
    return None


def leagues():
    L = CFG["leagues"]
    return [(k, L[k]) for k in LEAGUE_ORDER if k in L]


# ------------------------------------------------------------- Panel
def panel_payload():
    rows, row = [], []
    for k, lg in leagues():
        row.append({"type": 2, "style": 1, "label": lg["name"] if k != "NL" else "National League",
                    "emoji": {"name": lg["flag"]}, "custom_id": "ta:lg:" + k})
        if len(row) == 3:
            rows.append({"type": 1, "components": row})
            row = []
    if row:
        rows.append({"type": 1, "components": row})
    rows.append({"type": 1, "components": [
        {"type": 2, "style": 3, "label": "Meine Ligen", "emoji": {"name": "🏆"}, "custom_id": "ta:leagues"},
        {"type": 2, "style": 3, "label": "Benachrichtigungen", "emoji": {"name": "🔔"}, "custom_id": "ta:notif"},
        {"type": 2, "style": 2, "label": "Was habe ich gewählt?", "emoji": {"name": "📋"}, "custom_id": "ta:mine"},
    ]})
    embed = {
        "title": "❤️ Team-Assistent – such dir deine Teams aus!",
        "color": 0x1E90FF,
        "description": (
            "So einfach geht's – **nur klicken, nichts tippen:**\n\n"
            "**1️⃣** Tippe unten auf die **Liga** deines Lieblingsteams.\n"
            "**2️⃣** Es öffnet sich eine Liste – **hak deine Teams an** (auch mehrere).\n"
            "**3️⃣** Fertig! Links in der Kanalliste erscheint jetzt **dein Team-Kanal** "
            "mit News, Ergebnissen und Highlights.\n\n"
            "🏆 **Meine Ligen** – ganze Liga abonnieren (News, Spielplan, Ergebnisse, Tabelle, Talk)\n"
            "🔔 **Benachrichtigungen** – wann wir dich anpingen dürfen\n"
            "📋 **Was habe ich gewählt?** – zeigt deine aktuelle Auswahl\n\n"
            "_Ändern geht jederzeit: einfach nochmal klicken und Haken setzen oder entfernen._ "
            "_Nur du siehst deine Menüs – keine Sorge, niemand bekommt das mit._"),
        "footer": {"text": "Eishockey Community • Team-Assistent"},
    }
    return {"embeds": [embed], "components": rows}


def ensure_panel(state):
    """Panel-Nachricht in #team-auswahl anlegen bzw. aktualisieren."""
    ch = CFG["channels"]["roles"]
    mid = state.get("panel")
    body = panel_payload()
    if mid:
        r = rest("PATCH", f"/channels/{ch}/messages/{mid}", body)
        if r is not None and r.status_code < 300:
            return
    r = rest("POST", f"/channels/{ch}/messages", body)
    if r is not None and r.status_code < 300:
        state["panel"] = r.json()["id"]
        log("Panel gepostet", state["panel"])


# ------------------------------------------------------------- Menüs
def chunks(lst, n=25):
    k = (len(lst) + n - 1) // n
    size = (len(lst) + k - 1) // k
    return [lst[i:i + size] for i in range(0, len(lst), size)]


def select(custom_id, placeholder, options, have):
    return {"type": 1, "components": [{
        "type": 3, "custom_id": custom_id, "placeholder": placeholder,
        "min_values": 0, "max_values": len(options),
        "options": [{"label": o[1][:100], "value": o[0], "description": o[2][:100] if o[2] else None,
                     "emoji": {"name": o[3]} if o[3] else None, "default": o[0] in have}
                    for o in options]}]}


def clean(c):
    for row in c:
        for comp in row["components"]:
            for o in comp.get("options", []):
                for k in [k for k, v in o.items() if v is None]:
                    del o[k]
    return c


def league_menu(k, have):
    lg = CFG["leagues"][k]
    teams = sorted(lg["teams"], key=lambda t: t["name"])
    opts = [(t["role"], t["name"], None, t.get("emoji")) for t in teams]
    parts = chunks(opts)
    comps = []
    for i, p in enumerate(parts):
        ph = f"👉 Hier klicken: {lg['name']}-Teams auswählen"
        if len(parts) > 1:
            ph = f"👉 {lg['name']}-Teams {p[0][1][0]}–{p[-1][1][0]} auswählen"
        comps.append(select(f"ta:sel:{k}:{i}", ph, p, have))
    text = (f"{lg['flag']} **{lg['full']}**\n"
            "Klick auf das Feld unten und **setz einen Haken** bei deinen Teams. "
            "Danach einfach irgendwo daneben klicken – gespeichert wird automatisch. ✅")
    return {"content": text, "components": clean(comps), "flags": EPHEMERAL}


def leagues_menu(have):
    opts = [(lg["role"], f"{lg['name']} – {lg['full']}"[:100], "News, Spielplan, Ergebnisse, Tabelle & Talk",
             lg["flag"]) for _, lg in leagues()]
    return {"content": "🏆 **Welche Ligen willst du komplett verfolgen?** Haken setzen = abonniert.",
            "components": clean([select("ta:sel:LEAGUES:0", "👉 Hier klicken: Ligen auswählen", opts, have)]),
            "flags": EPHEMERAL}


def notif_menu(have):
    opts = [(CFG["roles"][k], name, desc, e) for k, e, name, desc in NOTIF]
    return {"content": "🔔 **Wann dürfen wir dich anpingen?** Ohne Haken bekommst du keine Pings.",
            "components": clean([select("ta:sel:NOTIF:0", "👉 Hier klicken: Benachrichtigungen", opts, have)]),
            "flags": EPHEMERAL}


def option_roles(cid):
    _, _, k, i = cid.split(":")
    if k == "LEAGUES":
        return [lg["role"] for _, lg in leagues()]
    if k == "NOTIF":
        return [CFG["roles"][x[0]] for x in NOTIF]
    teams = sorted(CFG["leagues"][k]["teams"], key=lambda t: t["name"])
    return [o[0] for o in chunks([(t["role"],) for t in teams])[int(i)]]


def names_for(roles):
    out = []
    for _, lg in leagues():
        if lg["role"] in roles:
            out.append(f"{lg['flag']} {lg['name']} (ganze Liga)")
        for t in lg["teams"]:
            if t["role"] in roles:
                out.append(f"{t.get('emoji', '')} {t['name']}  →  <#{t['channel']}>")
    for k, e, name, _ in NOTIF:
        if CFG["roles"][k] in roles:
            out.append(f"{e} Pings: {name}")
    return out


def summary(roles, head):
    n = names_for(roles)
    body = "\n".join("• " + x for x in n) if n else "_Noch nichts gewählt – tipp oben auf eine Liga._"
    return f"{head}\n\n**Deine Auswahl:**\n{body}"[:1900]


# ------------------------------------------------------------- Klicks
def respond(it, typ, data=None):
    rest("POST", f"/interactions/{it['id']}/{it['token']}/callback",
         {"type": typ, **({"data": data} if data else {})})


def handle(it):
    if it.get("type") != 3 or it.get("guild_id") != G:
        return
    cid = it["data"].get("custom_id", "")
    if not cid.startswith("ta:"):
        return
    member = it["member"]
    have = set(member.get("roles", []))
    uid = member["user"]["id"]
    if cid.startswith("ta:lg:"):
        respond(it, 4, league_menu(cid.split(":")[2], have))
    elif cid == "ta:leagues":
        respond(it, 4, leagues_menu(have))
    elif cid == "ta:notif":
        respond(it, 4, notif_menu(have))
    elif cid == "ta:mine":
        respond(it, 4, {"content": summary(have, "📋 So sieht's bei dir gerade aus:"), "flags": EPHEMERAL})
    elif cid.startswith("ta:sel:"):
        respond(it, 6)  # "Moment…" – Discord wartet, bis wir fertig sind
        allowed = set(option_roles(cid))
        chosen = set(it["data"].get("values", [])) & allowed
        add = chosen - have
        remove = (allowed & have) - chosen
        for r in add:
            rest("PUT", f"/guilds/{G}/members/{uid}/roles/{r}")
        for r in remove:
            rest("DELETE", f"/guilds/{G}/members/{uid}/roles/{r}")
        now = (have | add) - remove
        if add or remove:
            head = "✅ **Gespeichert!** Schau links in die Kanalliste – deine Kanäle sind jetzt da."
        else:
            head = "👍 Alles bleibt wie es war."
        app = it["application_id"]
        rest("PATCH", f"/webhooks/{app}/{it['token']}/messages/@original",
             {"content": summary(now, head), "components": []})
        log("Rollen", uid[-4:], "+", len(add), "-", len(remove))


# ------------------------------------------------------------- Gateway
def gateway_forever(stop):
    while not stop.is_set():
        try:
            run_gateway(stop)
        except Exception as e:
            log("Verbindung getrennt:", repr(e))
        time.sleep(5)


def run_gateway(stop):
    url = rest("GET", "/gateway/bot").json()["url"] + "/?v=10&encoding=json"
    ws = websocket.create_connection(url, timeout=60)
    hello = json.loads(ws.recv())
    interval = hello["d"]["heartbeat_interval"] / 1000
    seq = {"s": None}
    ws.send(json.dumps({"op": 2, "d": {"token": TOKEN, "intents": 1,
                                       "properties": {"os": "linux", "browser": "eishockey", "device": "eishockey"}}}))
    alive = threading.Event()

    def beat():
        while not alive.wait(interval):
            try:
                ws.send(json.dumps({"op": 1, "d": seq["s"]}))
            except Exception:
                return
    threading.Thread(target=beat, daemon=True).start()
    try:
        while not stop.is_set():
            msg = json.loads(ws.recv())
            if msg.get("s") is not None:
                seq["s"] = msg["s"]
            op = msg.get("op")
            if op == 1:
                ws.send(json.dumps({"op": 1, "d": seq["s"]}))
            elif op in (7, 9):
                log("Gateway will Neuverbindung", op)
                return
            elif op == 0:
                if msg["t"] == "READY":
                    log("verbunden – Klick-Menüs aktiv")
                elif msg["t"] == "INTERACTION_CREATE":
                    try:
                        handle(msg["d"])
                    except Exception as e:
                        log("Fehler bei Klick:", repr(e))
    finally:
        alive.set()
        ws.close()


def start(state):
    """Panel sicherstellen und Gateway im Hintergrund starten. Gibt Stop-Event zurück."""
    stop = threading.Event()
    if not TOKEN or os.environ.get("DRY_RUN") == "1":
        log("kein Token – Assistent aus")
        return stop
    try:
        ensure_panel(state)
    except Exception as e:
        log("Panel-Fehler", repr(e))
    threading.Thread(target=gateway_forever, args=(stop,), daemon=True).start()
    return stop
