"""Claude API ile karusel metnini yaz ve kaynağa karşı kontrol et."""
from __future__ import annotations

import json
import os
import re

import requests

API = "https://api.anthropic.com/v1/messages"
WRITER_MODEL = os.environ.get("WRITER_MODEL", "claude-sonnet-5-5")
CHECKER_MODEL = os.environ.get("CHECKER_MODEL", "claude-sonnet-5-5")
FAST_MODEL = os.environ.get("FAST_MODEL", "claude-haiku-5-5")

STYLE = """
Write like a person who has read about this and is telling a friend, not like a content machine.

Never use:
- the "It wasn't X. It was Y." / "Not X, but Y." contrast pattern
- ending every slide on a punchy one-liner
- lists of three ("the rain, the river, the dam") again and again
- rhetorical questions, moral lessons, "this teaches us" endings
- these words: haunting, eerie, chilling, testament to, tapestry, delve, echoes of, little did they know,
  in a world where, a stark reminder, forever changed, the rest is history, but here's the thing,
  incredible, unbelievable, mind-blowing, fascinating
- more than one em dash in the whole post
- emojis

Do:
- vary sentence length; sometimes a long sentence with a clause, then a short one
- keep small concrete details from the source (a date, a place name, a price, a tool, a number of men)
- say where something comes from when it matters ("A newspaper at the time reported...")
- if the source is unsure or disagrees, say so plainly
- plain verbs, contractions are fine
- the last slide can just end on a plain fact (what happened to the place, where something is today)
"""

WRITE_PROMPT = """You are writing an Instagram and Facebook carousel for "American Logging Forests",
a page about the history of logging and the forests of North America. The audience is mostly older
American men who like history, machines and the outdoors.

Use ONLY facts that appear in the SOURCE TEXT below. Do not add names, dates, numbers or quotes
from memory. If the source doesn't say it, leave it out.
Take the facts, not the wording: never copy a phrase of more than six words from the source.
Rebuild every sentence in your own words and your own order.

{style}

Build {n_min} to {n_max} slides:
- slide 1, type "cover": a headline of 3 to 8 words. Concrete and specific, built on the most
  surprising fact. No clickbait words, no question marks.
- middle slides, type "text": 25 to 55 words each, one idea per slide, in story order.
  Set "with_photo": true on at most two of them.
- last slide, type "end": 15 to 40 words, a plain closing fact.

Also write:
- "kicker": place and year, like "Calaveras Grove, California · 1853" (only if the source gives them)
- "caption": 2 to 4 sentences for the post text. Same style rules. No hashtags inside it.
- "hashtags": 4 to 6 specific hashtags, like #logginghistory #forestry
- "image_queries": 3 short Wikimedia Commons search phrases for historical photos of this subject
- "claims": every factual statement you used, each as one short sentence
- "related_video_id": the id of the video from OUR YOUTUBE VIDEOS below that is about the same
  specific subject (same event, machine, place or job). null if none is clearly about it.

OUR YOUTUBE VIDEOS:
{videos}

TOPIC: {topic}

SOURCE TEXT ({source_title}):
\"\"\"
{source}
\"\"\"

Reply with JSON only, in this shape:
{{"kicker": "", "slides": [{{"type": "cover", "headline": ""}}, {{"type": "text", "text": "", "with_photo": false}}, {{"type": "end", "text": ""}}],
 "caption": "", "hashtags": [], "image_queries": [], "claims": [], "related_video_id": null}}
"""

CHECK_PROMPT = """Check a social media post against its source text.

For every sentence in the post, decide if the SOURCE TEXT supports it. Rewording, summarising and
combining facts from different parts of the source are fine. Flag a sentence ONLY if it states a name,
date, number, place, quote or event that the source does not contain, or clearly changes the meaning.
Do not flag style, tone, or harmless connecting phrases.

POST:
{post}

SOURCE TEXT:
\"\"\"
{source}
\"\"\"

Reply with JSON only: {{"unsupported": [{{"sentence": "", "reason": ""}}]}}
Return an empty list if everything is supported.
"""

FIX_PROMPT = """These sentences in your post are not supported by the source:
{problems}

Rewrite the post so every sentence is supported by the SOURCE TEXT. Drop a slide if you have to.
Keep the same JSON shape and the same style rules. Reply with JSON only."""


USAGE: list[dict] = []


class SourceMismatch(RuntimeError):
    """Metin kaynağa sadık kalmadı; bu konu atlanır."""


class BillingError(RuntimeError):
    """Claude Console bakiyesi bitti ya da faturalama sorunu var."""


def _call(model: str, messages: list[dict], max_tokens: int = 12000) -> str:
    r = requests.post(API, headers={
        "x-api-key": os.environ["ANTHROPIC_API_KEY"],
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }, json={"model": model, "max_tokens": max_tokens, "messages": messages}, timeout=300)
    if r.status_code >= 400:
        if re.search(r"credit balance|billing|insufficient|quota", r.text, re.I):
            raise BillingError(f"Claude API bakiye/faturalama hatası {r.status_code}: {r.text[:300]}")
        raise RuntimeError(f"Claude API {r.status_code}: {r.text[:500]}")
    data = r.json()
    u = data.get("usage", {})
    USAGE.append({"model": model, "in": u.get("input_tokens", 0), "out": u.get("output_tokens", 0)})
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    if not text.strip():
        kinds = [b.get("type") for b in data.get("content", [])]
        raise RuntimeError(f"Claude boş yanıt döndü: stop_reason={data.get('stop_reason')} "
                           f"bloklar={kinds} usage={data.get('usage')}")
    return text


