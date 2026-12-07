"""Wikipedia'dan kaynak metin, Wikimedia Commons'tan kamu malı fotoğraf bul."""
from __future__ import annotations

import html
import io
import re

import requests
from PIL import Image

UA = "AmericanLoggingForestsBot/1.0 (https://www.youtube.com/@AmericanLoggingForests)"
WP = "https://en.wikipedia.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"

S = requests.Session()
S.headers["User-Agent"] = UA

# Sadece bu lisanslar kabul edilir. Belirsiz olan her şey atlanır.
OK_LICENSES = re.compile(r"^(public domain|pd(-[\w.-]+)?|cc0|cc0 1\.0|no restrictions)$", re.I)


def search_article(query: str) -> str | None:
    r = S.get(WP, params={"action": "query", "list": "search", "srsearch": query,
                          "srlimit": 1, "format": "json"}, timeout=30)
    hits = r.json().get("query", {}).get("search", [])
    return hits[0]["title"] if hits else None


def article_text(title: str, max_chars: int = 14000) -> dict:
    r = S.get(WP, params={"action": "query", "prop": "extracts|info", "explaintext": 1,
                          "inprop": "url", "titles": title, "redirects": 1,
                          "format": "json"}, timeout=30)
    pages = r.json()["query"]["pages"]
    page = next(iter(pages.values()))
    text = page.get("extract", "")
    # Kaynakça ve dış bağlantı bölümlerini at
    text = re.split(r"\n==\s*(See also|References|Notes|External links|Further reading|Bibliography)\s*==", text)[0]
    return {"title": page.get("title", title), "url": page.get("fullurl", ""), "text": text[:max_chars]}


def _image_infos(titles: list[str]) -> list[dict]:
    if not titles:
        return []
    r = S.get(COMMONS, params={"action": "query", "titles": "|".join(titles[:40]),
                               "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime",
                               "iiurlwidth": 1600, "format": "json"}, timeout=30)
    out = []
    for p in r.json().get("query", {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = (meta.get("LicenseShortName", {}).get("value") or "").strip()
        if not OK_LICENSES.match(lic):
            continue
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/tiff"):
            continue
        if min(ii.get("width", 0), ii.get("height", 0)) < 700:
            continue
        if re.search(r"handbill|poster|broadside|advert|map|diagram|chart|letter|page_\d|text", p["title"], re.I):
            continue
        artist = html.unescape(re.sub(r"<[^>]+>", " ", meta.get("Artist", {}).get("value", "")))
        artist = re.sub(r"\s+", " ", artist).strip()
        artist = re.sub(r"(?i)^photographer:\s*", "", artist)
        artist = re.split(r"(?i)\s+publisher:", artist)[0].strip()
        if re.search(r"(?i)unknown", artist) or len(artist) > 40:
            artist = ""
        credit = re.sub(r"<[^>]+>", "", meta.get("Credit", {}).get("value", "")).strip()
        out.append({"title": p["title"], "url": ii.get("thumburl") or ii.get("url"),
                    "page": ii.get("descriptionurl"), "license": lic,
                    "author": artist[:80], "credit": credit[:120]})
    return out


def article_photos(title: str) -> list[dict]:
    r = S.get(WP, params={"action": "query", "prop": "images", "titles": title,
                          "imlimit": 50, "redirects": 1, "format": "json"}, timeout=30)
    pages = r.json()["query"]["pages"]
    imgs = [i["title"] for p in pages.values() for i in p.get("images", [])
            if re.search(r"\.(jpe?g|png|tiff?)$", i["title"], re.I)]
    imgs = [t for t in imgs if not re.search(r"logo|map|icon|flag|seal|symbol|commons-", t, re.I)]
    return _image_infos(imgs)


def commons_search(query: str, limit: int = 30) -> list[dict]:
    r = S.get(COMMONS, params={"action": "query", "list": "search", "srsearch": query,
                               "srnamespace": 6, "srlimit": limit, "format": "json"}, timeout=30)
    titles = [h["title"] for h in r.json().get("query", {}).get("search", [])]
    return _image_infos(titles)


def download(info: dict) -> Image.Image:
    r = S.get(info["url"], timeout=60)
    r.raise_for_status()
    img = Image.open(io.BytesIO(r.content))
    img.load()
    return img.convert("RGB")


def find_photos(title: str, image_queries: list[str], used: set[str], want: int = 3) -> list[dict]:
    found: list[dict] = []
    seen = set(used)
    for info in article_photos(title):
        if info["title"] not in seen:
            found.append(info); seen.add(info["title"])
    for q in image_queries:
        if len(found) >= want:
            break
        for info in commons_search(q):
            if info["title"] not in seen:
                found.append(info); seen.add(info["title"])
            if len(found) >= want:
                break
    return found[:want]
