"""Karusel kartlarini 1080x1350 JPEG olarak ciz.

Uc kart tipi var:
  cover : arsiv fotografi tam ekran, altta baslik
  text  : krem kagit zemin, istege bagli ust foto seridi, govde metni
  end   : koyu zemin, kapanis cumlesi, YouTube cagrisi, kaynak satiri
"""
from __future__ import annotations

import random
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

W, H = 1080, 1350
ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"

INK = (33, 27, 21)
PAPER = (236, 228, 212)
DARK = (24, 21, 18)
CREAM = (240, 232, 216)
RUST = (168, 84, 44)
MUTED = (120, 108, 94)


def font(name: str, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTS / name), size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def headline_font(size):
    return font("Oswald.ttf", size, 600)


def body_font(size):
    return font("LibreBaskerville.ttf", size, 400)


def type_font(size):
    return font("SpecialElite.ttf", size)


# ---------------------------------------------------------------- yardimcilar

def wrap_px(draw: ImageDraw.ImageDraw, text: str, fnt, max_w: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split()
        cur = ""
        for w in words:
            trial = (cur + " " + w).strip()
            if draw.textlength(trial, font=fnt) <= max_w:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def fit_text(draw, text, make_font, max_w, max_h, start, minimum, spacing=1.35):
    size = start
    while size >= minimum:
        fnt = make_font(size)
        lines = wrap_px(draw, text, fnt, max_w)
        line_h = int(size * spacing)
        if line_h * len(lines) <= max_h:
            return fnt, lines, line_h
        size -= 2
    fnt = make_font(minimum)
    return fnt, wrap_px(draw, text, fnt, max_w), int(minimum * spacing)


def grain(img: Image.Image, amount: int = 14, seed: int = 0) -> Image.Image:
    rnd = random.Random(seed)
    noise = Image.effect_noise(img.size, amount).convert("L")
    noise = noise.point(lambda v: 128 + (v - 128) * 0.5)
    base = img.convert("RGB")
    return Image.blend(base, Image.merge("RGB", (noise, noise, noise)), 0.07 + rnd.random() * 0.02)


def sepia(photo: Image.Image) -> Image.Image:
    g = ImageOps.grayscale(photo)
    g = ImageOps.autocontrast(g, cutoff=1)
    return ImageOps.colorize(g, black=(28, 22, 16), white=(238, 226, 204), mid=(140, 118, 92))


def cover_crop(photo: Image.Image, w: int, h: int, focus_y: float = 0.45) -> Image.Image:
    src_w, src_h = photo.size
    scale = max(w / src_w, h / src_h)
    nw, nh = int(src_w * scale + 0.5), int(src_h * scale + 0.5)
    p = photo.resize((nw, nh), Image.LANCZOS)
    left = (nw - w) // 2
    top = int((nh - h) * focus_y)
    return p.crop((left, top, left + w, top + h))


def vignette(img: Image.Image, strength: float = 0.55) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(mask)
    pad = int(min(img.size) * 0.08)
    d.ellipse((-pad, -pad, img.size[0] + pad, img.size[1] + pad), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(min(img.size) // 6))
    dark = Image.new("RGB", img.size, (10, 8, 6))
    return Image.composite(img, Image.blend(img, dark, strength), mask)


def bottom_gradient(img: Image.Image, start: float = 0.45, alpha: int = 235) -> Image.Image:
    grad = Image.new("L", (1, img.size[1]), 0)
    for y in range(img.size[1]):
        t = max(0.0, (y / img.size[1] - start) / (1 - start))
        grad.putpixel((0, y), int(alpha * (t ** 1.4)))
    grad = grad.resize(img.size)
    dark = Image.new("RGB", img.size, (12, 10, 8))
    return Image.composite(dark, img, grad)


def paper_bg(seed: int) -> Image.Image:
    bg = Image.new("RGB", (W, H), PAPER)
    bg = grain(bg, 30, seed)
    return vignette(bg, 0.18)


def footer(draw, handle: str, idx: int, total: int, color, sub):
    f = type_font(26)
    draw.text((72, H - 82), handle, font=f, fill=sub)
    label = f"{idx}/{total}"
    draw.text((W - 72 - draw.textlength(label, font=f), H - 82), label, font=f, fill=sub)


# ---------------------------------------------------------------- kart tipleri

def render_cover(photo, headline, kicker, handle, total, seed):
    if photo is None:
        base = Image.new("RGB", (W, H), (60, 50, 40))
    else:
        base = sepia(cover_crop(photo, W, H))
        base = ImageEnhance.Contrast(base).enhance(1.08)
    img = bottom_gradient(vignette(base, 0.45), 0.30, 252)
    img = grain(img, 26, seed)
    d = ImageDraw.Draw(img)

    max_w = W - 144
    fnt, lines, lh = fit_text(d, headline.upper(), headline_font, max_w, 430, 104, 64, 1.08)
    y = H - 200 - lh * len(lines)
    if kicker:
        kf = type_font(38)
        d.text((72, y - 74), kicker, font=kf, fill=(232, 192, 140))
        d.line((72, y - 22, 72 + 90, y - 22), fill=RUST, width=4)
    for ln in lines:
        d.text((74, y + 3), ln, font=fnt, fill=(0, 0, 0))
        d.text((72, y), ln, font=fnt, fill=CREAM)
        y += lh
    f = type_font(28)
    d.text((72, H - 96), handle, font=f, fill=(190, 178, 160))
    swipe = "swipe  →"
    d.text((W - 72 - d.textlength(swipe, font=f), H - 96), swipe, font=f, fill=(190, 178, 160))
    return img


def render_text(text, idx, total, handle, kicker, photo, seed, strip_focus=0.35):
    img = paper_bg(seed)
    d = ImageDraw.Draw(img)
    top = 110
    if photo is not None:
        strip_h = 430
        strip = sepia(cover_crop(photo, W - 144, strip_h, strip_focus))
        strip = grain(vignette(strip, 0.25), 20, seed)
        img.paste(strip, (72, 90))
        d.rectangle((72, 90, W - 72, 90 + strip_h), outline=INK, width=3)
        top = 90 + strip_h + 70
    if kicker:
        kf = type_font(30)
        d.text((72, top), kicker, font=kf, fill=RUST)
        top += 70
    max_h = H - top - 150
    fnt, lines, lh = fit_text(d, text, body_font, W - 144, max_h, 56 if photo is None else 46, 30, 1.5)
    block = lh * len(lines)
    y = top
    if photo is None and block < max_h:
        y = top + (max_h - block) // 2 - 20
    for ln in lines:
        d.text((72, y), ln, font=fnt, fill=INK)
        y += lh
    d.line((72, H - 110, W - 72, H - 110), fill=(190, 178, 160), width=2)
    footer(d, handle, idx, total, INK, MUTED)
    return img


def render_end(text, cta, source_line, idx, total, handle, seed):
    img = Image.new("RGB", (W, H), DARK)
    img = grain(vignette(img, 0.3), 22, seed)
    d = ImageDraw.Draw(img)
    fnt, lines, lh = fit_text(d, text, body_font, W - 144, 520, 50, 34, 1.5)
    y = 200
    for ln in lines:
        d.text((72, y), ln, font=fnt, fill=CREAM)
        y += lh
    y += 50
    d.line((72, y, 72 + 90, y), fill=RUST, width=4)
    y += 40
    cf = headline_font(46)
    for ln in wrap_px(d, cta, cf, W - 144):
        d.text((72, y), ln, font=cf, fill=(214, 170, 120))
        y += 60
    if source_line:
        sf = type_font(22)
        sy = H - 190
        for ln in wrap_px(d, source_line, sf, W - 144)[:3]:
            d.text((72, sy), ln, font=sf, fill=(150, 140, 126))
            sy += 30
    footer(d, handle, idx, total, CREAM, (150, 140, 126))
    return img


def draw_label(img: Image.Image, text: str) -> Image.Image:
    """Sponsorlu içerik etiketi: her kartın en üstünde, ilk bakışta okunur şerit."""
    d = ImageDraw.Draw(img)
    f = headline_font(34)
    d.rectangle((0, 0, W, 64), fill=(250, 214, 64))
    d.text((40, 12), text.upper(), font=f, fill=(20, 18, 14))
    return img


def render_carousel(post: dict, photos: list, out_dir: Path, handle: str, cta: str, seed: int = 1,
                    label: str | None = None) -> list[Path]:
    """post['slides'] = [{type, ...}]. photos: PIL Image listesi (bos olabilir)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    slides = post["slides"]
    total = len(slides)
    paths: list[Path] = []
    photo_cycle = photos[1:] if len(photos) > 1 else photos
    p_i = 0
    for i, s in enumerate(slides, start=1):
        kind = s.get("type", "text")
        if kind == "cover":
            img = render_cover(photos[0] if photos else None, s["headline"], post.get("kicker", ""), handle, total, seed + i)
        elif kind == "end":
            img = render_end(s["text"], cta, post.get("source_line", ""), i, total, handle, seed + i)
        else:
            ph = None
            if s.get("with_photo") and photo_cycle:
                ph = photo_cycle[p_i % len(photo_cycle)]
                p_i += 1
            img = render_text(s["text"], i, total, handle, s.get("kicker", ""), ph, seed + i)
        if label:
            img = draw_label(img.convert("RGB"), label)
        p = out_dir / f"{i:02d}.jpg"
        img.convert("RGB").save(p, "JPEG", quality=90, optimize=True, progressive=True)
        paths.append(p)
    return paths


if __name__ == "__main__":
    import json
    import sys

    data = json.loads(Path(sys.argv[1]).read_text())
    photos = [Image.open(p) for p in sys.argv[3:]]
    render_carousel(data, photos, Path(sys.argv[2]), "@americanloggingforests", "Full stories on YouTube: American Logging Forests")
