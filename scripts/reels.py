"""Kanalın kendi Shorts videolarını Instagram Reels ve Facebook Reels olarak paylaş.

Videolar shorts/ klasöründe durur. GitHub'ın tarayıcıdan yükleme sınırı yüzünden
büyük dosyalar parçalı yüklenebilir: shorts/ID.mp4.part00, .part01 ... Bu betik
parçaları birleştirir.

Sıra shorts.json dosyasındadır. Her kayıt:
  {"id": YouTube Short ID, "file": "shorts/ID.mp4", "long_id": uzun videonun ID'si,
   "long_title": uzun videonun adı, "description": Short açıklaması,
   "facebook_id": null, "instagram_id": null, "posted": null}

Kullanım:
  python scripts/reels.py next      # sıradaki Short'u paylaş
  python scripts/reels.py status    # sırayı göster
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from publish import G, _check, _token  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "shorts.json"


def load() -> list[dict]:
    return json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else []


def save(items: list[dict]) -> None:
    QUEUE.write_text(json.dumps(items, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def video_path(item: dict) -> Path | None:
    """Dosya tek parçaysa onu, parçalıysa birleştirilmiş geçici kopyayı döndür."""
    f = ROOT / item["file"]
    if f.exists():
        return f
    parts = sorted(f.parent.glob(f.name + ".part*"))
    if not parts:
        return None
    out = Path(tempfile.gettempdir()) / f.name
    with open(out, "wb") as w:
        for p in parts:
            w.write(p.read_bytes())
    return out


# Yorum -> DM akışı (12 Aralık 2026): Meta Business Suite > Gelen Kutusu > Otomasyonlar'da
# "Yorumdan mesaja" kuralları var. Bu kelimelerden biri yorumlanınca uzun videonun linki ve
# abone ol linki otomatik DM ile gider. Yeni bir uzun video için yeni kelime eklenecekse
# hem buraya hem Business Suite'e eklenmeli. Videoların sonundaki "COMMENT X" kartı da aynı kelime.
DM_KEYWORDS = {
    "wvbVBE_xQI4": "FLUME",   # The Fastest Way Down the Mountain Was a Water Chute With No Brakes
    "rKdPUwzT_KY": "SLACK",   # Why Loggers Left Slack in a Cable Holding 3 Tons of Timber
    "KqxomRJizNw": "DONKEY",  # He Pulled 30-Ton Logs He Could Never See
}
SUBSCRIBE_URL = "https://www.youtube.com/@AmericanLoggingForests?sub_confirmation=1"


def caption(item: dict, platform: str) -> str:
    """Short'un kendi açıklaması kullanılır (Tatyana'nın yazdığı metin).
    Instagram: "Full story" satırı yerine yorum çağrısı (DM ile link gider), kelime yoksa bio'ya yönlendirme.
    Facebook: "Full story" satırının altına uzun videonun linki ve abone ol linki."""
    text = item["description"].strip()
    text = re.sub(r"[ \t]*#shorts\b", "", text, flags=re.I)  # YouTube'a özel etiket
    long_id = item.get("long_id")
    kw = DM_KEYWORDS.get(long_id or "")
    if long_id:
        link = f"https://youtu.be/{long_id}"
        if platform == "facebook":
            new = rf"\g<0>\n{link}\nSubscribe for more: {SUBSCRIBE_URL}"
        elif kw:
            new = f"Want the full film? Comment {kw} and we'll DM you the link."
        else:
            new = r"\g<0> (link in bio)"
        text, n = re.subn(r"^Full story:.*$", lambda m: m.expand(new) if "\\g<0>" in new else new,
                          text, count=1, flags=re.M)
        if n == 0:
            if platform == "facebook":
                text += f"\n\nFull story on our YouTube channel: {link}\nSubscribe for more: {SUBSCRIBE_URL}"
            elif kw:
                text += f"\n\nWant the full film? Comment {kw} and we'll DM you the link."
            else:
                text += "\n\nFull story on our YouTube channel. Link in bio."
    if item.get("ai_visuals", True):
        # Meta, gerçekçi yapay zekâ görsellerinde etiket istiyor (2 Aralık 2026'dan beri).
        text += "\n\nSome scenes in this video were made with AI."
    return text


def _upload_bytes(url: str, path: Path) -> dict:
    size = path.stat().st_size
    with open(path, "rb") as fh:
        r = requests.post(url, data=fh, timeout=600, headers={
            "Authorization": f"OAuth {_token()}", "offset": "0", "file_size": str(size)})
    return _check(r)


def publish_instagram_reel(ig_user_id: str, path: Path, text: str, ai: bool = True) -> str:
    base = {"media_type": "REELS", "upload_type": "resumable", "caption": text,
            "share_to_feed": "true", "access_token": _token()}
    r = requests.post(f"{G}/{ig_user_id}/media", data={**base, "is_ai_generated": "true"} if ai else base,
                      timeout=120)
    if ai and r.status_code >= 400 and "is_ai_generated" in r.text:
        # Etiketsiz paylaşmak erişimi düşürüyor; o yüzden hiç paylaşma, uyarı aç.
        raise RuntimeError("Instagram AI etiketini kabul etmedi; etiketsiz paylaşılmadı. " + r.text[:300])
    data = _check(r)
    cid = data["id"]
    upload_url = data.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{G.rsplit('/', 1)[1]}/{cid}"
    _upload_bytes(upload_url, path)
    t0 = time.time()
    while time.time() - t0 < 900:
        st = _check(requests.get(f"{G}/{cid}", params={
            "fields": "status_code,status", "access_token": _token()}, timeout=60))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram Reels işlenemedi: {st}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram Reels 15 dakikada işlenmedi")
    r = requests.post(f"{G}/{ig_user_id}/media_publish", data={
        "creation_id": cid, "access_token": _token()}, timeout=120)
    return _check(r)["id"]


def facebook_video_source(video_id: str) -> str:
    """Facebook'a yüklenmiş videonun herkese açık mp4 adresi (Instagram'a video_url olarak verilir)."""
    st = _check(requests.get(f"{G}/{video_id}", params={"fields": "source", "access_token": _token()},
                             timeout=60))
    if not st.get("source"):
        raise RuntimeError(f"Facebook videosunun adresi alınamadı: {st}")
    return st["source"]


def publish_instagram_reel_url(ig_user_id: str, video_url: str, text: str, ai: bool = True) -> str:
    """Yedek yol: dosya yüklemek yerine Instagram'a videonun adresini ver."""
    data = {"media_type": "REELS", "video_url": video_url, "caption": text,
            "share_to_feed": "true", "access_token": _token()}
    if ai:
        data["is_ai_generated"] = "true"
    cid = _check(requests.post(f"{G}/{ig_user_id}/media", data=data, timeout=120))["id"]
    t0 = time.time()
    while time.time() - t0 < 900:
        st = _check(requests.get(f"{G}/{cid}", params={
            "fields": "status_code,status", "access_token": _token()}, timeout=60))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram Reels (video_url) işlenemedi: {st}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram Reels (video_url) 15 dakikada işlenmedi")
    r = requests.post(f"{G}/{ig_user_id}/media_publish", data={
        "creation_id": cid, "access_token": _token()}, timeout=120)
    return _check(r)["id"]


