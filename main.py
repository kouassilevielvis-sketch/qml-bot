import os
import json
import asyncio
import websockets
import urllib.request
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

# === FAUX SERVEUR WEB POUR RENDER ===
# Render veut un port ouvert, sinon il coupe le bot.
# Ce petit serveur dit juste "Bot is running" a Render.
def start_fake_server():
    port = int(os.environ.get("PORT", 10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Bot QML is running")
        def log_message(self, *a):
            pass
    try:
        HTTPServer(("0.0.0.0", port), H).serve_forever()
    except Exception as e:
        print(f"Fake server erreur: {e}")

threading.Thread(target=start_fake_server, daemon=True).start()
# === FIN FAUX SERVEUR ===

DERIV_TOKEN = os.getenv("DERIV_TOKEN", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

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

                    await ws.send(json.dumps({"authorize": DERIV_TOKEN}))
                    auth = json.loads(await ws.recv())
                    print(f"Auth reponse: {auth}")
                    if "error" in auth:
                        send_telegram(f"❌ Erreur Deriv Token: {auth['error']['message']}")
                        print("Token invalide, pause 60s")
                        await asyncio.sleep(60)
                        break

                    send_telegram("✅ Connecte a Deriv avec succes ! Bot en attente de signaux...")

                    await ws.send(json.dumps({"ticks": SYMBOL}))

                    async for msg in ws:
                        data = json.loads(msg)
                        if "tick" in data:
                            price = float(data["tick"]["quote"])
                            prices.append(price)
                            if len(prices) > 20:
                                prices.pop(0)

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
                continue

        print("Toutes les connexions ont echoue, nouvelle tentative dans 15s...")
        await asyncio.sleep(15)

if __name__ == "__main__":
    asyncio.run(run_bot())
