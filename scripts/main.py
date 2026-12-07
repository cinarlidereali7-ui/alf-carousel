"""American Logging Forests otomasyonu.

Komutlar:
  python scripts/main.py check                          # token ve hesap bağlantısı
  python scripts/main.py check-videos                   # kanala yeni video geldi mi, geldiyse sıraya al
  python scripts/main.py prepare [--topic ..] [--sponsor ..]  # konu seç, yaz, kartları çiz
  python scripts/main.py publish --base-url URL         # bekleyen gönderiyi FB + IG'ye yayınla
  python scripts/main.py prune                          # eski görselleri sil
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
import youtube  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text())
HISTORY = ROOT / "history.json"
TOPICS = ROOT / "topics.txt"
PENDING = ROOT / "pending.json"
VIDEOS_F = ROOT / "videos.json"
QUEUE_F = ROOT / "video_queue.json"
SEEN_F = ROOT / "yt_seen.json"
SPEND_F = ROOT / "spend.json"
SKIPPED_F = ROOT / "skipped.json"


def load(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


VIDEOS = load(VIDEOS_F, [])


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


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50]


# ------------------------------------------------------------------ yeni videolar

def check_videos() -> None:
    vids = youtube.latest_videos(CONFIG["channel_id"])
    seen = load(SEEN_F, None)
    if seen is None:
        # İlk çalışma: mevcut videoları "görüldü" say, sıraya alma
        save_json(SEEN_F, [v["id"] for v in vids])
        print(f"[youtube] ilk kayıt: {len(vids)} video görüldü olarak işaretlendi")
        return
    queue = load(QUEUE_F, [])
    known = set(seen) | {v["id"] for v in VIDEOS} | {q["id"] for q in queue}
    for v in vids:
        if v["id"] in known:
            continue
        print(f"[youtube] yeni video: {v['title']}")
        queue.append({"id": v["id"], "title": v["title"], "description": v.get("description", "")})
        VIDEOS.append({"id": v["id"], "title": v["title"], "topics": [], "added": dt.date.today().isoformat()})
        seen.append(v["id"])
    save_json(SEEN_F, seen)
    save_json(QUEUE_F, queue)
    save_json(VIDEOS_F, VIDEOS)


# ------------------------------------------------------------------ konu seçimi

def next_topics(history: list[dict]) -> list[tuple[str, str, str | None]]:
    """(konu, wikipedia araması, tanıtılan video id) listesi. Yeni videolar önce gelir."""
    rows: list[tuple[str, str, str | None]] = []
    queue = load(QUEUE_F, [])
    for q in queue[:1]:
        try:
            t = writer.video_topic(q["title"], q.get("description", ""))
            rows.append((t["topic"], t["wikipedia_search"], q["id"]))
        except Exception as e:
            print(f"[youtube] video konusu çıkarılamadı: {e}")
    used = {h["topic"].lower() for h in history} | {t.lower() for t in load(SKIPPED_F, [])}
    for line in TOPICS.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        topic, _, search = line.partition("|")
        topic, search = topic.strip(), (search.strip() or topic.strip())
        if topic.lower() not in used:
            rows.append((topic, search, None))
    if len(rows) < 3:
        new = writer.suggest_topics([h["topic"] for h in history] + [r[0] for r in rows])
        with TOPICS.open("a") as fh:
            for t in new:
                fh.write(f"{t['topic']} | {t['wikipedia_search']}\n")
                rows.append((t["topic"], t["wikipedia_search"], None))
    return rows


def skip_topic(topic: str, why: str) -> None:
    """Bu konu bir daha denenmesin (kaynak uyuşmadı, fotoğraf yok vb.)."""
    print(f"[atla] {topic}: {why}")
    sk = load(SKIPPED_F, [])
    if topic not in sk:
        sk.append(topic)
        save_json(SKIPPED_F, sk)


def drop_from_queue(video_id: str) -> None:
    save_json(QUEUE_F, [q for q in load(QUEUE_F, []) if q["id"] != video_id])


def brand_problem(post: dict, sponsor: str | None) -> str | None:
    """Anlaşmalı bir markanın adı sponsorlu olmayan bir gönderide geçiyorsa örtülü reklam riski var."""
    text = writer.post_text(post).lower()
    for b in CONFIG.get("brand_partners", []):
        if b.lower() in text and (not sponsor or sponsor.lower() != b.lower()):
            return b
    return None


def prepare(forced_topic: str | None = None, sponsor: str | None = None) -> Path:
    history = load(HISTORY, [])
    used_photos = {p for h in history for p in h.get("photos", [])}
    candidates = [(forced_topic, forced_topic, None)] if forced_topic else next_topics(history)

    for topic, search, teaser_id in candidates[:6]:
        title = wiki.search_article(search)
        if not title:
            print(f"[atla] Wikipedia makalesi yok: {topic}")
            if teaser_id:
                drop_from_queue(teaser_id)
            continue
        src = wiki.article_text(title)
        if len(src["text"]) < 1500:
            print(f"[atla] kaynak çok kısa: {title}")
            if teaser_id:
                drop_from_queue(teaser_id)
            continue
        try:
            post = writer.write_post(topic, src["title"], src["text"],
                                     CONFIG.get("slides_min", 6), CONFIG.get("slides_max", 8), VIDEOS)
        except writer.SourceMismatch as e:
            skip_topic(topic, str(e))
            if teaser_id:
                drop_from_queue(teaser_id)
            continue
        if teaser_id:
            post["related_video_id"] = teaser_id
        brand = brand_problem(post, sponsor)
        if brand:
            print(f"[atla] anlaşmalı marka '{brand}' sponsorsuz gönderide geçiyor: {topic}")
            continue
        photo_infos = wiki.find_photos(src["title"], post.get("image_queries", []), used_photos, 3)
        if not photo_infos:
            skip_topic(topic, "Türkiye'de de serbest olan fotoğraf bulunamadı")
            if teaser_id:
                drop_from_queue(teaser_id)
            continue
        photos = [wiki.download(i) for i in photo_infos]

        authors = sorted({i["author"] for i in photo_infos if i["author"]})
        credit = (", ".join(authors[:2]) + ", ") if authors else ""
        post["source_line"] = (f"Text source: Wikipedia, \"{src['title']}\" (CC BY-SA). "
                               f"Photos: {credit}public domain, via Wikimedia Commons.")

        day = dt.datetime.utcnow().strftime("%Y-%m-%d-%H%M")
        out = ROOT / "posts" / f"{day}-{slugify(topic)}"
        if teaser_id:
            # Konu-video eşleşmesini kalıcı yap
            for v in VIDEOS:
                if v["id"] == teaser_id and topic not in v.setdefault("topics", []):
                    v["topics"].append(topic)
            save_json(VIDEOS_F, VIDEOS)
            drop_from_queue(teaser_id)
        video = find_video(topic, post)
        cta = CONFIG["end_cta_video"] if video else CONFIG["end_cta"]
        label = f"REKLAM · AD — {sponsor}" if sponsor else None
        render.render_carousel(post, photos, out, CONFIG["handle"], cta, seed=len(history) + 1, label=label)
        meta = {"topic": topic, "source": src, "photos": photo_infos, "post": post,
                "folder": str(out.relative_to(ROOT)), "teaser": bool(teaser_id), "sponsor": sponsor}
        meta["source"].pop("text", None)
        save_json(out / "post.json", meta)
        save_json(PENDING, {"folder": meta["folder"]})
        print(f"[hazır] {topic} -> {meta['folder']}")
        return out
    raise SystemExit("Uygun konu bulunamadı.")


# ------------------------------------------------------------------ yayın

def build_caption(meta: dict, platform: str) -> str:
    post = meta["post"]
    tags = " ".join(t if t.startswith("#") else "#" + t for t in post.get("hashtags", [])[:6])
    src = (f"Text source: Wikipedia, \"{meta['source']['title']}\" (CC BY-SA). "
           "Photos: public domain, Wikimedia Commons.")
    video = find_video(meta["topic"], post)
    if video and meta.get("teaser"):
        yt = (f"New on our YouTube channel: https://youtu.be/{video['id']}" if platform == "facebook"
              else f"New on our YouTube channel: \"{video['title']}\". Link in bio.")
    elif video and platform == "facebook":
        yt = f"We made a full video about this one: https://youtu.be/{video['id']}"
    elif video:
        yt = f"We made a full video about this one: \"{video['title']}\". Link in bio."
    elif platform == "facebook":
        yt = f"More stories like this on YouTube: {CONFIG['youtube_url']}"
    else:
        yt = "More stories like this on our YouTube channel, link in bio."
    head = ""
    if meta.get("sponsor"):
        # Ticari Reklam Yönetmeliği m.23/A: ilk bakışta görünür, diğer etiketlerden önce,
        # "Reklam" ibaresi + reklam verenin adı. ABD izleyicisi için "Ad / Paid partnership".
        s = meta["sponsor"]
        head = (f"Reklam | Ad: {s} ile iş birliği / Paid partnership with {s}.\n"
                "Metin yapay zekâ desteğiyle hazırlandı / Text written with AI assistance.\n\n")
    return f"{head}{post['caption']}\n\n{yt}\n\n{src}\n\n{tags}".strip()


def do_publish(base_url: str) -> None:
    if not PENDING.exists():
        raise SystemExit("Bekleyen gönderi yok.")
    folder = ROOT / json.loads(PENDING.read_text())["folder"]
    meta = json.loads((folder / "post.json").read_text())
    images = sorted(folder.glob("*.jpg"))
    video = find_video(meta["topic"], meta["post"])
    result = {"topic": meta["topic"], "folder": meta["folder"],
              "video": video["id"] if video else None, "teaser": meta.get("teaser", False),
              "sponsor": meta.get("sponsor"),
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

    history = load(HISTORY, [])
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


def record_spend(purpose: str) -> None:
    if not writer.USAGE:
        return
    spend = load(SPEND_F, [])
    today = dt.date.today().isoformat()
    for u in writer.USAGE:
        spend.append({"date": today, "purpose": purpose, **u})
    save_json(SPEND_F, spend[-5000:])
    writer.USAGE.clear()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    sub.add_parser("check-videos")
    p = sub.add_parser("prepare"); p.add_argument("--topic"); p.add_argument("--sponsor")
    p = sub.add_parser("publish"); p.add_argument("--base-url", required=True)
    sub.add_parser("prune")
    a = ap.parse_args()
    try:
        if a.cmd == "check":
            print(json.dumps(publish.whoami(), indent=2))
        elif a.cmd == "check-videos":
            check_videos()
        elif a.cmd == "prepare":
            prepare(a.topic or None, (a.sponsor or "").strip() or None)
        elif a.cmd == "prune":
            prune()
        else:
            do_publish(a.base_url)
    except writer.BillingError as e:
        import alerts
        alerts.open_issue("ALF: Claude bakiyesi bitti, paylaşım durdu",
                          f"{e}\n\nplatform.claude.com → Billing bölümünden bakiye yükle.")
        raise
    finally:
        record_spend(a.cmd)


if __name__ == "__main__":
    main()
