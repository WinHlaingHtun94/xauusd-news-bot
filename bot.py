import os
import json
import time
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
SEEN_FILE = "seen_links.json"

client = genai.Client(api_key=GEMINI_API_KEY)

RSS_FEEDS = [
    "https://www.forexlive.com/feed/news",
    "https://www.fxstreet.com/rss/news",
    "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664",
]

KEYWORDS = [
    "gold", "xau", "fed", "powell", "rate", "inflation", "cpi",
    "tariff", "war", "ceasefire", "iran", "israel", "russia", "ukraine",
    "trump", "dollar", "treasury", "yield", "geopolitical", "sanction", "trade balance", "gdp"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

JUNK_PHRASES = [
    "high risk warning", "advisory disclaimer", "investinglive is not an investment advisor",
    "trading foreign exchange carries", "black friday", "find more insights"
]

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

def is_relevant(title: str, summary: str) -> bool:
    text = f"{title} {summary}".lower()
    return any(k in text for k in KEYWORDS)

def fetch_full_article(url: str, fallback_summary: str) -> str:
    try:
        res = requests.get(url, headers=HEADERS, timeout=12)
        soup = BeautifulSoup(res.text, "html.parser")
        
        # Footer, Nav, Sidebar, Aside တွေကို အရင်ဖယ်ရှားမယ်
        for tag in soup(["footer", "nav", "aside", "script", "style"]):
            tag.decompose()

        container = soup.find("article") or soup.find("main") or soup
        paragraphs = [p.get_text(" ", strip=True) for p in container.find_all("p")]
        
        clean_paras = []
        for p in paragraphs:
            lower_p = p.lower()
            if len(p) > 45 and not any(junk in lower_p for junk in JUNK_PHRASES):
                clean_paras.append(p)

        full_text = "\n\n".join(clean_paras)
        return full_text if len(full_text) > 150 else fallback_summary
    except Exception:
        return fallback_summary

def translate_and_analyze_xau(title: str, full_text: str) -> str:
    prompt = f"""
အောက်ပါ အင်္ဂလိပ်သတင်းကို မြန်မာဘာသာသို့ ဘာသာပြန်ပြီး XAUUSD (ရွှေဈေး) အပေါ် သက်ရောက်နိုင်ခြေ AI Summary ကို မဖြစ်မနေ ထည့်သွင်းပေးပါ။
Website ကြော်ငြာများနှင့် Disclaimer စာသားများ ပါနေပါက လုံးဝ ဘာသာမပြန်ဘဲ ချန်လှပ်ပါ။

အောက်ပါ Format အတိုင်း တိတိကျကျ ရေးပေးပါ —

📊 XAUUSD AI Summary & သုံးသပ်ချက်
• လားရာ (Bias): [Bullish 🟢 / Bearish 🔴 / Neutral ⚪ တစ်ခုခု ရွေးပါ]
• Impact အဆင့်: [High / Medium / Low]
• ဘာဖြစ်နိုင်လဲ: [ဒီသတင်းကြောင့် US Dollar၊ အတိုးနှုန်း သို့မဟုတ် Safe-haven ဝယ်လိုအားမှတစ်ဆင့် ရွှေဈေး (XAUUSD) အပေါ် ဘယ်လို အကျိုးသက်ရောက်နိုင်လဲ ဆိုတာကို Trader တစ်ယောက် နားလည်လွယ်အောင် မြန်မာလို ၂ ကြောင်းမှ ၃ ကြောင်း အတိုချုံး ရှင်းပြပါ]

━━━━━━━━━━━━━━━━━━
📰 သတင်းအပြည့်အစုံ ဘာသာပြန်

[ခေါင်းစဉ်နှင့် သတင်းစာပိုဒ်အားလုံးကို အကျဉ်းမချုံးဘဲ အချက်အလက်နှင့် ဂဏန်းများ အတိအကျအတိုင်း မြန်မာလို အပြည့်အစုံ ဘာသာပြန်ပါ]

Title: {title}

Article:
{full_text[:6000]}
"""
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return (response.text or "").strip()
    except Exception as e:
        return f"ဘာသာပြန်/သုံးသပ်ချက် Error: {e}\n\n{title}\n{full_text[:1000]}"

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

            if is_relevant(title, summary) and sent_count < 4:
                full_text = fetch_full_article(link, summary)
                result = translate_and_analyze_xau(title, full_text)
                final_msg = f"{result}\n\n🔗 မူရင်းလင့်ခ်: {link}"
                send_telegram_chunked(final_msg)
                sent_count += 1
                time.sleep(2)

    if updated:
        save_seen(seen_links)

if __name__ == "__main__":
    main()
