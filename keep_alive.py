from flask import Flask, jsonify
from threading import Thread

app = Flask('')
_diagnostic_provider = None

def set_diagnostic_provider(provider_fn):
    global _diagnostic_provider
    _diagnostic_provider = provider_fn

@app.route('/')
def home():
    return "Bot is alive!", 200

@app.route('/ping')
def ping():
    return "Pong! Bot is running!", 200

@app.route('/health')
def health():
    payload = {"status": "healthy", "bot": "online"}
    if callable(_diagnostic_provider):
        try:
            diag = _diagnostic_provider()
            if isinstance(diag, dict):
                payload.update(diag)
        except Exception:
            pass
    return jsonify(payload), 200

@app.route('/status')
def status():
    return jsonify({"message": "Discord bot is running", "code": 200}), 200

def run():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()
