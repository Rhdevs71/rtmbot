"""Unduh gambar Tarot Rider-Waite (public domain) untuk aset bot.

Dijalankan sekali secara lokal: python tools/fetch_tarot_assets.py
Sumber: Wikimedia Commons, dek Rider-Waite 1909 (public domain).
"""

import json
import os
import time
import urllib.parse
import urllib.request
from io import BytesIO

from PIL import Image

DECK_PATH = "data/tarot_deck.json"
OUT_DIR = "assets/tarot"
API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "RTMbot-asset-fetch/1.0"
TARGET_WIDTH = 300
WEBP_QUALITY = 82

SUIT_CODE = {"Wands": "Wands", "Cups": "Cups", "Swords": "Swords", "Pentacles": "Pents"}

RANK_NUMBER = {
    "Ace": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5, "Six": 6, "Seven": 7,
    "Eight": 8, "Nine": 9, "Ten": 10, "Page": 11, "Knight": 12, "Queen": 13, "King": 14,
}


def title_variants(card):
    if card.get("arcana") == "Major Arcana":
        number = int(card.get("number", 0))
        name = card.get("name", "")
        without_the = name[4:] if name.startswith("The ") else name
        variants = [
            f"RWS Tarot {number:02d} {without_the}.jpg",
            f"RWS Tarot {number:02d} {name}.jpg",
        ]
        if "Wheel" in without_the:
            variants.append(f"RWS Tarot {number:02d} Wheel of Fortune.jpg")
        if without_the.startswith("Judge"):
            variants.append(f"RWS Tarot {number:02d} Judgement.jpg")
            variants.append(f"RWS Tarot {number:02d} Judgment.jpg")
        return variants
    rank_name = card.get("name", "").split(" of ")[0]
    rank = RANK_NUMBER.get(rank_name)
    suit = SUIT_CODE.get(card.get("suit", ""), card.get("suit", ""))
    if not rank:
        return []
    return [f"{suit}{rank:02d}.jpg"]


def open_with_retry(request, timeout=45, attempts=4):
    delay = 8
    for attempt in range(attempts):
        try:
            return urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 503) or attempt == attempts - 1:
                raise
            time.sleep(delay)
            delay *= 2
        except urllib.error.URLError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay)
            delay *= 2


def api_image_info(titles):
    result = {}
    for start in range(0, len(titles), 25):
        chunk = titles[start:start + 25]
        query = urllib.parse.urlencode({
            "action": "query",
            "format": "json",
            "prop": "imageinfo",
            "iiprop": "url",
            "iiurlwidth": str(TARGET_WIDTH),
            "titles": "|".join("File:" + title for title in chunk),
        })
        request = urllib.request.Request(API + "?" + query, headers={"User-Agent": USER_AGENT})
        response = open_with_retry(request, timeout=30)
        with response:
            payload = json.loads(response.read().decode("utf-8"))
        pages = payload.get("query", {}).get("pages", {})
        for page in pages.values():
            title = page.get("title", "").replace("File:", "", 1)
            info = (page.get("imageinfo") or [{}])[0]
            result[title] = {
                "missing": bool(page.get("missing")),
                "url": info.get("thumburl") or info.get("url"),
            }
        time.sleep(1.5)
    return result


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    response = open_with_retry(request, timeout=45)
    with response:
        return response.read()


def convert_to_webp(raw):
    image = Image.open(BytesIO(raw)).convert("RGB")
    width, height = image.size
    if width > TARGET_WIDTH:
        height = round(height * TARGET_WIDTH / width)
        width = TARGET_WIDTH
        image = image.resize((width, height), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    image.save(buffer, format="WEBP", quality=WEBP_QUALITY, method=6)
    return buffer.getvalue()


def main():
    deck = json.load(open(DECK_PATH, encoding="utf-8"))
    os.makedirs(OUT_DIR, exist_ok=True)

    candidates = {}
    for card in deck:
        for title in title_variants(card):
            candidates.setdefault(title, []).append(card)

    info = api_image_info(sorted(candidates))
    manifest = {}
    missing = []
    saved = 0
    for card in deck:
        target = os.path.join(OUT_DIR, card["id"] + ".webp")
        chosen = None
        for title in title_variants(card):
            entry = info.get(title)
            if entry and not entry["missing"] and entry.get("url"):
                chosen = (title, entry["url"])
                break
        if not chosen:
            missing.append(card["id"])
            continue
        title, url = chosen
        manifest[card["id"]] = {"file": card["id"] + ".webp", "source": title}
        if os.path.exists(target) and os.path.getsize(target) > 0:
            saved += 1
            continue
        try:
            raw = download(url)
            data = convert_to_webp(raw)
        except Exception as error:
            missing.append(card["id"] + " (" + type(error).__name__ + ")")
            continue
        with open(target, "wb") as handle:
            handle.write(data)
        saved += 1
        time.sleep(0.6)

    with open(os.path.join(OUT_DIR, "manifest.json"), "w", encoding="utf-8") as handle:
        json.dump({
            "license": "Rider-Waite-Smith 1909, public domain (Wikimedia Commons)",
            "width": TARGET_WIDTH,
            "format": "webp",
            "cards": manifest,
        }, handle, ensure_ascii=False, indent=2)

    print("TERSIMPAN:", saved, "dari", len(deck))
    if missing:
        print("GAGAL:", len(missing))
        for item in missing:
            print("  -", item)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
