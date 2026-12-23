import html
import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

STATE_FILE = "news_state.json"
MAX_ITEMS_PER_RUN = 8

RSS_FEEDS = [
    ("VnExpress", "https://vnexpress.net/rss/tin-moi-nhat.rss"),
    ("Tuổi Trẻ", "https://tuoitre.vn/rss/tin-moi-nhat.rss"),
    ("Thanh Niên", "https://thanhnien.vn/rss/home.rss"),
    ("Dân Trí", "https://dantri.com.vn/rss/home.rss"),
]


def clean_text(raw: str) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def fetch_xml(url: str) -> bytes | None:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; DiscordNewsBot/1.0)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read()
    except Exception as exc:
        print(f"[WARN] Không lấy được RSS {url}: {exc}")
        return None


def parse_feed(source: str, xml_bytes: bytes) -> list[dict]:
    items = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        print(f"[WARN] Lỗi parse XML {source}: {exc}")
        return items

    for item in root.findall(".//item"):
        title = clean_text(item.findtext("title", ""))
        link = clean_text(item.findtext("link", ""))
        if title and link:
            items.append({"source": source, "title": title, "link": link})
    return items


def load_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return {"sent_links": []}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data.get("sent_links"), list):
            return {"sent_links": data["sent_links"]}
    except Exception:
        pass
    return {"sent_links": []}


def save_state(links: list[str]) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"sent_links": links[-500:]}, f, ensure_ascii=False, indent=2)
        f.write("\n")


def send_webhook(webhook_url: str, embeds: list[dict]) -> None:
    payload = json.dumps({"embeds": embeds}).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "DiscordNewsBot/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            print(f"[OK] Đã gửi {len(embeds)} tin (HTTP {resp.status}).")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Webhook lỗi HTTP {exc.code}: {body}") from exc


def main() -> None:
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook_url:
        raise RuntimeError("Thiếu secret DISCORD_WEBHOOK_URL.")

    state = load_state()
    sent_set = set(state["sent_links"])
    new_items = []

    for source, url in RSS_FEEDS:
        xml_bytes = fetch_xml(url)
        if not xml_bytes:
            continue
        for item in parse_feed(source, xml_bytes):
            if item["link"] in sent_set:
                continue
            sent_set.add(item["link"])
            state["sent_links"].append(item["link"])
            new_items.append(item)
            if len(new_items) >= MAX_ITEMS_PER_RUN:
                break
        if len(new_items) >= MAX_ITEMS_PER_RUN:
            break

    if not new_items:
        print("[INFO] Không có tin mới để gửi.")
        return

    embeds = [
        {
            "title": item["title"][:256],
            "url": item["link"],
            "footer": {"text": item["source"]},
            "color": 0x2B6CB0,
        }
        for item in new_items
    ]

    send_webhook(webhook_url, embeds)
    save_state(state["sent_links"])


if __name__ == "__main__":
    main()
