import asyncio
import xml.etree.ElementTree as ET
from flask import Flask, jsonify, request
from threading import Thread

app = Flask('')
_diagnostic_provider = None
_websub_loop = None
_websub_callback = None


def set_diagnostic_provider(provider_fn):
    global _diagnostic_provider
    _diagnostic_provider = provider_fn


def set_youtube_websub_handler(loop, async_callback):
    global _websub_loop, _websub_callback
    _websub_loop = loop
    _websub_callback = async_callback


@app.route('/websub/youtube', methods=['GET', 'POST'])
def youtube_websub():
    if request.method == 'GET':
        mode = request.args.get("hub.mode", "")
        challenge = request.args.get("hub.challenge", "")
        topic = request.args.get("hub.topic", "")
        if (
            mode in ("subscribe", "unsubscribe")
            and challenge
            and topic.startswith("https://www.youtube.com/xml/feeds/videos.xml?channel_id=UC")
        ):
            return challenge, 200, {"Content-Type": "text/plain; charset=utf-8"}
        return "Invalid WebSub verification", 400

    try:
        raw_body = request.data
        if raw_body and _websub_loop and _websub_callback:
            root = ET.fromstring(raw_body)
            ns = {
                "atom": "http://www.w3.org/2005/Atom",
                "yt": "http://www.youtube.com/xml/schemas/2015",
            }
            for entry in root.findall("atom:entry", ns):
                vid_el = entry.find("yt:videoId", ns)
                cid_el = entry.find("yt:channelId", ns)
                vid = vid_el.text.strip() if vid_el is not None and vid_el.text else ""
                cid = cid_el.text.strip() if cid_el is not None and cid_el.text else ""
                if cid and vid and not _websub_loop.is_closed():
                    asyncio.run_coroutine_threadsafe(_websub_callback(cid, vid), _websub_loop)
    except Exception:
        pass
    return "OK", 200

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
                if diag.get("is_leader") is False:
                    payload["status"] = "standby"
                    payload["bot"] = "standby"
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
