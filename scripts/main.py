"""American Logging Forests otomasyonu.

Komutlar:
  python scripts/main.py check                  # token ve hesap bağlantısını kontrol et
  python scripts/main.py prepare [--topic "..."] # konu seç, yaz, görselleri çiz -> posts/<klasör>
  python scripts/main.py publish --base-url URL  # bekleyen gönderiyi FB + IG'ye yayınla
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import publish  # noqa: E402
import render  # noqa: E402
import wiki  # noqa: E402
import writer  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text())
HISTORY = ROOT / "history.json"
TOPICS = ROOT / "topics.txt"
PENDING = ROOT / "pending.json"
VIDEOS = json.loads((ROOT / "videos.json").read_text()) if (ROOT / "videos.json").exists() else []


def find_video(topic: str, post: dict | None = None) -> dict | None:
    """Bu konuya ait YouTube videosu: önce elle eşleştirme, sonra Claude'un önerisi."""
    for v in VIDEOS:
        if topic.lower() in [t.lower() for t in v.get("topics", [])]:
            return v
    vid = (post or {}).get("related_video_id")
    for v in VIDEOS:
        if vid and v["id"] == vid:
            return v
    return None


def load_history() -> list[dict]:
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50]


def next_topics(history: list[dict]) -> list[tuple[str, str]]:
    used = {h["topic"].lower() for h in history}
    rows = []
    for line in TOPICS.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        topic, _, search = line.partition("|")
        topic, search = topic.strip(), (search.strip() or topic.strip())
        if topic.lower() not in used:
            rows.append((topic, search))
    if len(rows) < 3:
        new = writer.suggest_topics([h["topic"] for h in history] + [r[0] for r in rows])
        with TOPICS.open("a") as fh:
            for t in new:
                fh.write(f"{t['topic']} | {t['wikipedia_search']}\n")
                rows.append((t["topic"], t["wikipedia_search"]))
    return rows


def prepare(forced_topic: str | None = None) -> Path:
    history = load_history()
    used_photos = {p for h in history for p in h.get("photos", [])}
    candidates = [(forced_topic, forced_topic)] if forced_topic else next_topics(history)

    for topic, search in candidates[:4]:
        title = wiki.search_article(search)
        if not title:
            print(f"[atla] Wikipedia makalesi yok: {topic}")
            continue
        src = wiki.article_text(title)
        if len(src["text"]) < 1500:
            print(f"[atla] kaynak çok kısa: {title}")
            continue
        post = writer.write_post(topic, src["title"], src["text"],
                                 CONFIG.get("slides_min", 6), CONFIG.get("slides_max", 8), VIDEOS)
        photo_infos = wiki.find_photos(src["title"], post.get("image_queries", []), used_photos, 3)
        if not photo_infos:
            print(f"[atla] kamu malı fotoğraf bulunamadı: {title}")
            continue
        photos = [wiki.download(i) for i in photo_infos]

        authors = sorted({i["author"] for i in photo_infos if i["author"]})
        credit = (", ".join(authors[:2]) + ", ") if authors else ""
        post["source_line"] = (f"Source: Wikipedia, \"{src['title']}\". "
                               f"Photos: {credit}public domain, via Wikimedia Commons.")

        day = dt.datetime.utcnow().strftime("%Y-%m-%d-%H%M")
        out = ROOT / "posts" / f"{day}-{slugify(topic)}"
        video = find_video(topic, post)
        cta = CONFIG["end_cta_video"] if video else CONFIG["end_cta"]
        render.render_carousel(post, photos, out, CONFIG["handle"], cta,
                               seed=len(history) + 1)
        meta = {"topic": topic, "source": src, "photos": photo_infos, "post": post,
                "folder": str(out.relative_to(ROOT))}
        meta["source"].pop("text", None)
        save_json(out / "post.json", meta)
        save_json(PENDING, {"folder": meta["folder"]})
        print(f"[hazır] {topic} -> {meta['folder']}")
        return out
    raise SystemExit("Uygun konu bulunamadı.")


def build_caption(meta: dict, platform: str) -> str:
    post = meta["post"]
    tags = " ".join(t if t.startswith("#") else "#" + t for t in post.get("hashtags", [])[:6])
    src = f"Source: Wikipedia, \"{meta['source']['title']}\". Photos: public domain, Wikimedia Commons."
    video = find_video(meta["topic"], post)
    if video and platform == "facebook":
        yt = f"We made a full video about this one: https://youtu.be/{video['id']}"
    elif video:
        yt = f"We made a full video about this one: \"{video['title']}\". Link in bio."
    elif platform == "facebook":
        yt = f"More stories like this on YouTube: {CONFIG['youtube_url']}"
    else:
        yt = "More stories like this on our YouTube channel, link in bio."
    return f"{post['caption']}\n\n{yt}\n\n{src}\n\n{tags}".strip()


def do_publish(base_url: str) -> None:
    if not PENDING.exists():
        raise SystemExit("Bekleyen gönderi yok.")
    folder = ROOT / json.loads(PENDING.read_text())["folder"]
    meta = json.loads((folder / "post.json").read_text())
    images = sorted(folder.glob("*.jpg"))
    video = find_video(meta["topic"], meta["post"])
    result = {"topic": meta["topic"], "folder": meta["folder"],
              "video": video["id"] if video else None,
              "photos": [p["title"] for p in meta["photos"]],
              "time": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z"}

    if os.environ.get("PUBLISH_FACEBOOK", "1") == "1":
        result["facebook_id"] = publish.publish_facebook(
            os.environ["FB_PAGE_ID"], images, build_caption(meta, "facebook"))
        print("[facebook] yayınlandı:", result["facebook_id"])
    if os.environ.get("PUBLISH_INSTAGRAM", "1") == "1":
        urls = [f"{base_url.rstrip('/')}/{meta['folder']}/{p.name}" for p in images]
        result["instagram_id"] = publish.publish_instagram(
            os.environ["IG_USER_ID"], urls, build_caption(meta, "instagram"))
        print("[instagram] yayınlandı:", result["instagram_id"])

    history = load_history()
    history.append(result)
    save_json(HISTORY, history)
    PENDING.unlink()


def prune(days: int = 14) -> None:
    """Yayınlanmış eski gönderilerin JPEG'lerini sil (post.json kalır). Depo şişmesin."""
    cutoff = dt.datetime.utcnow() - dt.timedelta(days=days)
    for folder in (ROOT / "posts").glob("*"):
        try:
            when = dt.datetime.strptime(folder.name[:15], "%Y-%m-%d-%H%M")
        except ValueError:
            continue
        if when < cutoff:
            for jpg in folder.glob("*.jpg"):
                jpg.unlink()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    p = sub.add_parser("prepare"); p.add_argument("--topic")
    p = sub.add_parser("publish"); p.add_argument("--base-url", required=True)
    sub.add_parser("prune")
    a = ap.parse_args()
    if a.cmd == "check":
        print(json.dumps(publish.whoami(), indent=2))
    elif a.cmd == "prepare":
        prepare(a.topic or None)
    elif a.cmd == "prune":
        prune()
    else:
        do_publish(a.base_url)


if __name__ == "__main__":
    main()
