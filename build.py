#!/usr/bin/env python3
"""Build the ArsNovella site: novel.json + chapters/*.md -> docs/.

Builds two novels: The Fisherman of Lake Ilse (repo root -> docs/) and the hidden
Regressor Diary of a Voyager (voyager/ -> docs/voyager/). The Fisherman's "Isekai" tag
opens a code box; TRUST goes to the Voyager page, whose "Isekai" tag links back.

A third novel, Live from Elsewhere (elsewhere/ -> docs/elsewhere/), is hidden one level
deeper: Voyager's "Slow reveal" tag opens a sign-in box (checked by hash in reader.js),
and Elsewhere's "LitRPG" tag links back. Set ARS_ELSEWHERE=0 to build without it.

The Life of a Mayflower (mayflower/ -> docs/mayflower/) is Voyager's split-off. Voyager's
"Tower climbing" tag opens a code box that takes a phrase (checked by hash in reader.js), and
the Mayflower page's own "Tower climbing" tag links back. Set ARS_MAYFLOWER=0 to build without it.

Gone Ahead (gone/ -> docs/gone/) is reached by a small "read" link in the bottom-right corner
of the Fisherman page's footer; its own "Isekai" tag links back. Set ARS_GONE=0 to build without it.

A fourth, private shelf is sealed: sealed/ holds only AES-GCM ciphertext (made outside this
repo by bpl-novel/tools/seal.py) and builds to docs/summit/, a lock page that decrypts in the
browser with a passphrase. The Fisherman page's "by CGreyIce" byline is the door.
ARS_SEALED=<dir> builds from another sealed folder (for testing).

Usage: python build.py
       ARS_OUT=<dir> python build.py   (build somewhere other than docs/)

Chapter files look like:

    ---
    number: 1
    label: Chapter 1        (optional; defaults to "Chapter N", or "Prologue" for 0)
    title: The Great Summoning
    volume: 1
    date: 2026-10-30
    ---

    Paragraphs separated by blank lines. *italic*, **bold**.
    A line of *** (or * * *) is a scene break.
"""
import html
import json
import math
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
SITE = "https://cgreyice.github.io/ArsNovella/"
OUT = Path(os.environ["ARS_OUT"]) if os.environ.get("ARS_OUT") else ROOT / "docs"
ELSEWHERE_ON = os.environ.get("ARS_ELSEWHERE", "1") == "1"
MAYFLOWER_ON = os.environ.get("ARS_MAYFLOWER", "1") == "1"
GONE_ON = os.environ.get("ARS_GONE", "1") == "1"
SEALED = Path(os.environ["ARS_SEALED"]) if os.environ.get("ARS_SEALED") else ROOT / "sealed"
SUMMIT_ON = (SEALED / "shelf.json").exists()
FONTS = ("https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:ital,wght@0,400;0,700;1,400"
         "&family=Inter:wght@400;500;600;700&family=Lora:ital,wght@0,400;0,600;1,400&display=swap")
WPM = 230

ICONS = {
    "book": '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "settings": '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
    "full": '<path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/>',
    "prev": '<path d="M15 18l-6-6 6-6"/>',
    "next": '<path d="M9 18l6-6-6-6"/>',
    "close": '<path d="M18 6L6 18M6 6l12 12"/>',
    "chat": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
}


def icon(name):
    return ('<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def esc(s):
    return html.escape(str(s), quote=True)


def smart_quotes(s):
    s = re.sub(r'(^|[\s(\[{—–-])"', '\\1\u201c', s)
    s = s.replace('"', '\u201d')
    s = re.sub(r"(^|[\s(\[{—–-])'", '\\1\u2018', s)
    s = s.replace("'", '\u2019')
    return s.replace("...", "\u2026")


def inline(s):
    s = smart_quotes(esc(s).replace("&quot;", '"').replace("&#x27;", "'"))
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)
    return s


def parse_chapter(path):
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")  # git may check out CRLF
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        raise SystemExit(f"{path.name}: missing front matter")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    n = int(meta["number"])
    blocks = [b.strip() for b in re.split(r"\n\s*\n", m.group(2).strip()) if b.strip()]
    parts, words, plain = [], 0, []
    for b in blocks:
        if re.fullmatch(r"(\*\s*){3,}", b):
            parts.append('<hr class="scene">')
            continue
        rows = [l.strip() for l in b.splitlines()]
        line = " ".join(rows)
        if len(rows) > 1 and re.fullmatch(r"\[.*\]", line):  # a multi-line box (chat log): keep one row per line
            parts.append('<p class="status-window">' + "<br>".join(inline(r) for r in rows) + "</p>")
        else:
            cls = ' class="status-window"' if re.fullmatch(r"\[.*\]", line) else ""  # [ Name · Tier 0 ... ]
            parts.append(f"<p{cls}>{inline(line)}</p>")
        clean = re.sub(r"\*+", "", line)
        words += len(clean.split())
        plain.append(clean)
    return {
        "n": n,
        "label": meta.get("label") or ("Prologue" if n == 0 else f"Chapter {n}"),
        "title": meta.get("title", ""),
        "volume": meta.get("volume", "1"),
        "date": meta.get("date", ""),
        "body": "\n".join(parts),
        "words": words,
        "minutes": max(1, round(words / WPM)),
        "summary": " ".join(plain)[:180].rsplit(" ", 1)[0] + "\u2026",
    }


def og_image():
    """Link-preview image tags, only when there is a cover image (src/cover.jpg)."""
    if not (SRC / "cover.jpg").exists():
        return ""
    return (f'<meta property="og:image" content="{SITE}assets/cover.jpg">\n'
            '<meta name="twitter:card" content="summary_large_image">\n')