def repo_video_urls(item: dict, path: Path) -> list[str]:
    """İkinci yedek yol (22 Aralık 2026): videonun tek parça hâlini depoda ayrı bir dala koyup
    herkese açık adresini ver. jsDelivr videoyu video/mp4 olarak sunar; raw.githubusercontent yedek.
    Sadece GitHub Actions içinde çalışır (push yetkisi orada var)."""
    import subprocess
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        raise RuntimeError("GITHUB_REPOSITORY yok; depo adresiyle deneme sadece Actions'ta çalışır.")
    rel = f"reels_media/{item['id']}.mp4"
    branch = f"reels-media-{item['id']}"
    git = ["git", "-c", "user.name=alf-bot", "-c", "user.email=alf-bot@users.noreply.github.com"]
    cur = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout.strip()
    subprocess.run(["git", "stash", "--include-untracked"], cwd=ROOT, check=True)
    try:
        subprocess.run(["git", "checkout", "-q", "-B", branch], cwd=ROOT, check=True)
        (ROOT / "reels_media").mkdir(exist_ok=True)
        (ROOT / rel).write_bytes(path.read_bytes())
        subprocess.run(["git", "add", "-f", rel], cwd=ROOT, check=True)
        subprocess.run(git + ["commit", "-q", "-m", f"Instagram için video: {item['id']}"], cwd=ROOT, check=True)
        subprocess.run(["git", "push", "-q", "-f", "origin", f"{branch}:{branch}"], cwd=ROOT, check=True)
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                             check=True).stdout.strip()
    finally:
        subprocess.run(["git", "checkout", "-q", "-f", cur], cwd=ROOT, check=False)
        subprocess.run(["git", "stash", "pop"], cwd=ROOT, check=False)
    return [f"https://cdn.jsdelivr.net/gh/{repo}@{sha}/{rel}",
            f"https://raw.githubusercontent.com/{repo}/{sha}/{rel}"]


