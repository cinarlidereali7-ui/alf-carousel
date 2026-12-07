"""Facebook sayfasına çoklu fotoğraf, Instagram'a karusel olarak yayınla.

Tek bir Facebook Page access token kullanılır (Instagram API with Facebook Login).
Uzun ömürlü kullanıcı token'ından alınan sayfa token'ının süresi dolmaz.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import requests

VER = os.environ.get("GRAPH_VERSION", "v25.0")
G = f"https://graph.facebook.com/{VER}"


def _token() -> str:
    return os.environ["FB_PAGE_TOKEN"]


def _check(r: requests.Response) -> dict:
    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text[:300]}
    if r.status_code >= 400 or "error" in data:
        err = data.get("error", data)
        raise RuntimeError(f"Graph API hatası {r.status_code}: {err}")
    return data


def publish_facebook(page_id: str, images: list[Path], message: str) -> str:
    media_ids = []
    for p in images:
        with open(p, "rb") as fh:
            r = requests.post(f"{G}/{page_id}/photos", data={
                "published": "false", "access_token": _token()},
                files={"source": (p.name, fh, "image/jpeg")}, timeout=120)
        media_ids.append(_check(r)["id"])
    data = {"message": message, "access_token": _token()}
    for i, mid in enumerate(media_ids):
        data[f"attached_media[{i}]"] = f'{{"media_fbid":"{mid}"}}'
    r = requests.post(f"{G}/{page_id}/feed", data=data, timeout=120)
    return _check(r)["id"]


def _wait_container(cid: str, timeout_s: int = 300) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        r = requests.get(f"{G}/{cid}", params={"fields": "status_code,status",
                                               "access_token": _token()}, timeout=60)
        st = _check(r)
        code = st.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram konteyner hatası: {st}")
        time.sleep(5)
    raise RuntimeError("Instagram konteyneri zamanında hazır olmadı")


def publish_instagram(ig_user_id: str, image_urls: list[str], caption: str, ai_generated: bool = False) -> str:
    children = []
    for url in image_urls:
        r = requests.post(f"{G}/{ig_user_id}/media", data={
            "image_url": url, "is_carousel_item": "true", "access_token": _token()}, timeout=120)
        cid = _check(r)["id"]
        _wait_container(cid)
        children.append(cid)
    data = {"media_type": "CAROUSEL", "children": ",".join(children),
            "caption": caption, "access_token": _token()}
    if ai_generated:
        data["is_ai_generated"] = "true"
    r = requests.post(f"{G}/{ig_user_id}/media", data=data, timeout=120)
    parent = _check(r)["id"]
    _wait_container(parent)
    r = requests.post(f"{G}/{ig_user_id}/media_publish", data={
        "creation_id": parent, "access_token": _token()}, timeout=120)
    return _check(r)["id"]


def whoami() -> dict:
    """Kurulum kontrolü: token hangi sayfaya ait, bağlı Instagram hesabı var mı."""
    r = requests.get(f"{G}/me", params={"fields": "id,name,instagram_business_account{id,username}",
                                        "access_token": _token()}, timeout=60)
    return _check(r)