def head(title, desc, root, extra="", cfg=None):
    cfg = cfg or FISHERMAN
    attrs = "".join(f' data-{k}="{esc(cfg[v])}"' for k, v in (("novel", "key"), ("comments", "comments")) if cfg.get(v))
    return f"""<!doctype html>
<html lang="en"{attrs}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="book">
{og_image() if cfg is FISHERMAN else ""}<meta name="theme-color" content="#15181d">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="{root}assets/reader.css">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%2315181d'/%3E%3Ccircle cx='42' cy='22' r='9' fill='%23e9eef2'/%3E%3Cpath d='M10 44h44' stroke='%237cc4e8' stroke-width='4' stroke-linecap='round'/%3E%3Cpath d='M16 52h32' stroke='%237cc4e8' stroke-width='3' stroke-linecap='round' opacity='.6'/%3E%3C/svg%3E">
{extra}<script src="{root}assets/reader.js"></script>
</head>
"""


def chapter_options(chapters, current):
    out = []
    for c in chapters:
        sel = " selected" if c["n"] == current else ""
        name = f'{c["label"]}: {c["title"]}' if c["title"] else c["label"]
        out.append(f'<option value="{c["n"]}"{sel}>{esc(name)}</option>')
    return "".join(out)


def settings_drawer():
    def seg(setting, options):
        btns = "".join(f'<button type="button" data-value="{v}">{esc(t)}</button>' for v, t in options)
        return f'<div class="seg" data-setting="{setting}" role="group">{btns}</div>'

    def rng(setting, label, lo, hi, step, unit):
        return (f'<label class="row"><span class="lbl">{label} <output data-out="{setting}"></output></span>'
                f'<input type="range" data-setting="{setting}" min="{lo}" max="{hi}" step="{step}" data-unit="{unit}"></label>')

    return f"""<div class="scrim" data-close hidden></div>
<aside class="drawer" id="settings" aria-label="Reader settings" aria-hidden="true">
  <div class="drawer-head"><h2>Reader settings</h2><button type="button" class="icon-btn" data-close aria-label="Close settings">{icon("close")}</button></div>
  <div class="drawer-body">
    <section><h3>Theme</h3>{seg("theme", [("dark", "Dark"), ("light", "Light"), ("sepia", "Sepia"), ("lake", "Lake")])}
      <div class="colors"><label>Background <input type="color" data-setting="bg"></label><label>Text <input type="color" data-setting="fg"></label><button type="button" class="link" data-clear-colors>Use theme colours</button></div>
    </section>
    <section><h3>Font</h3>{seg("font", [("sans", "Default"), ("georgia", "Georgia"), ("lora", "Lora"), ("legible", "Hyperlegible")])}</section>
    <section>
      {rng("size", "Font size", 12, 32, 1, "px")}
      {rng("lh", "Line spacing", 1.2, 2.4, 0.1, "×")}
      {rng("ps", "Paragraph spacing", 0, 3, 0.1, "em")}
      {rng("width", "Text width", 40, 100, 1, "%")}
    </section>
    <p class="note">Chapters are plain, semantic HTML, so your browser's own reader view works too. <kbd>←</kbd> <kbd>→</kbd> change chapter.</p>
    <button type="button" class="btn ghost" data-reset>Reset to defaults</button>
  </div>
</aside>"""


def comments_section(n):
    """Shared per-chapter comments; comments.js fills the list from Firestore."""
    return f"""<section class="comments" id="comments" data-ch="{n}" aria-labelledby="comments-h">
    <h2 id="comments-h">{icon("chat")}<span>Comments</span><span class="c-count" data-count></span></h2>
    <form class="c-form" data-comment-form novalidate>
      <label><span class="sr">Your name</span><input name="name" maxlength="40" placeholder="Your name" autocomplete="nickname"></label>
      <label><span class="sr">Your comment</span><textarea name="text" maxlength="2000" rows="3" placeholder="Say something about this chapter&#8230;"></textarea></label>
      <div class="c-row"><span class="c-hint" data-status aria-live="polite">Comments are public. Your name is remembered in this browser.</span><button type="submit" class="btn primary">Post</button></div>
    </form>
    <ol class="c-list" data-list></ol>
    <p class="c-empty" data-empty>Loading comments&#8230;</p>
  </section>"""


def chapter_page(novel, chapters, i, cfg):
    c = chapters[i]
    root = "../../"
    prev_c = chapters[i - 1] if i > 0 else None
    next_c = chapters[i + 1] if i + 1 < len(chapters) else None
    href = lambda ch: f'{root}read/{ch["n"]}/'
    vol = novel["volumes"].get(str(c["volume"]), f'Volume {c["volume"]}')
    short = novel["short_title"]
    page_title = f'{c["label"]}: {c["title"]} | {short}' if c["title"] else f'{c["label"]} | {short}'
    links = ""
    if prev_c:
        links += f'<link rel="prev" href="{href(prev_c)}">\n'
    if next_c:
        links += f'<link rel="next" href="{href(next_c)}">\n'

    def nav(pos):
        p = (f'<a class="nav-btn" href="{href(prev_c)}" rel="prev">{icon("prev")}<span>Previous</span></a>' if prev_c
             else f'<span class="nav-btn disabled" aria-disabled="true">{icon("prev")}<span>Previous</span></span>')
        n = (f'<a class="nav-btn" href="{href(next_c)}" rel="next"><span>Next</span>{icon("next")}</a>' if next_c
             else f'<span class="nav-btn disabled" aria-disabled="true"><span>Next</span>{icon("next")}</span>')
        sel = (f'<label class="chap-select"><span class="sr">Jump to chapter</span>'
               f'<select data-jump>{chapter_options(chapters, c["n"])}</select></label>')
        return f'<nav class="chapnav {pos}" aria-label="Chapter navigation">{p}{sel}{n}</nav>'

    end_note = ("" if next_c else
                '<p class="end-note">You\'re all caught up. More chapters are on the way.</p>')
    return head(page_title, c["summary"], root, links, cfg) + f"""<body class="reader" data-root="{root}" data-n="{c["n"]}" data-label="{esc(c["label"])}" data-title="{esc(c["title"])}" data-prev="{href(prev_c) if prev_c else ""}" data-next="{href(next_c) if next_c else ""}">
<a class="skip" href="#chapter">Skip to the chapter</a>
<header class="topbar">
  <a class="brand" href="{root}" title="Series details">{icon("book")}<span>{esc(short)}</span></a>
  <div class="tools">
    <a class="tool" href="{root}#chapters" title="All chapters">{icon("list")}<span>Chapters</span></a>
    <button type="button" class="tool" data-open-settings title="Reader settings">{icon("settings")}<span>Settings</span></button>
    <button type="button" class="tool" data-fullscreen title="Fullscreen">{icon("full")}<span>Fullscreen</span></button>
  </div>
  <div class="progress" aria-hidden="true"><div class="progress-bar"></div></div>
</header>
<main class="wrap">
  {nav("top")}
  <article class="chapter" id="chapter">
    <header class="chapter-head">
      <p class="kicker"><a href="{root}">{esc(short)}</a> · {esc(vol)}</p>
      <p class="label">{esc(c["label"])}</p>
      <h1>{esc(c["title"] or c["label"])}</h1>
      <p class="meta">{c["words"]:,} words · {c["minutes"]} min read</p>
    </header>
    <div class="chapter-body">
{c["body"]}
    </div>
  </article>
  {end_note}
  {nav("bottom")}
  {comments_section(c["n"])}
</main>
{settings_drawer()}
<script src="{root}assets/comments.js" defer></script>
</body>
</html>
"""


