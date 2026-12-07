import asyncio
import websockets
import json
import os
import requests
from collections import deque
import time

DERIV_TOKEN = os.environ.get("DERIV_TOKEN")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

# LES 2 SYMBOLES
SYMBOLS = {
    "R_50": "Volatility 50 Index",
    "R_25": "Volatility 25 Index"
}

# On garde un historique séparé pour chaque symbole
data_par_symbole = {}
for sym in SYMBOLS:
    data_par_symbole[sym] = {
        "prices": deque(maxlen=200),
        "last_signal_time": 0,
        "waiting_bear": False,
        "waiting_bull": False,
        "bear_top": 0,
        "bear_bottom": 0,
        "bull_top": 0,
        "bull_bottom": 0,
    }

ZONE_HEIGHT = 1.5

def send_telegram(message):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        data = {"chat_id": TELEGRAM_CHAT_ID, "text": message}
        requests.post(url, data=data, timeout=10)
        print("Signal envoye")
    except Exception as e:
        print("Erreur Telegram:", e)

def get_ema(prices_list, period=50):
    if len(prices_list) < period:
        return None
    k = 2 / (period + 1)
    ema = prices_list[0]
    for p in prices_list[1:]:
        ema = p * k + ema * (1 - k)
    return ema

async def run_bot():
    uri = "wss://ws.derivws.com/websockets/v3?app_id=1089"
    async with websockets.connect(uri) as ws:
        await ws.send(json.dumps({"authorize": DERIV_TOKEN}))
        print(await ws.recv())

        # On s'abonne aux 2 symboles en même temps
        for sym in SYMBOLS:
            await ws.send(json.dumps({"ticks": sym}))
            print(f"Abonne a {SYMBOLS[sym]}...")

        async for msg in ws:
            data = json.loads(msg)
            if "tick" not in data:
                continue

            # On récupère de quel symbole vient le tick
            tick = data["tick"]
            # Deriv renvoie le symbole dans echo_req
            sym = data.get("echo_req", {}).get("ticks", "R_50")
            if sym not in data_par_symbole:
                sym = "R_50"

            nom = SYMBOLS[sym]
            d = data_par_symbole[sym]
            prix = float(tick["quote"])
            d["prices"].append(prix)

            if len(d["prices"]) < 50:
                continue

            ema = get_ema(list(d["prices"]), 50)
            recent_low = min(list(d["prices"])[-50:])
            recent_high = max(list(d["prices"])[-50:])
            now = time.time()

            if now - d["last_signal_time"] < 300:
                continue

            # QML BAISSIER : Cassure du bas
            if prix < recent_low and not d["waiting_bear"] and not d["waiting_bull"]:
                d["bear_bottom"] = recent_low
                d["bear_top"] = recent_low + ZONE_HEIGHT
                d["waiting_bear"] = True
                print(f"{nom} - QML BAISSIER en attente - Zone: {d['bear_bottom']} - {d['bear_top']}")

            # QML HAUSSIER : Cassure du haut
            if prix > recent_high and not d["waiting_bull"] and not d["waiting_bear"]:
                d["bull_top"] = recent_high
                d["bull_bottom"] = recent_high - ZONE_HEIGHT
                d["waiting_bull"] = True
                print(f"{nom} - QML HAUSSIER en attente - Zone: {d['bull_bottom']} - {d['bull_top']}")

            # SIGNAL BAISSIER
            if d["waiting_bear"]:
                in_zone = d["bear_bottom"] <= prix <= d["bear_top"]
                filtre_ema_ok = ema is None or prix < ema
                if in_zone and filtre_ema_ok:
                    entry = prix
                    sl = d["bear_top"] + 0.2
                    risk = sl - entry
                    tp1 = entry - risk * 1.5
                    tp2 = entry - risk * 2.0
                    msg = f"""🔴 SIGNAL QML BAISSIER - VENTE
📊 {nom}

Zone QML : {d['bear_bottom']:.2f} - {d['bear_top']:.2f}
Entree : {entry:.2f}
SL : {sl:.2f}
TP1 : {tp1:.2f}
TP2 : {tp2:.2f}"""
                    send_telegram(msg)
                    d["last_signal_time"] = now
                    d["waiting_bear"] = False

            # SIGNAL HAUSSIER
            if d["waiting_bull"]:
                in_zone = d["bull_bottom"] <= prix <= d["bull_top"]
                filtre_ema_ok = ema is None or prix > ema
                if in_zone and filtre_ema_ok:
                    entry = prix
                    sl = d["bull_bottom"] - 0.2
                    risk = entry - sl
                    tp1 = entry + risk * 1.5
                    tp2 = entry + risk * 2.0
                    msg = f"""🟢 SIGNAL QML HAUSSIER - ACHAT
📊 {nom}

Zone QML : {d['bull_bottom']:.2f} - {d['bull_top']:.2f}
Entree : {entry:.2f}
SL : {sl:.2f}
TP1 : {tp1:.2f}
TP2 : {tp2:.2f}"""
                    send_telegram(msg)
                    d["last_signal_time"] = now
                    d["waiting_bull"] = False

if __name__ == "__main__":
    asyncio.run(run_bot())
