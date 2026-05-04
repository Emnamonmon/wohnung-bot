import os
import re
import json
import time
import hashlib
import requests
from pathlib import Path
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

# ---------- LOAD ENV ----------
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL_SECONDS", "60"))

print("BOT_TOKEN:", BOT_TOKEN)
print("CHAT_ID:", CHAT_ID)

if not BOT_TOKEN or not CHAT_ID:
    raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID")

# ---------- SETTINGS ----------
SEEN_FILE = "seen_apartments.json"

TARGET_AREAS = [
    "neukölln", "neukoelln",
    "friedrichshain", "kreuzberg",
    "lichtenberg"
]

SITES = {
    "HOWOGE": "https://www.howoge.de/immobiliensuche/wohnungssuche.html",
    "WBM": "https://www.wbm.de/wohnungen-berlin/angebote/",
    "Gewobag": "https://www.gewobag.de/fuer-mietinteressentinnen/mietangebote/",
}

# ---------- HELPERS ----------
def load_seen():
    if not os.path.exists(SEEN_FILE):
        return set()
    with open(SEEN_FILE, "r") as f:
        return set(json.load(f))

def save_seen(seen):
    with open(SEEN_FILE, "w") as f:
        json.dump(list(seen), f)

def send(msg):
    requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": msg},
        timeout=10
    )

def normalize(text):
    return " ".join(text.lower().split())

def extract_size(text):
    match = re.search(r"(\d+)\s*m", text)
    return int(match.group(1)) if match else None

def is_relevant(text):
    text = normalize(text)

    # WBS filter
    if "wbs" not in text:
        return False

    if any(x in text for x in ["wbs 140", "wbs 160", "wbs 180"]):
        return False

    # Area filter
    if not any(area in text for area in TARGET_AREAS):
        return False

    # Size filter
    size = extract_size(text)
    if size and size > 50:
        return False

    return True

def make_id(url):
    return hashlib.md5(url.encode()).hexdigest()

# ---------- SCRAPER ----------
def scrape():
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        for name, url in SITES.items():
            try:
                page.goto(url, timeout=60000)
                page.wait_for_timeout(3000)

                links = page.locator("a").all()

                for link in links:
                    try:
                        title = normalize(link.inner_text())
                        href = link.get_attribute("href")

                        if not title or not href:
                            continue

                        if href.startswith("/"):
                            root = "/".join(url.split("/")[:3])
                            href = root + href

                        text = title + " " + href

                        if is_relevant(text):
                            results.append((name, title, href))

                    except:
                        continue

            except:
                continue

        browser.close()

    return results

# ---------- MAIN ----------
def main():
    seen = load_seen()

    send("🏠 Bot started!")

    while True:
        try:
            listings = scrape()

            for site, title, url in listings:
                uid = make_id(url)

                if uid in seen:
                    continue

                seen.add(uid)

                send(f"🏠 {site}\n{title}\n{url}")

            save_seen(seen)

        except Exception as e:
            print("ERROR:", e)
            send(f"⚠️ Error: {e}")

        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()