COVER = """<svg class="cover-art" viewBox="0 0 300 420" role="img" aria-label="Cover: a cabin and a lone fisherman on a moonlit lake">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#070d16"/><stop offset=".56" stop-color="#20405e"/></linearGradient>
    <linearGradient id="lake" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1a3550"/><stop offset="1" stop-color="#060b12"/></linearGradient>
  </defs>
  <rect width="300" height="236" fill="url(#sky)"/>
  <rect y="236" width="300" height="184" fill="url(#lake)"/>
  <g fill="#e9eef2"><circle cx="40" cy="40" r="1.2"/><circle cx="90" cy="70" r="1"/><circle cx="150" cy="30" r="1.4"/><circle cx="260" cy="150" r="1"/><circle cx="30" cy="120" r="1"/><circle cx="120" cy="110" r="0.9"/><circle cx="185" cy="62" r="1"/></g>
  <circle cx="218" cy="86" r="24" fill="#eef3f6" opacity=".92"/>
  <path d="M0 236 L40 196 L70 214 L112 172 L150 208 L190 182 L232 214 L262 196 L300 222 L300 236 Z" fill="#0d1a28"/>
  <g stroke="#eef3f6" stroke-linecap="round" opacity=".55"><path d="M204 252h28" stroke-width="3"/><path d="M198 266h40" stroke-width="2"/><path d="M208 282h20" stroke-width="2"/><path d="M200 298h34" stroke-width="1.5" opacity=".6"/></g>
  <path d="M18 236 L18 214 L36 200 L54 214 L54 236 Z" fill="#081119"/>
  <rect x="31" y="218" width="7" height="7" fill="#f3c86b" opacity=".9"/>
  <path d="M96 240 H176" stroke="#081119" stroke-width="4"/>
  <path d="M160 240 v-14 m0 -2 a4 4 0 1 1 0.1 0" stroke="#081119" stroke-width="4" fill="#081119"/>
  <path d="M162 228 Q 196 186 232 176" stroke="#081119" stroke-width="1.6" fill="none"/>
  <path d="M232 176 Q 238 220 236 262" stroke="#cfd8df" stroke-width=".7" fill="none" opacity=".7"/>
  <text x="150" y="342" text-anchor="middle" fill="#eef3f6" font-family="Lora, Georgia, serif" font-size="14" letter-spacing="5">THE FISHERMAN</text>
  <text x="150" y="380" text-anchor="middle" fill="#eef3f6" font-family="Lora, Georgia, serif" font-size="30" letter-spacing="2">OF LAKE ILSE</text>
  <text x="150" y="408" text-anchor="middle" fill="#8fd3c9" font-family="Inter, sans-serif" font-size="11" letter-spacing="4">CGREYICE</text>
</svg>"""


