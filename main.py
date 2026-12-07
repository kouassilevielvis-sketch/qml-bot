import os
import json
import asyncio
import websockets
import urllib.request
import time

DERIV_TOKEN = os.getenv("DERIV_TOKEN", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# 2 adresses Deriv, si la 1ere est bloquee on essaie la 2eme
URLS = [
    "wss://ws.binaryws.com/websockets/v3?app_id=1089",
    "wss://ws.derivws.com/websockets/v3?app_id=1089",
]

SYMBOL = "R_100"
prices = []

def send_telegram(text):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram non configure")
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        data = json.dumps({"chat_id": TELEGRAM_CHAT_ID, "text": text}).encode()
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)
        print("Telegram envoye")
    except Exception as e:
        print(f"Erreur Telegram: {e}")

async def run_bot():
    send_telegram("✅ Bot QML demarre - Connexion a Deriv...")
    print("Demarrage du bot...")

    while True:
        for uri in URLS:
            try:
                print(f"Tentative connexion: {uri}")
                async with websockets.connect(
                    uri,
                    extra_headers={"Origin": "https://app.deriv.com"},
                    ping_interval=30,
                    ping_timeout=20,
                    close_timeout=10
                ) as ws:
                    print("Connecte a Deriv !")

                    # Autorisation Deriv
                    await ws.send(json.dumps({"authorize": DERIV_TOKEN}))
                    auth = json.loads(await ws.recv())
                    print(f"Auth reponse: {auth}")
                    if "error" in auth:
                        send_telegram(f"❌ Erreur Deriv Token: {auth['error']['message']}")
                        print("Token invalide, pause 60s")
                        await asyncio.sleep(60)
                        break

                    send_telegram("✅ Connecte a Deriv avec succes ! Bot en attente de signaux...")

                    # Demande les ticks R_100
                    await ws.send(json.dumps({"ticks": SYMBOL}))

                    async for msg in ws:
                        data = json.loads(msg)
                        if "tick" in data:
                            price = float(data["tick"]["quote"])
                            prices.append(price)
                            if len(prices) > 20:
                                prices.pop(0)

                            # Strategie simple : si prix monte 5 fois de suite = signal
                            if len(prices) >= 6:
                                last_6 = prices[-6:]
                                if all(last_6[i] < last_6[i+1] for i in range(5)):
                                    send_telegram(f"📈 SIGNAL HAUSSE {SYMBOL}\nPrix: {price}\nQML: Possible Buy")
                                    prices.clear()
                                elif all(last_6[i] > last_6[i+1] for i in range(5)):
                                    send_telegram(f"📉 SIGNAL BAISSE {SYMBOL}\nPrix: {price}\nQML: Possible Sell")
                                    prices.clear()

            except Exception as e:
                print(f"Echec connexion {uri}: {e}")
                # On essaie l'autre URL
                continue

        print("Toutes les connexions ont echoue, nouvelle tentative dans 15s...")
        await asyncio.sleep(15)

if __name__ == "__main__":
    asyncio.run(run_bot())
