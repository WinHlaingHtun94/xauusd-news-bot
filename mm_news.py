import os
import json
import time
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
BOT_TOKEN = os.environ["MM_BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
SEEN_FILE = "seen_mm_links.json"

client = genai.Client(api_key=GEMINI_API_KEY)

RSS_FEEDS = [
    "https://www.theguardian.com/world/myanmar/rss",
    "https://www.irrawaddy.com/feed",
    "https://myanmar-now.org/en/feed/",
    "https://feeds.bbci.co.uk/news/world/asia/rss.xml",
    "https://www.aljazeera.com/xml/rss/all.xml",
]

KEYWORDS = [
    "myanmar", "burma", "yangon", "mandalay", "naypyidaw",
    "rohingya", "asean", "junta", "nug", "arakan", "kachin", "shan", "karen", "chin", "sagaing"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

def load_seen() -> set:
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()

def save_seen(seen: set):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(list(seen)[-500:], f, indent=2)

def is_myanmar_related(title: str, summary: str) -> bool:
    text = f"{title} {summary}".lower()
    return any(k in text for k in KEYWORDS)

def fetch_full_article(url: str, fallback_summary: str) -> str:
    try:
        res = requests.get(url, headers=HEADERS, timeout=12, allow_redirects=True)
        soup = BeautifulSoup(res.text, "html.parser")
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        clean_paras = [p for p in paragraphs if len(p) > 45]
        full_text = "\n\n".join(clean_paras)
        return full_text if len(full_text) > 150 else fallback_summary
    except Exception:
        return fallback_summary

def translate_myanmar_news(title: str, full_text: str) -> str:
    prompt = f"""
အောက်ပါ နိုင်ငံတကာသတင်းဌာနမှ တင်ထားသော မြန်မာနိုင်ငံဆိုင်ရာ အင်္ဂလိပ်သတင်း ခေါင်းစဉ်နှင့် စာသားအပြည့်အစုံကို မြန်မာဘာသာသို့ ဘာသာပြန်ပြီး အောက်ဆုံးတွင် အတိုချုံး အနှစ်ချုပ် (AI Summary) ထည့်သွင်းပေးပါ။

အောက်ပါ ပုံစံအတိုင်း တိတိကျကျ ထုတ်ပေးပါ —

[အပိုင်း ၁: သတင်းအပြည့်အစုံ ဘာသာပြန်]
- ခေါင်းစဉ်နှင့် စာပိုဒ်အားလုံးကို အကျဉ်းမချုံးဘဲ အချက်အလက်၊ ဂဏန်းနှင့် အမည်နာမ တစ်ခုမှ မချန်လှပ်ဘဲ မူရင်းအတိုင်း သဘာဝကျကျ မြန်မာလို အပြည့်အစုံ ဘာသာပြန်ပါ။

━━━━━━━━━━━━━━━━━━
📌 AI Summary (အဓိက အနှစ်ချုပ်)
• ဘာအကြောင်းလဲ: [သတင်း၏ အဓိက အကြောင်းအရာကို မြန်မာလို ၂ ကြောင်းဖြင့် တိုတိုရှင်းရှင်း ဖော်ပြပါ]
• ဘယ်သူတွေ/ဘယ်ဒေသတွေ ပါဝင်လဲ: [အဓိက ပါဝင်ပတ်သက်သူများ သို့မဟုတ် ဒေသများ]

Title: {title}

Article:
{full_text[:8000]}
"""
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return (response.text or "").strip()
    except Exception as e:
        return f"ဘာသာပြန် Error: {e}\n\n{title}\n{full_text[:1000]}"

def send_telegram_chunked(text: str):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    max_len = 3800
    chunks = [text[i:i + max_len] for i in range(0, len(text), max_len)]

    for chunk in chunks:
        payload = {
            "chat_id": CHAT_ID,
            "text": chunk,
            "disable_web_page_preview": True,
        }
        try:
            requests.post(url, json=payload, timeout=10)
            time.sleep(1)
        except Exception as e:
            print("Telegram error:", e)

def main():
    seen_links = load_seen()
    updated = False
    sent_count = 0

    for feed_url in RSS_FEEDS:
        feed = feedparser.parse(feed_url)
        for entry in feed.entries[:6]:
            link = entry.get("link", "").strip()
            title = entry.get("title", "").strip()
            summary = BeautifulSoup(entry.get("summary", ""), "html.parser").get_text(" ", strip=True)

            if not link or link in seen_links:
                continue

            seen_links.add(link)
            updated = True

            if is_myanmar_related(title, summary) and sent_count < 4:
                full_text = fetch_full_article(link, summary)
                result = translate_myanmar_news(title, full_text)
                final_msg = f"🇲🇲 World News on Myanmar\n\n{result}\n\n🔗 မူရင်းလင့်ခ်: {link}"
                send_telegram_chunked(final_msg)
                sent_count += 1
                time.sleep(2)

    if updated:
        save_seen(seen_links)

if __name__ == "__main__":
    main()