def voyager_cover():
    """Drawn cover for Regressor Diary of a Voyager: a tower of floors climbing into the
    stars, the white arch at its foot, a lone figure walking out with a small fox-light."""
    def edge(y):  # the tower narrows toward the top: 112..188 at y=300, 128..172 at y=0
        k = 16 * (1 - y / 300)
        return 112 + k, 188 - k
    bands, y, gap = [], 288.0, 24.0
    for _ in range(18):  # floors bunch up as they climb (fixed count: a shrinking gap never reaches the top)
        l, r = edge(y)
        bands.append(f'<path d="M{l:.1f} {y:.1f}H{r:.1f}"/>')
        y -= gap
        gap = max(9.0, gap * 0.92)
    lit = "".join(f'<rect x="{x}" y="{yy}" width="3" height="4"/>' for x, yy in
                  ((124, 258), (171, 240), (146, 214), (133, 186), (162, 160), (141, 128), (155, 98), (137, 70)))
    stars = "".join(f'<circle cx="{x}" cy="{yy}" r="{r}"/>' for x, yy, r in
                    ((28, 30, 1.2), (64, 88, 0.9), (92, 22, 1), (210, 40, 1.3), (246, 96, 1), (272, 30, 0.9),
                     (40, 170, 1), (226, 150, 0.9), (262, 210, 1.1), (18, 236, 0.8), (84, 140, 0.8), (200, 110, 0.7)))
    return f"""<svg class="cover-art" viewBox="0 0 300 420" role="img" aria-label="Cover: a lone figure and a small fox-light walking away from the white arch at the foot of a tower that climbs into the stars">
  <defs>
    <linearGradient id="vsky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#04070d"/><stop offset=".72" stop-color="#0f2b33"/><stop offset="1" stop-color="#081218"/></linearGradient>
    <linearGradient id="vtower" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0a1820" stop-opacity="0"/><stop offset=".3" stop-color="#0a1820"/><stop offset="1" stop-color="#0c1d27"/></linearGradient>
    <linearGradient id="vground" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0b171e"/><stop offset="1" stop-color="#04080c"/></linearGradient>
    <radialGradient id="vglow"><stop offset="0" stop-color="#bff7ef" stop-opacity=".75"/><stop offset="1" stop-color="#bff7ef" stop-opacity="0"/></radialGradient>
    <radialGradient id="vfox"><stop offset="0" stop-color="#8ff5e8"/><stop offset=".45" stop-color="#3fd0c4" stop-opacity=".55"/><stop offset="1" stop-color="#3fd0c4" stop-opacity="0"/></radialGradient>
  </defs>
  <rect width="300" height="420" fill="url(#vsky)"/>
  <g fill="#e9f3f6" opacity=".85">{stars}</g>
  <path d="M112 300 L128 0 H172 L188 300 Z" fill="url(#vtower)"/>
  <g stroke="#2f7d80" stroke-width="1" opacity=".55">{"".join(bands)}</g>
  <g fill="#7fe8dc" opacity=".8">{lit}</g>
  <rect y="300" width="300" height="120" fill="url(#vground)"/>
  <ellipse cx="150" cy="284" rx="34" ry="30" fill="url(#vglow)"/>
  <path d="M140 300 V280 a10 10 0 0 1 20 0 V300 Z" fill="#eef8f7"/>
  <path d="M140 300 L118 330 H182 L160 300 Z" fill="#bff7ef" opacity=".08"/>
  <g fill="#030609">
    <circle cx="176" cy="295" r="3.2"/>
    <path d="M172.6 299 h6.8 l1.2 10 h-2.2 l-0.6 9 h-1.8 l-0.4 -8 h-0.4 l-0.4 8 h-1.8 l-0.6 -9 h-2.2 Z"/>
  </g>
  <circle cx="188" cy="292" r="9" fill="url(#vfox)"/>
  <path d="M185 290.5 l1.2 -3.2 l1.4 2.4 l1.4 -2.4 l1.2 3.2 a3.4 3.4 0 1 1 -5.2 0 Z" fill="#c9fbf4"/>
  <text x="150" y="350" text-anchor="middle" fill="#eef3f6" font-family="Lora, Georgia, serif" font-size="13" letter-spacing="5">REGRESSOR DIARY</text>
  <text x="150" y="384" text-anchor="middle" fill="#eef3f6" font-family="Lora, Georgia, serif" font-size="27" letter-spacing="2">OF A VOYAGER</text>
  <text x="150" y="408" text-anchor="middle" fill="#6fe0d4" font-family="Inter, sans-serif" font-size="11" letter-spacing="4">CGREYICE</text>
</svg>"""


def tag_item(t, cfg):
    """A plain tag, or one that looks exactly like a plain tag but opens the code box / links back."""
    kind, href = cfg.get("tag_links", {}).get(t, (None, None))
    if kind == "secret":
        return (f'<li class="has-btn"><button type="button" class="tag-btn" data-secret '
                f'data-href="{esc(href)}" aria-expanded="false">{esc(t)}</button></li>')
    if kind == "signin":
        return (f'<li class="has-btn"><button type="button" class="tag-btn" data-signin '
                f'data-href="{esc(href)}" aria-expanded="false">{esc(t)}</button></li>')
    if kind == "phrase":
        return (f'<li class="has-btn"><button type="button" class="tag-btn" data-phrase '
                f'data-href="{esc(href)}" aria-expanded="false">{esc(t)}</button></li>')
    if kind == "link":
        return f'<li class="has-btn"><a class="tag-btn" href="{esc(href)}">{esc(t)}</a></li>'
    return f'<li>{esc(t)}</li>'


SIGNIN_BOX = """<div class="code-box signin-box" data-signin-box hidden>
        <p class="signin-head">ELSEWHERE · Sign in</p>
        <form class="code-form" data-signin-form autocomplete="off" novalidate>
          <label><span class="sr">Username</span><input name="user" maxlength="24" placeholder="Username" spellcheck="false" autocapitalize="off" autocorrect="off"></label>
          <label><span class="sr">Password</span><input name="pass" type="password" maxlength="24" placeholder="Password" autocomplete="off"></label>
          <button type="submit" class="btn">Sign in</button>
        </form>
        <p class="code-msg" data-signin-msg aria-live="polite"></p>
      </div>"""


CODE_BOX = """<div class="code-box" data-code-box hidden>
        <form class="code-form" data-code-form autocomplete="off" novalidate>
          <label><span class="sr">Code</span><input name="code" maxlength="24" placeholder="Enter code" spellcheck="false" autocapitalize="off" autocorrect="off"></label>
          <button type="submit" class="btn">Enter</button>
        </form>
        <p class="code-msg" data-code-msg aria-live="polite"></p>
      </div>"""


PHRASE_BOX = """<div class="code-box" data-phrase-box hidden>
        <form class="code-form" data-phrase-form autocomplete="off" novalidate>
          <label><span class="sr">Code</span><input name="code" maxlength="60" placeholder="Enter code" spellcheck="false" autocapitalize="off" autocorrect="off"></label>
          <button type="submit" class="btn">Enter</button>
        </form>
        <p class="code-msg" data-phrase-msg aria-live="polite"></p>
      </div>"""


def cover_html():
    """The cover image if src/cover.jpg exists, else the drawn SVG placeholder."""
    if (SRC / "cover.jpg").exists():
        return ('<img class="cover-art" src="assets/cover.jpg" width="800" height="1200" '
                'alt="Cover: The Fisherman of Lake Ilse, a fisherman on a jetty at dusk">')
    return COVER


