"""Günlük sağlık kontrolü ve rapor.

Kontrol edilenler:
  - Facebook token'ı çalışıyor mu, sayfa ve Instagram hesabı erişilebilir mi
  - Instagram 24 saatlik paylaşım limiti
  - Son başarılı paylaşım ne zaman (otomasyon durdu mu)
  - Claude API çalışıyor mu, bakiye hatası var mı
  - Tahmini harcama ve kalan bakiye
  - Claude API anahtarının bitiş tarihi
  - Sırada kaç konu kaldı, YouTube akışı okunuyor mu
Sorun varsa GitHub Issue açar (e-posta bildirimi gelir). Raporu reports/latest.md'ye yazar.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alerts  # noqa: E402
import youtube  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text())
G = f"https://graph.facebook.com/{os.environ.get('GRAPH_VERSION', 'v25.0')}"
NOW = dt.datetime.now(dt.timezone.utc)


def load(name: str, default):
    p = ROOT / name
    return json.loads(p.read_text()) if p.exists() else default


def cost_of(entries: list[dict]) -> float:
    prices = CONFIG.get("prices_per_mtok", {})
    total = 0.0
    for e in entries:
        pin, pout = prices.get(e.get("model", ""), [2, 10])
        total += e.get("in", 0) / 1e6 * pin + e.get("out", 0) / 1e6 * pout
    return total


def main() -> None:
    problems: list[str] = []
    lines: list[str] = [f"# ALF sağlık raporu – {NOW:%Y-%m-%d %H:%M} UTC", ""]
    token = os.environ.get("FB_PAGE_TOKEN", "")
    page_id = os.environ.get("FB_PAGE_ID", "")
    ig_id = os.environ.get("IG_USER_ID", "")

    # 1) Facebook sayfası
    try:
        r = requests.get(f"{G}/{page_id}", params={"fields": "name,followers_count,fan_count",
                                                   "access_token": token}, timeout=30).json()
        if "error" in r:
            raise RuntimeError(r["error"].get("message"))
        lines.append(f"- Facebook sayfası: **{r.get('name')}**, takipçi: {r.get('followers_count', r.get('fan_count', '?'))}")
    except Exception as e:
        problems.append(f"Facebook token'ı ya da sayfa erişimi çalışmıyor: {e}")

    # 2) Instagram hesabı ve limit
    try:
        r = requests.get(f"{G}/{ig_id}", params={"fields": "username,followers_count,media_count",
                                                 "access_token": token}, timeout=30).json()
        if "error" in r:
            raise RuntimeError(r["error"].get("message"))
        lines.append(f"- Instagram: **@{r.get('username')}**, takipçi: {r.get('followers_count')}, gönderi: {r.get('media_count')}")
        lim = requests.get(f"{G}/{ig_id}/content_publishing_limit",
                           params={"fields": "quota_usage,config", "access_token": token}, timeout=30).json()
        d = (lim.get("data") or [{}])[0]
        used, total = d.get("quota_usage"), (d.get("config") or {}).get("quota_total")
        lines.append(f"- Instagram 24 saatlik API paylaşım kullanımı: {used} / {total}")
        if used is not None and total and used >= total * 0.8:
            problems.append(f"Instagram paylaşım limiti dolmak üzere: {used}/{total}")
        media = requests.get(f"{G}/{ig_id}/media", params={"fields": "caption,like_count,comments_count,timestamp",
                                                         "limit": 7, "access_token": token}, timeout=30).json()
        if media.get("data"):
            lines += ["", "## Son Instagram gönderileri", "", "| Tarih | Beğeni | Yorum | Başlangıç |", "|---|---|---|---|"]
            for m in media["data"]:
                cap = (m.get("caption") or "").replace("\n", " ").replace("|", "/")[:60]
                lines.append(f"| {m.get('timestamp', '')[:10]} | {m.get('like_count', '?')} | {m.get('comments_count', '?')} | {cap} |")
            lines.append("")
    except Exception as e:
        problems.append(f"Instagram hesabına erişilemiyor: {e}")

    # 3) Son paylaşım
    history = load("history.json", [])
    if history:
        last = dt.datetime.fromisoformat(history[-1]["time"].replace("Z", "+00:00"))
        hours = (NOW - last).total_seconds() / 3600
        lines.append(f"- Son paylaşım: {history[-1]['topic']} ({hours:.0f} saat önce)")
        week = [h for h in history if (NOW - dt.datetime.fromisoformat(h["time"].replace("Z", "+00:00"))).days < 7]
        lines.append(f"- Son 7 günde paylaşım: {len(week)}")
        if os.environ.get("AUTOPOST") == "true" and hours > CONFIG.get("max_hours_without_post", 30):
            problems.append(f"Otomasyon açık ama {hours:.0f} saattir paylaşım yapılmadı. Actions sekmesindeki son çalışmalara bak.")
    else:
        lines.append("- Henüz kayıtlı paylaşım yok")

    # 4) Claude API: küçük bir deneme çağrısı (maliyeti ihmal edilebilir)
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
            "content-type": "application/json"},
            json={"model": "claude-haiku-5-5", "max_tokens": 5,
                  "messages": [{"role": "user", "content": "ok"}]}, timeout=60)
        if r.status_code >= 400:
            raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
        lines.append("- Claude API: çalışıyor")
    except Exception as e:
        msg = str(e)
        if any(k in msg.lower() for k in ("credit", "billing", "balance")):
            problems.append("Claude Console bakiyesi bitti. platform.claude.com → Billing bölümünden bakiye yükle.")
        else:
            problems.append(f"Claude API çağrısı başarısız: {msg}")

    # 5) Harcama tahmini
    spend = load("spend.json", [])
    budget = CONFIG.get("api_budget", {})
    since = budget.get("since", "2000-01-01")
    spent = cost_of([s for s in spend if s.get("date", "") >= since])
    month = cost_of([s for s in spend if s.get("date", "")[:7] == f"{NOW:%Y-%m}"])
    remaining = budget.get("topped_up_usd", 0) - spent
    lines.append(f"- Tahmini Claude harcaması: bu ay ${month:.2f}, {since} tarihinden beri ${spent:.2f}")
    lines.append(f"- Tahmini kalan bakiye: ${remaining:.2f} (Console'daki gerçek bakiyeyi ara sıra kontrol et)")
    if remaining < budget.get("warn_below_usd", 3):
        problems.append(f"Claude bakiyesi azalıyor: tahmini ${remaining:.2f} kaldı. Bakiye yükledikten sonra "
                        "config.json içindeki api_budget değerlerini güncelle.")

    # 6) Anahtar bitiş tarihi
    exp = CONFIG.get("anthropic_key_expires")
    if exp:
        days = (dt.date.fromisoformat(exp) - NOW.date()).days
        lines.append(f"- Claude API anahtarının bitmesine {days} gün var ({exp})")
        if days < 30:
            problems.append(f"Claude API anahtarı {days} gün sonra bitiyor. Yeni anahtar oluşturup GitHub Secret'ı güncelle.")

    # 7) Konular ve YouTube akışı
    used_topics = {h["topic"].lower() for h in history}
    left = [l for l in (ROOT / "topics.txt").read_text().splitlines()
            if l.strip() and not l.startswith("#") and l.split("|")[0].strip().lower() not in used_topics]
    queue = load("video_queue.json", [])
    lines.append(f"- Sırada bekleyen konu: {len(left)}, tanıtılacak yeni video: {len(queue)}")
    shorts = load("shorts.json", [])
    waiting = [s for s in shorts if not s.get("posted")]
    lines.append(f"- Reels sırasında bekleyen Short: {len(waiting)}")
    if os.environ.get("AUTOPOST") == "true" and shorts and not waiting:
        problems.append("Reels sırası boş. Tatyana'dan yeni Short'ları iste ve sisteme ekle.")
    try:
        vids = youtube.latest_videos(CONFIG["channel_id"])
        lines.append(f"- YouTube akışı okunuyor, son video: {vids[0]['title'] if vids else '-'}")
    except Exception as e:
        lines.append(f"- YouTube akışı okunamadı (geçici olabilir): {e}")

    lines += ["", "## Sorunlar", ""] + ([f"- {p}" for p in problems] or ["- Yok, her şey yolunda."])
    rep = ROOT / "reports"
    rep.mkdir(exist_ok=True)
    (rep / "latest.md").write_text("\n".join(lines) + "\n")
    if NOW.weekday() == 0:
        (rep / f"week-{NOW:%Y-%m-%d}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

    if problems:
        alerts.open_issue("ALF: dikkat gereken sorun var",
                          "\n".join(f"- {p}" for p in problems) + "\n\nAyrıntılı rapor: reports/latest.md")


if __name__ == "__main__":
    main()