def _json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("JSON bulunamadı: " + text[:300])
    return json.loads(m.group(0))


BANNED = re.compile(r"\b(haunting|eerie|chilling|testament to|tapestry|delve|echoes of|little did|"
                    r"in a world where|stark reminder|forever changed|rest is history|here's the thing|"
                    r"mind-blowing|unbelievable)\b", re.I)


def post_text(post: dict) -> str:
    parts = []
    for s in post["slides"]:
        parts.append(s.get("headline") or s.get("text", ""))
    parts.append(post.get("caption", ""))
    return "\n".join(parts)


def _words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", t.lower())


def verbatim_problems(post: dict, source: str, n: int = 10) -> list[str]:
    """Kaynaktan n kelime ve üstü birebir kopya var mı? Telif için metni kendi cümlelerimizle yazıyoruz."""
    src = _words(source)
    grams = {" ".join(src[i:i + n]) for i in range(len(src) - n + 1)}
    out = []
    for s in post["slides"] + [{"text": post.get("caption", "")}]:
        w = _words(s.get("headline") or s.get("text", ""))
        for i in range(len(w) - n + 1):
            g = " ".join(w[i:i + n])
            if g in grams:
                out.append(f"copied word for word from the source, rewrite in your own words: \"{g}...\"")
                break
    return out


def style_problems(post: dict) -> list[str]:
    txt = post_text(post)
    probs = [f"banned phrase: {m.group(0)}" for m in BANNED.finditer(txt)]
    if txt.count("—") > 1:
        probs.append("too many em dashes")
    if re.search(r"\bwasn't\b[^.]*\.\s*it was\b", txt, re.I):
        probs.append("'It wasn't X. It was Y.' pattern")
    return probs


def write_post(topic: str, source_title: str, source: str, n_min: int = 6, n_max: int = 8,
               videos: list | None = None) -> dict:
    vids = "\n".join(f"- {v['id']}: {v['title']}" for v in (videos or [])) or "(none)"
    prompt = WRITE_PROMPT.format(style=STYLE, n_min=n_min, n_max=n_max, topic=topic,
                                 source_title=source_title, source=source, videos=vids)
    messages = [{"role": "user", "content": prompt}]
    raw = _call(WRITER_MODEL, messages)
    post = _json(raw)

    for attempt in range(3):
        check = _json(_call(CHECKER_MODEL, [{"role": "user", "content": CHECK_PROMPT.format(
            post=post_text(post), source=source)}], 6000))
        problems = [f"- {u['sentence']} ({u.get('reason', '')})" for u in check.get("unsupported", [])]
        problems += [f"- style: {p}" for p in style_problems(post)]
        problems += [f"- {p}" for p in verbatim_problems(post, source)]
        if not problems:
            post["checked"] = True
            return post
        print(f"[kontrol {attempt + 1}] düzeltilecek:\n" + "\n".join(problems))
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": FIX_PROMPT.format(problems="\n".join(problems))}]
        raw = _call(WRITER_MODEL, messages)
        post = _json(raw)
    raise SourceMismatch("Gönderi üç düzeltmeden sonra da kaynakla uyuşmadı; yayınlanmadı.")


TOPIC_PROMPT = """You plan posts for "American Logging Forests", a page about the history of logging
in North America. Already used topics:
{used}

Suggest {k} new topics. Each must be a specific event, place, machine, person or practice that
has its own English Wikipedia article. Reply with JSON only: {{"topics": [{{"topic": "", "wikipedia_search": ""}}]}}"""


def suggest_topics(used: list[str], k: int = 10) -> list[dict]:
    raw = _call(WRITER_MODEL, [{"role": "user", "content": TOPIC_PROMPT.format(
        used="\n".join(f"- {u}" for u in used[-200:]) or "(none)", k=k)}], 6000)
    return _json(raw)["topics"]


VIDEO_TOPIC_PROMPT = """A new video was published on our YouTube channel about the history of logging.
Title: {title}
Description: {desc}

What specific subject is this video about (an event, machine, place, job or practice)?
Give a short topic name and the best English Wikipedia search phrase to find an article about it.
Reply with JSON only: {{"topic": "", "wikipedia_search": ""}}"""


def video_topic(title: str, description: str = "") -> dict:
    raw = _call(FAST_MODEL, [{"role": "user", "content": VIDEO_TOPIC_PROMPT.format(
        title=title, desc=description[:1200] or "(none)")}], 2000)
    t = _json(raw)
    if not t.get("topic") or not t.get("wikipedia_search"):
        raise ValueError("konu bulunamadı")
    return t