def series_page(novel, chapters, cfg):
    root = ""
    total_words = sum(c["words"] for c in chapters)
    synopsis = "".join(f"<p>{inline(p)}</p>" for p in novel["synopsis"])
    tags = "".join(tag_item(t, cfg) for t in novel["tags"])
    has_secret = any(k == "secret" for k, _ in cfg.get("tag_links", {}).values())
    has_signin = any(k == "signin" for k, _ in cfg.get("tag_links", {}).values())
    has_phrase = any(k == "phrase" for k, _ in cfg.get("tag_links", {}).values())
    vols = {}
    for c in chapters:
        vols.setdefault(str(c["volume"]), []).append(c)
    lists = ""
    for v, chs in vols.items():
        rows = "".join(
            f'<li><a href="read/{c["n"]}/"><span class="c-label">{esc(c["label"])}</span>'
            f'<span class="c-title">{esc(c["title"])}</span>'
            f'<span class="c-meta">{c["words"]:,} words · {esc(c["date"])}</span></a></li>'
            for c in chs)
        lists += f'<section class="volume"><h3>{esc(novel["volumes"].get(v, "Volume " + v))}</h3><ol class="chapter-list">{rows}</ol></section>'
    if not chapters:
        lists = '<p class="empty-note">Chapter 1 is on its way.</p>'
    first = f'read/{chapters[0]["n"]}/' if chapters else "#"
    cta = (f'<a class="btn primary" href="{first}" data-start>Start reading</a>\n'
           f'        <a class="btn" href="{first}" data-continue hidden>Continue</a>' if chapters
           else '<span class="btn" aria-disabled="true">Coming soon</span>')
    updated = max((c["date"] for c in chapters), default="")
    foot = (f"Updated {esc(updated)}. " if updated else "") + "Reading settings and progress are saved in this browser only."
    return head(f'{novel["short_title"]} | {novel["title"]}', novel["tagline"], root, cfg=cfg) + f"""<body class="series">
<header class="topbar">
  <a class="brand" href="./">{icon("book")}<span>{esc(novel["short_title"])}</span></a>
  <div class="tools">
    <button type="button" class="tool" data-open-settings title="Reader settings">{icon("settings")}<span>Settings</span></button>
  </div>
</header>
<main class="wrap series-wrap">
  <section class="hero">
    <div class="cover">{cfg["cover"]()}</div>
    <div class="info">
      <p class="eyebrow">{esc(novel["short_title"])}</p>
      <h1>{esc(novel["title"])}</h1>
      <p class="tagline">{esc(novel["tagline"])}</p>
      <p class="byline">by {f'<a class="quiet" href="{esc(cfg["door"])}">{esc(novel["author"])}</a>' if cfg.get("door") else esc(novel["author"])}</p>
      <ul class="chips"><li>{esc(novel["status"])}</li><li>{len(chapters)} chapter{"s" if len(chapters) != 1 else ""}</li><li>{total_words:,} words</li></ul>
      <div class="cta">
        {cta}
      </div>
      <div class="synopsis">{synopsis}</div>
      <ul class="tags" aria-label="Tags">{tags}</ul>
      {CODE_BOX if has_secret else ""}{SIGNIN_BOX if has_signin else ""}{PHRASE_BOX if has_phrase else ""}
    </div>
  </section>
  <section class="chapters" id="chapters">
    <h2>Chapters</h2>
    {lists}
  </section>
  <footer class="foot"><p>{foot}</p>{f'<a class="corner-link" href="{esc(cfg["corner"])}">read</a>' if cfg.get("corner") else ""}</footer>
</main>
{settings_drawer()}
</body>
</html>
"""


def elsewhere_cover():
    """Drawn cover for Live from Elsewhere: a camera's-eye view of a night fen, the ring of
    heron-stones with the moonbells open in the middle, a LIVE badge in the corner."""
    cx, cy, rx, ry = 150, 268, 100, 24
    stones = []
    for i in range(9):  # back stones first, so the near ones overlap them
        a = math.radians(i * 40 - 90)
        x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
        stones.append((y, x))
    stone_paths = "".join(
        f'<path d="M{x - 6:.1f} {y:.1f} l1.6 -{30 + (y - cy) * 0.5:.1f} h8.8 l1.6 {30 + (y - cy) * 0.5:.1f} Z"/>'
        for y, x in sorted(stones))
    bells = "".join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y, r in
                    ((118, 266, 4), (132, 260, 3.4), (150, 268, 4.6), (166, 261, 3.6), (182, 267, 4),
                     (126, 276, 3.2), (141, 279, 3.8), (159, 280, 3.4), (174, 277, 3.2), (150, 255, 2.8)))
    reeds = "".join(f'<path d="M{x} 250 l{lean} -{h}"/>' for x, h, lean in
                    ((6, 30, -2), (14, 22, 1), (22, 36, -1), (31, 26, 2), (40, 18, -1), (52, 28, 1), (63, 20, -2),
                     (236, 22, 2), (246, 32, -1), (255, 20, 1), (264, 34, -2), (273, 24, 1), (283, 30, -1), (292, 18, 2)))
    stars = "".join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y, r in
                    ((40, 60, 1), (78, 34, 1.2), (118, 76, 0.8), (182, 30, 1), (30, 132, 0.9), (98, 124, 0.7),
                     (262, 128, 0.9), (150, 46, 0.8)))
    corner = "M{0} {1}v{2}M{0} {1}h{3}"
    finder = "".join(f'<path d="{corner.format(x, y, dy, dx)}"/>' for x, y, dx, dy in
                     ((16, 16, 18, 18), (284, 16, -18, 18), (16, 300, 18, -18), (284, 300, -18, -18)))
    return f"""<svg class="cover-art" viewBox="0 0 300 420" role="img" aria-label="Cover: a live stream's view of a night fen, a ring of standing stones with silver flowers glowing in the water between them">
  <defs>
    <linearGradient id="esky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#050a12"/><stop offset=".62" stop-color="#132a3a"/><stop offset="1" stop-color="#0a1620"/></linearGradient>
    <linearGradient id="ewater" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0f2230"/><stop offset="1" stop-color="#03070b"/></linearGradient>
    <radialGradient id="ebell"><stop offset="0" stop-color="#ffffff"/><stop offset=".5" stop-color="#d8eef2" stop-opacity=".6"/><stop offset="1" stop-color="#d8eef2" stop-opacity="0"/></radialGradient>
    <radialGradient id="ering"><stop offset="0" stop-color="#cfeff0" stop-opacity=".35"/><stop offset="1" stop-color="#cfeff0" stop-opacity="0"/></radialGradient>
  </defs>
  <rect width="300" height="420" fill="url(#esky)"/>
  <g fill="#e9f3f6" opacity=".8">{stars}</g>
  <circle cx="222" cy="78" r="22" fill="#f1f6f8" opacity=".95"/>
  <rect y="250" width="300" height="170" fill="url(#ewater)"/>
  <g stroke="#f1f6f8" stroke-linecap="round" opacity=".35"><path d="M210 274h24" stroke-width="2"/><path d="M204 288h36" stroke-width="1.5"/><path d="M214 302h16" stroke-width="1.5"/></g>
  <g stroke="#06101a" stroke-width="2.2" stroke-linecap="round">{reeds}</g>
  <ellipse cx="{cx}" cy="{cy}" rx="{rx + 24}" ry="{ry + 20}" fill="url(#ering)"/>
  <g fill="#5a6c7c">{stone_paths}</g>
  <g fill="url(#ebell)">{bells}</g>
  <g stroke="#eef3f6" stroke-width="1.6" fill="none" opacity=".7">{finder}</g>
  <rect x="24" y="24" width="40" height="15" rx="3" fill="#e5484d"/>
  <text x="44" y="35" text-anchor="middle" fill="#ffffff" font-family="Inter, sans-serif" font-size="9" font-weight="700" letter-spacing="1.5">LIVE</text>
  <text x="276" y="35" text-anchor="end" fill="#eef3f6" opacity=".75" font-family="Inter, sans-serif" font-size="9" letter-spacing="1">21 watching</text>
  <text x="150" y="346" text-anchor="middle" fill="#eef3f6" font-family="Lora, Georgia, serif" font-size="13" letter-spacing="6">LIVE FROM</text>
  <text x="150" y="382" text-anchor="middle" fill="#eef3f6" font-family="Lora, Georgia, serif" font-size="28" letter-spacing="3">ELSEWHERE</text>
  <text x="150" y="408" text-anchor="middle" fill="#9fd8e0" font-family="Inter, sans-serif" font-size="11" letter-spacing="4">CGREYICE</text>
</svg>"""