def publish_facebook_reel(page_id: str, path: Path, text: str, ai: bool = True) -> str:
    r = requests.post(f"{G}/{page_id}/video_reels", data={
        "upload_phase": "start", "access_token": _token()}, timeout=120)
    data = _check(r)
    vid = data["video_id"]
    upload_url = data.get("upload_url") or f"https://rupload.facebook.com/video-upload/{G.rsplit('/', 1)[1]}/{vid}"
    _upload_bytes(upload_url, path)
    finish = {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
              "description": text, "access_token": _token()}
    if ai:
        # Facebook'un resmi "AI info" etiketi. Açıklamadaki not tek başına yetmiyor:
        # etiketsiz gerçekçi AI videoları önerilerden çıkarılıyor.
        finish["is_ai_generated"] = "true"
    r = requests.post(f"{G}/{page_id}/video_reels", data=finish, timeout=120)
    if ai and r.status_code >= 400 and "is_ai_generated" in r.text:
        raise RuntimeError("Facebook AI etiketini kabul etmedi; etiketsiz paylaşılmadı. " + r.text[:300])
    _check(r)
    return vid


def next_item(items: list[dict]) -> dict | None:
    for it in items:
        if not it.get("posted") and video_path(it):
            return it
    return None


def hours_since_last(items: list[dict]) -> float | None:
    times = [datetime.strptime(i["posted"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
             for i in items if i.get("posted")]
    if not times:
        return None
    return (datetime.now(timezone.utc) - max(times)).total_seconds() / 3600


def fb_repost(items: list[dict]) -> bool:
    """Facebook'tan silinip yeniden yüklenecek (etiketsiz paylaşılmış) Reels'leri sırayla yükle.
    Günde en fazla bir tane. True dönerse bu çalışmada iş yapıldı ya da beklendi demektir."""
    if os.environ.get("PUBLISH_FACEBOOK", "1") != "1":
        return False
    todo = [i for i in items if i.get("posted") and not i.get("facebook_id") and video_path(i)]
    if not todo:
        return False
    done = [datetime.strptime(i["fb_reposted"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            for i in items if i.get("fb_reposted")]
    if done:
        h = (datetime.now(timezone.utc) - max(done)).total_seconds() / 3600
        if h < 20:
            print(f"Facebook yeniden yükleme: son yükleme {h:.0f} saat önce, yarını bekliyor.")
            return True
    it = todo[0]
    path = video_path(it)
    print(f"Facebook'a etiketli yeniden yükleniyor: {it['id']}")
    it["facebook_id"] = publish_facebook_reel(os.environ["FB_PAGE_ID"], path, caption(it, "facebook"),
                                              ai=it.get("ai_visuals", True))
    it["fb_reposted"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    save(items)
    print("Facebook Reels:", it["facebook_id"])
    return True


CHANNEL_ID = "UCXl-SIUsn_MArTXEkt0VfmA"


def _norm(t: str) -> str:
    t = t.replace("&amp;", "&").replace("&#39;", "'").replace("&quot;", '"').replace("\u2019", "'")
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def youtube_shorts() -> dict[str, str]:
    """Kanalın YouTube'da yayınlanmış Short'ları: {normalize başlık: yayın zamanı}."""
    url = f"https://www.youtube.com/feeds/videos.xml?playlist_id=UUSH{CHANNEL_ID[2:]}"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    out = {}
    for m in re.finditer(r"<entry>.*?<title>(.*?)</title>.*?<published>(.*?)</published>", r.text, re.S):
        out[_norm(m.group(1))] = m.group(2)
    return out


def next_from_youtube(items: list[dict]) -> dict | None:
    """Tatyana'nın YouTube düzenini takip et: YouTube'da yayınlanmış ama bizde henüz paylaşılmamış
    ilk Short (YouTube yayın sırasına göre). YouTube'da yoksa paylaşılmaz; Tatyana ara verirse biz de veririz."""
    yt = youtube_shorts()
    ready = [(yt[_norm(i["yt_title"])], n, i) for n, i in enumerate(items)
             if i.get("yt_title") and not i.get("posted") and _norm(i["yt_title"]) in yt and video_path(i)]
    if not ready:
        return None
    return sorted(ready, key=lambda x: (x[0], x[1]))[0][2]


def cmd_next() -> int:
    items = load()
    if fb_repost(items):
        return 0
    # 15 Aralık 2026'dan beri: Reels, Tatyana'nın YouTube'a yüklediği Short'ları takip eder.
    # Bir Short YouTube'da çıktığı gün (akşam kontrolünde) Instagram ve Facebook'a da gider.
    # Elle çalıştırmada ONLY_ID verilirse o Short paylaşılır (YouTube beklenmez).
    only = os.environ.get("ONLY_ID", "").strip()
    if only:
        # Instagram'ın 3 kez reddettiği (sadece Facebook'ta kalan) bir Short da elle yeniden denenebilir;
        # Facebook'ta zaten olduğu için oraya tekrar gitmez, sadece Instagram denenir.
        it = next((i for i in items if i["id"] == only and (not i.get("posted") or (
            i.get("ig_skipped") and not i.get("instagram_id")))), None)
    elif any(i.get("yt_title") for i in items if not i.get("posted")):
        it = next_from_youtube(items)
        if not it:
            print("YouTube'da yeni çıkan ve bizde paylaşılmamış Short yok; bugün Reels yok.")
            return 0
    else:
        it = next_item(items)
    if not it:
        print("Paylaşılacak Short yok (sıra boş ya da dosyası yüklenmemiş).")
        return 0
    # YouTube'u takip eden Short'larda takvimi YouTube belirler, 44 saat beklemesi uygulanmaz.
    follows_youtube = bool(it.get("yt_title"))
    # Bir Short'a özel bekleme süresi verilebilir (min_hours), yoksa varsayılan 44 saat: Tatyana YouTube'a iki günde bir Short yüklüyor, Reels de aynı düzende çıkar.
    min_hours = float(it.get("min_hours") or os.environ.get("REELS_MIN_HOURS", "44"))
    h = hours_since_last(items)
    if os.environ.get("FORCE") != "1" and not follows_youtube and h is not None and h < min_hours:
        print(f"Son Reels {h:.0f} saat önce paylaşıldı, {min_hours:.0f} saat dolmadan yenisi paylaşılmaz.")
        return 0
    path = video_path(it)
    mb = path.stat().st_size / 1e6
    print(f"Paylaşılıyor: {it['id']} ({mb:.1f} MB)")
    errors = []
    fb_on = os.environ.get("PUBLISH_FACEBOOK", "1") == "1"
    ig_on = os.environ.get("PUBLISH_INSTAGRAM", "1") == "1"
    # Bir platform önceki denemede başarılıysa tekrar paylaşma.
    ig_error = None
    if ig_on and not it.get("instagram_id"):
        try:
            it["instagram_id"] = publish_instagram_reel(os.environ["IG_USER_ID"], path, caption(it, "instagram"),
                                                       ai=it.get("ai_visuals", True))
            print("Instagram Reels:", it["instagram_id"])
        except Exception as e:
            ig_error = e
            print("Instagram dosya yüklemesi başarısız, Facebook videosunun adresiyle denenecek:", e)
        save(items)
    if fb_on and not it.get("facebook_id"):
        try:
            it["facebook_id"] = publish_facebook_reel(os.environ["FB_PAGE_ID"], path, caption(it, "facebook"),
                                                     ai=it.get("ai_visuals", True))
            print("Facebook Reels:", it["facebook_id"])
        except Exception as e:
            errors.append(f"Facebook: {e}")
        save(items)
    if ig_on and not it.get("instagram_id") and it.get("facebook_id"):
        # Yedek yol (14 Aralık 2026'da Instagram'ın dosya yüklemesi "Request processing failed" verdi):
        # aynı video Facebook'ta yayında, onun mp4 adresini Instagram'a veriyoruz.
        try:
            time.sleep(20)  # Facebook'un videoyu işlemesi için kısa bekleme
            src = facebook_video_source(it["facebook_id"])
            it["instagram_id"] = publish_instagram_reel_url(os.environ["IG_USER_ID"], src, caption(it, "instagram"),
                                                           ai=it.get("ai_visuals", True))
            print("Instagram Reels (Facebook adresiyle):", it["instagram_id"])
            ig_error = None
        except Exception as e:
            fb_err = e
            print("Instagram (Facebook adresiyle) başarısız, depodaki kopyanın adresiyle denenecek:", e)
            repo_err = None
            try:
                for url in repo_video_urls(it, path):
                    try:
                        it["instagram_id"] = publish_instagram_reel_url(
                            os.environ["IG_USER_ID"], url, caption(it, "instagram"), ai=it.get("ai_visuals", True))
                        print("Instagram Reels (depo adresiyle):", it["instagram_id"], url)
                        break
                    except Exception as e2:
                        repo_err = e2
                        print("Olmadı:", url, e2)
            except Exception as e3:
                repo_err = e3
            if not it.get("instagram_id"):
                errors.append(f"Instagram: ilk deneme: {ig_error}; Facebook adresi: {fb_err}; depo adresi: {repo_err}")
            ig_error = None
        save(items)
    if ig_error:
        errors.append(f"Instagram: {ig_error}")
    if ig_on and not it.get("instagram_id"):
        # Instagram üst üste 3 kez reddederse sıra tıkanmasın: Facebook'ta yayındaysa geç, uyarı yine açılır.
        it["ig_failures"] = it.get("ig_failures", 0) + 1
        if it["ig_failures"] >= 3 and it.get("facebook_id") and not it.get("ig_skipped"):
            it["ig_skipped"] = True
            it["posted"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            errors.append("Instagram 3 kez reddetti; bu Short sadece Facebook'ta kaldı, sıra devam ediyor.")
        save(items)
    if it.get("instagram_id") and it.pop("ig_skipped", None):
        it["ig_retried"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        save(items)
    elif (not ig_on or it.get("instagram_id")) and (not fb_on or it.get("facebook_id")):
        it["posted"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        save(items)
    if errors:
        raise RuntimeError("; ".join(errors))
    return 0


def cmd_status() -> int:
    for it in load():
        state = it.get("posted") or ("dosya yok" if not video_path(it) else "sırada")
        print(f"{it['id']}  {state}  {it.get('long_title', '')}")
    print("\nÖrnek Instagram açıklaması:\n")
    items = load()
    if items:
        print(caption(items[0], "instagram"))
        print("\nÖrnek Facebook açıklaması:\n")
        print(caption(items[0], "facebook"))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    sys.exit({"next": cmd_next, "status": cmd_status}[cmd]())
