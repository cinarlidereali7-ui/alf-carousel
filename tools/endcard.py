"""Short'un son karesinden 3 saniyelik 'Comment KEYWORD' kapanış kartı üretir.
Kullanım: python endcard.py girdi.mp4 KEYWORD cikti.png
"""
import subprocess, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

src, kw, out = sys.argv[1], sys.argv[2], sys.argv[3]
FONT = str(__import__("pathlib").Path(__file__).resolve().parent.parent / "fonts" / "Oswald.ttf")
YELLOW = (242, 196, 48)

dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                     "-of", "csv=p=0", src]).decode())
raw = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", f"{dur-0.2:.3f}", "-i", src,
                               "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"])
img = np.frombuffer(raw, np.uint8).reshape(1920, 1080, 3)

# Bulanık ve karartılmış arka plan (blur çeyrek boyutta)
small = cv2.resize(img, (270, 480), interpolation=cv2.INTER_AREA)
small = cv2.GaussianBlur(small, (0, 0), 6)
bg = cv2.resize(small, (1080, 1920), interpolation=cv2.INTER_LINEAR)
bg = cv2.addWeighted(bg, 0.45, np.zeros_like(bg), 0.55, 0)
im = Image.fromarray(cv2.cvtColor(bg, cv2.COLOR_BGR2RGB))
d = ImageDraw.Draw(im)


def font(size, weight="Bold"):
    f = ImageFont.truetype(FONT, size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


def center(y, text, f, fill, stroke=6):
    w = d.textlength(text, font=f)
    d.text(((1080 - w) / 2, y), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0))


center(640, "WANT THE FULL FILM?", font(78), (255, 255, 255), 5)
center(770, "COMMENT", font(150), (255, 255, 255), 7)
kf = font(230)
while d.textlength(kw, font=kf) > 960:
    kf = font(kf.size - 10)
center(935, kw, kf, YELLOW, 9)
center(1215, "and we'll DM you the link", font(70, "Regular"), (255, 255, 255), 5)
im.save(out)