def mayflower_cover():
    """Drawn cover for The Life of a Mayflower: a plain white door standing on its own at
    night, light coming out round its edges, and mayflowers (trailing arbutus) growing low at
    its foot through the dead leaves and the last of the snow."""
    def flower(x, y, r=2.3):
        petals = "".join(
            f'<circle cx="{x + r * 1.05 * math.cos(math.radians(a)):.1f}" cy="{y + r * 1.05 * math.sin(math.radians(a)):.1f}" r="{r:.1f}"/>'
            for a in range(-90, 270, 72))
        return f'<g fill="#fbe9f0">{petals}</g><circle cx="{x}" cy="{y}" r="{r * 0.55:.1f}" fill="#e98fb0"/>'
    vine = "M40 336 C 70 322, 92 340, 118 318 S 166 330, 186 316 S 236 334, 262 322"
    leaves = "".join(f'<ellipse cx="{x}" cy="{y}" rx="7" ry="3.4" transform="rotate({a} {x} {y})"/>' for x, y, a in
                     ((52, 330, -20), (74, 328, 25), (96, 334, -10), (112, 322, 30), (134, 326, -25), (158, 322, 15),
                      (176, 318, -30), (198, 324, 20), (222, 330, -15), (246, 326, 25)))
    dead = "".join(f'<ellipse cx="{x}" cy="{y}" rx="8" ry="3" transform="rotate({a} {x} {y})"/>' for x, y, a in
                   ((30, 342, 10), (88, 346, -30), (150, 340, 40), (206, 346, -12), (270, 340, 28), (120, 350, 5)))
    flowers = "".join(flower(x, y, r) for x, y, r in
                      ((64, 322, 2.4), (84, 330, 2), (104, 318, 2.6), (124, 314, 2.2), (142, 320, 2.4), (164, 312, 2.6),
                       (182, 310, 2.2), (190, 320, 1.8), (212, 318, 2.4), (232, 324, 2.2), (252, 316, 2)))
    snow = "".join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y, r in
                   ((22, 330, 1.4), (58, 340, 1.1), (138, 344, 1.3), (176, 338, 1), (240, 342, 1.4), (284, 332, 1.2)))
    stars = "".join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y, r in
                    ((30, 40, 1.1), (70, 92, 0.8), (104, 28, 1), (200, 48, 1.2), (238, 110, 0.9), (270, 36, 1),
                     (46, 168, 0.8), (256, 186, 1), (88, 210, 0.7), (214, 150, 0.7), (150, 64, 0.9)))
    return f"""<svg class="cover-art" viewBox="0 0 300 420" role="img" aria-label="Cover: a plain white door standing alone at night with light at its edges, and small pink-white mayflowers growing at its foot through dead leaves and snow">
  <defs>
    <linearGradient id="msky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#07060f"/><stop offset=".68" stop-color="#211a33"/><stop offset="1" stop-color="#120e1c"/></linearGradient>
    <linearGradient id="mground" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#16121f"/><stop offset="1" stop-color="#07060b"/></linearGradient>
    <radialGradient id="mglow"><stop offset="0" stop-color="#fff6fa" stop-opacity=".55"/><stop offset="1" stop-color="#fff6fa" stop-opacity="0"/></radialGradient>
    <linearGradient id="mspill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff3f8" stop-opacity=".32"/><stop offset="1" stop-color="#fff3f8" stop-opacity="0"/></linearGradient>
  </defs>
  <rect width="300" height="420" fill="url(#msky)"/>
  <g fill="#eeeaf6" opacity=".8">{stars}</g>
  <rect y="300" width="300" height="120" fill="url(#mground)"/>
  <ellipse cx="150" cy="226" rx="70" ry="92" fill="url(#mglow)"/>
  <path d="M118 300 L92 360 H208 L182 300 Z" fill="url(#mspill)"/>
  <rect x="116" y="148" width="68" height="153" fill="#fff8fb"/>
  <rect x="120" y="152" width="58" height="149" fill="#e9e3ec"/>
  <path d="M178 152 V301" stroke="#ffffff" stroke-width="3"/>
  <circle cx="170" cy="230" r="2.6" fill="#b8aec2"/>
  <g fill="#5a3f2e" opacity=".85">{dead}</g>
  <path d="{vine}" stroke="#2e4a3a" stroke-width="1.6" fill="none"/>
  <g fill="#2e4a3a">{leaves}</g>
  {flowers}
  <g fill="#f4f1f8" opacity=".75">{snow}</g>
  <text x="150" y="374" text-anchor="middle" fill="#eeeaf3" font-family="Lora, Georgia, serif" font-size="13" letter-spacing="6">THE LIFE OF A</text>
  <text x="150" y="398" text-anchor="middle" fill="#eeeaf3" font-family="Lora, Georgia, serif" font-size="26" letter-spacing="3">MAYFLOWER</text>
  <text x="150" y="414" text-anchor="middle" fill="#f0a9c4" font-family="Inter, sans-serif" font-size="9" letter-spacing="4">CGREYICE</text>
</svg>"""


