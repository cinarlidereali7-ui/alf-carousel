"""Sorun olunca GitHub'da Issue aç. GitHub, depo sahibine bunu e-posta ile bildirir."""
from __future__ import annotations

import os

import requests


def open_issue(title: str, body: str, label: str = "alf-uyari") -> None:
    repo = os.environ.get("GITHUB_REPOSITORY")
    token = os.environ.get("GITHUB_TOKEN")
    if not repo or not token:
        print(f"[uyarı] {title}\n{body}")
        return
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    api = f"https://api.github.com/repos/{repo}/issues"
    # Aynı başlıkta açık bir uyarı varsa yeni Issue açma, altına yorum yaz
    existing = requests.get(api, headers=h, params={"state": "open", "labels": label, "per_page": 50}, timeout=30)
    if existing.ok:
        for it in existing.json():
            if it.get("title") == title:
                requests.post(f"{api}/{it['number']}/comments", headers=h, json={"body": body}, timeout=30)
                return
    requests.post(api, headers=h, json={"title": title, "body": body, "labels": [label]}, timeout=30)
