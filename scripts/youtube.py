"""Kanala yeni video yüklendi mi? YouTube RSS akışından bakar (API anahtarı gerekmez)."""
from __future__ import annotations

import xml.etree.ElementTree as ET

import requests

NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}


def feed_urls(channel_id: str) -> list[str]:
    # Önce Shorts'suz uzun videolar listesi, olmazsa kanalın tüm akışı
    return [f"https://www.youtube.com/feeds/videos.xml?playlist_id=UULF{channel_id[2:]}",
            f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"]


def latest_videos(channel_id: str) -> list[dict]:
    last_err = None
    for url in feed_urls(channel_id):
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 ALF-bot"})
            if r.status_code != 200:
                last_err = f"{url} -> {r.status_code}"
                continue
            root = ET.fromstring(r.content)
            out = []
            for e in root.findall("a:entry", NS):
                vid = e.findtext("yt:videoId", default="", namespaces=NS)
                title = e.findtext("a:title", default="", namespaces=NS)
                pub = e.findtext("a:published", default="", namespaces=NS)
                desc = e.findtext("media:group/media:description", default="", namespaces=NS)
                if vid:
                    out.append({"id": vid, "title": title, "published": pub, "description": desc[:1500]})
            return out
        except Exception as exc:  # ağ hatası: bir sonraki adresi dene
            last_err = str(exc)
    raise RuntimeError(f"YouTube akışı okunamadı: {last_err}")