def gone_cover():
    """Drawn cover for Gone Ahead: dawn over a high pasture, a walled town small on its bluff
    below, and one hooded figure with a bow far up the track, walking away. A single green
    leaf is falling in the foreground."""
    stars = "".join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y, r in
                    ((28, 34, 1), (66, 76, 0.8), (112, 24, 1.1), (178, 46, 0.8), (232, 30, 1), (276, 70, 0.8),
                     (40, 128, 0.7), (150, 96, 0.7), (206, 120, 0.6)))
    return f"""<svg class="cover-art" viewBox="0 0 300 420" role="img" aria-label="Cover: dawn over a high pasture, a small walled town on a bluff below, and a hooded figure with a bow walking away up the track, with one green leaf falling">
  <defs>
    <linearGradient id="gsky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0b1720"/><stop offset=".3" stop-color="#22404f"/><stop offset=".46" stop-color="#8f7c74"/><stop offset=".56" stop-color="#e2b88e"/><stop offset="1" stop-color="#f0d3a8"/></linearGradient>
    <radialGradient id="gsun"><stop offset="0" stop-color="#fff1d6" stop-opacity=".85"/><stop offset="1" stop-color="#fff1d6" stop-opacity="0"/></radialGradient>
    <linearGradient id="gpath" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#d8c79c" stop-opacity=".55"/><stop offset="1" stop-color="#d8c79c" stop-opacity=".15"/></linearGradient>
  </defs>
  <rect width="300" height="420" fill="url(#gsky)"/>
  <g fill="#eef3f6" opacity=".55">{stars}</g>
  <circle cx="258" cy="214" r="90" fill="url(#gsun)"/>
  <path d="M0 262 C 50 244, 110 252, 160 236 S 250 214, 300 222 V420 H0 Z" fill="#3a5a5c" opacity=".75"/>
  <path d="M0 300 C 18 292, 46 290, 72 298 L 84 322 H0 Z" fill="#1c3533"/>
  <g fill="#122523">
    <rect x="8" y="282" width="58" height="14"/><rect x="40" y="270" width="9" height="26"/><rect x="14" y="276" width="7" height="20"/>
    <path d="M8 282 h4 v-3 h4 v3 h4 v-3 h4 v3 h4 v-3 h4 v3 h4 v-3 h4 v3 h4 v-3 h4 v3 h4 v-3 h4 v3 h4 v-3 h4 v3"/>
  </g>
  <path d="M0 340 C 70 318, 150 286, 206 238 S 276 188, 300 184 V420 H0 Z" fill="#1d3a32"/>
  <path d="M120 420 C 134 388, 128 352, 158 316 S 196 250, 214 214" stroke="url(#gpath)" stroke-width="3.5" fill="none" stroke-linecap="round"/>
  <g fill="#0a1513" stroke="#0a1513" stroke-linecap="round">
    <path d="M208 194 l-5 -11 M210.5 192.5 l-3.5 -12" stroke-width="1.3" fill="none"/>
    <path d="M214 181 l-5 8 c-2 3 -3 6 -3 9 l-5 18 h26 l-5 -18 c0 -3 -1 -6 -3 -9 z" stroke="none"/>
    <path d="M209.5 216 l-2 8 M218.5 216 l2.5 7" stroke-width="2.6" fill="none"/>
    <path d="M221 178 q 13 19 2 40" stroke-width="1.6" fill="none"/>
  </g>
  <path d="M0 352 C 90 338, 200 346, 300 332 V420 H0 Z" fill="#0d1d19"/>
  <g transform="translate(78 330) rotate(-28)">
    <path d="M0 -11 C 7 -5, 7 5, 0 11 C -7 5, -7 -5, 0 -11 Z" fill="#7fd36e"/>
    <path d="M0 -10 V 13" stroke="#3f8a3a" stroke-width="1"/>
  </g>
  <text x="150" y="384" text-anchor="middle" fill="#eef3f6" font-family="Lora, Georgia, serif" font-size="30" letter-spacing="4">GONE AHEAD</text>
  <text x="150" y="408" text-anchor="middle" fill="#6fe0d4" font-family="Inter, sans-serif" font-size="11" letter-spacing="4">CGREYICE</text>
</svg>"""


FISHERMAN = {"key": "", "dir": ROOT, "out": "", "comments": "", "cover": cover_html,
             "tag_links": {"Isekai": ("secret", "voyager/")}}
VOYAGER = {"key": "voyager", "dir": ROOT / "voyager", "out": "voyager/", "comments": "voyager_comments",
           "cover": voyager_cover, "tag_links": {"Isekai": ("link", "../")}}
ELSEWHERE = {"key": "elsewhere", "dir": ROOT / "elsewhere", "out": "elsewhere/", "comments": "elsewhere_comments",
             "cover": elsewhere_cover, "tag_links": {"LitRPG": ("link", "../voyager/")}}
MAYFLOWER = {"key": "mayflower", "dir": ROOT / "mayflower", "out": "mayflower/", "comments": "mayflower_comments",
             "cover": mayflower_cover, "tag_links": {"Tower climbing": ("link", "../voyager/")}}
if ELSEWHERE_ON:
    VOYAGER["tag_links"]["Slow reveal"] = ("signin", "../elsewhere/")
if MAYFLOWER_ON:
    VOYAGER["tag_links"]["Tower climbing"] = ("phrase", "../mayflower/")
GONE = {"key": "gone", "dir": ROOT / "gone", "out": "gone/", "comments": "gone_comments",
        "cover": gone_cover, "tag_links": {"Isekai": ("link", "../")}}
if GONE_ON:
    FISHERMAN["corner"] = "gone/"
NOVELS = ((FISHERMAN, VOYAGER) + ((ELSEWHERE,) if ELSEWHERE_ON else ()) + ((MAYFLOWER,) if MAYFLOWER_ON else ())
          + ((GONE,) if GONE_ON else ()))
SUMMIT = {"key": "summit", "comments": ""}
if SUMMIT_ON:
    FISHERMAN["door"] = "summit/"


def summit_page():
    """The sealed shelf: a lock screen, then shelf.js decrypts the list and chapters in place.
    Nothing readable is in the page itself, not even the book's title."""
    lock = icon("close")
    return head("ArsNovella", "", "", '<meta name="robots" content="noindex, nofollow">\n'
                '<script src="assets/shelf.js" defer></script>\n', SUMMIT) + f"""<body class="summit">
<header class="topbar">
  <a class="brand" href="#/">{icon("book")}<span data-brand>ArsNovella</span></a>
  <div class="tools">
    <a class="tool" href="#/" data-list-btn hidden>{icon("list")}<span>Chapters</span></a>
    <button type="button" class="tool" data-open-settings title="Reader settings">{icon("settings")}<span>Settings</span></button>
    <button type="button" class="tool" data-lock hidden title="Lock and forget the key on this device">{lock}<span>Lock</span></button>
  </div>
  <div class="progress" aria-hidden="true"><div class="progress-bar"></div></div>
</header>
<main class="wrap summit-wrap">
  <section class="lock-screen" data-lockview>
    <h1>Locked</h1>
    <p class="meta">Type the passphrase to open it.</p>
    <form class="code-form" data-lock-form autocomplete="off" novalidate>
      <label><span class="sr">Passphrase</span><input name="pass" type="password" maxlength="200" placeholder="Passphrase" autocomplete="current-password" autocapitalize="off" autocorrect="off" spellcheck="false"></label>
      <button type="submit" class="btn primary">Unlock</button>
    </form>
    <label class="remember"><input type="checkbox" checked data-remember> Remember on this device</label>
    <p class="code-msg" data-lock-msg aria-live="polite"></p>
  </section>
  <section data-listview hidden></section>
  <section data-readview hidden></section>
</main>
{settings_drawer()}
</body>
</html>
"""


def load_chapters(folder):
    chapters = sorted((parse_chapter(p) for p in (folder / "chapters").glob("*.md")), key=lambda c: c["n"])
    nums = [c["n"] for c in chapters]
    if len(nums) != len(set(nums)):
        raise SystemExit(f"{folder.name}: duplicate chapter numbers: {nums}")
    return chapters


def main():
    # Write in place and prune stale files afterwards: deleting docs/ outright fails on
    # Windows while a preview server or OneDrive has a handle on it.
    written = set()

    def write(rel, text):
        p = OUT / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        written.add(p.resolve())

    write(".nojekyll", "")
    if (SRC / "cover.jpg").exists():
        p = OUT / "assets/cover.jpg"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((SRC / "cover.jpg").read_bytes())
        written.add(p.resolve())
    for cfg in NOVELS:
        novel = json.loads((cfg["dir"] / "novel.json").read_text(encoding="utf-8"))
        chapters = load_chapters(cfg["dir"])
        out = cfg["out"]
        for f in ("reader.css", "reader.js", "comments.js"):
            write(f"{out}assets/{f}", (SRC / f).read_text(encoding="utf-8"))
        write(f"{out}index.html", series_page(novel, chapters, cfg))
        for i, c in enumerate(chapters):
            write(f'{out}read/{c["n"]}/index.html', chapter_page(novel, chapters, i, cfg))
        print(f"{novel['short_title']}: {len(chapters)} chapter(s), "
              f"{sum(c['words'] for c in chapters):,} words -> {OUT / out}")
    if SUMMIT_ON:
        for f in ("reader.css", "reader.js", "shelf.js"):
            write(f"summit/assets/{f}", (SRC / f).read_text(encoding="utf-8"))
        write("summit/index.html", summit_page())
        n = 0
        for p in sorted(SEALED.rglob("*")):
            if p.is_file() and (p.suffix == ".enc" or p.name == "shelf.json"):
                dst = OUT / "summit" / "data" / p.relative_to(SEALED)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(p.read_bytes())
                written.add(dst.resolve())
                n += p.suffix == ".enc"
        print(f"Sealed shelf: {n} encrypted file(s) -> {OUT / 'summit'}")
    for p in OUT.rglob("*"):
        if p.is_file() and p.resolve() not in written:
            p.unlink()
    for d in sorted((d for d in OUT.rglob("*") if d.is_dir()), reverse=True):
        try:
            d.rmdir()  # only succeeds when empty
        except OSError:
            pass


if __name__ == "__main__":
    main()
