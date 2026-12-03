#!/usr/bin/env python3
"""Draw the profile README's cards as SVG, in light and dark.

Runs in the profile repository's six-hourly data workflow after
github-snapshot.py (copied there as .github/scripts/readme-cards.py) and writes
to <out>/ (published on the data branch):

- banner-light.svg / banner-dark.svg: the zenithy.art horizon. The Zenithy ring
  rises out of the horizon line to its zenith, "is making ..." types out (AI
  products, then the newest pushes and pull requests in github.json), the
  motto stands on the line, the 無限進步 seal stamps down, and a row of live
  numbers (contributions, pull requests, upstream stars) sits below.
- prs-light.svg / prs-dark.svg: the five newest pull requests to other
  people's repositories, merged ones marked with a red 合.
- posts-light.svg / posts-dark.svg: the newest posts on zenithy.art/blog,
  read from its RSS feed (the public posts API when the feed is unreachable).

A card whose source cannot be read keeps the copy already on the data branch,
so a published card never disappears.

Usage: readme-cards.py --data dist/github.json --out dist/cards --owner YiyuZh
"""
import argparse
import datetime as dt
import html
import json
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET

FONT = "'Segoe UI',-apple-system,BlinkMacSystemFont,'Helvetica Neue',Arial,'PingFang SC','Microsoft YaHei',sans-serif"
SEAL_FONT = "'Noto Serif TC','Songti TC','Source Han Serif TC',PMingLiU,MingLiU,SimSun,serif"
THEMES = {
    "light": {"ink": "#111111", "text": "#2b2b2b", "muted": "#666666", "faint": "#d0d0d0", "rule": "#e8e8e8",
              "sun": "#111111", "ring": "#ffffff", "seal": "#b4232a", "chop": "#ffffff", "open": "#3a3a3a"},
    "dark": {"ink": "#e6edf3", "text": "#c9d1d9", "muted": "#8b949e", "faint": "#3d444d", "rule": "#262c33",
             "sun": "#e6edf3", "ring": "#0d1117", "seal": "#e5534b", "chop": "#0d1117", "open": "#adbac7"},
}
TYPING_LEAD = "is making AI products"
TYPING_FALLBACK = ["is making HireMate", "is making AI-Interview", "is making zenithy.art"]
MOTTO = "The horizon keeps moving, so I keep building."
UA = {"User-Agent": "zenithy-profile-cards"}
SITE = "https://zenithy.art"


def esc(value):
    return html.escape(str(value), quote=True)


def clip(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def compact(number):
    number = int(number)
    if number >= 1000:
        scaled = number / 1000
        return (f"{scaled:.1f}".rstrip("0").rstrip(".") if scaled < 10 else str(round(scaled))) + "k"
    return str(number)


def ago(iso, now):
    try:
        moment = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return ""
    seconds = max(0, (now - moment).total_seconds())
    if seconds < 3600:
        return f"{max(1, round(seconds / 60))}m ago"
    if seconds < 86400:
        return f"{round(seconds / 3600)}h ago"
    if seconds < 86400 * 45:
        return f"{round(seconds / 86400)}d ago"
    return moment.strftime("%b %-d") if os.name != "nt" else moment.strftime("%b %d")


def fetch(url, timeout=20):
    request = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def seal(theme, x, y, size):
    """無限進步, two columns read right to left, as on zenithy.art."""
    c = THEMES[theme]
    pad, gap = 9, 5
    w = h = size * 2 + gap + pad * 2
    left, right = x + pad + size / 2, x + pad + size * 1.5 + gap
    top, bottom = y + pad + size * 0.88, y + pad + size * 1.88 + gap
    chars = [(right, top, "無"), (right, bottom, "限"), (left, top, "進"), (left, bottom, "步")]
    text = "".join(f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle">{ch}</text>' for cx, cy, ch in chars)
    return (f'<g class="seal" font-family="{SEAL_FONT}" font-size="{size}" font-weight="700" fill="{c["seal"]}">'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{c["seal"]}" fill-opacity="0.06" '
            f'stroke="{c["seal"]}" stroke-width="3"/>{text}</g>')


def typing_lines(data):
    """The banner's four "is making ..." lines: AI products, then the three
    newest things in github.json, a push to one of my repositories ("is making
    Codex-free-api") or a pull request to someone else's ("is contributing to
    last30days-skill"). They follow the six-hourly data, like the stars."""
    login = str(data.get("login") or "").lower()
    events = []
    for repo in data.get("repos") or []:
        name = str(repo.get("name") or "")
        if name and name.lower() != login and repo.get("pushedAt"):
            events.append((repo["pushedAt"], f"is making {name}"))
    for repo in data.get("openSource") or []:
        latest = max((pull.get("createdAt") or "" for pull in repo.get("pulls") or []), default="")
        if latest and repo.get("repo"):
            events.append((latest, f"is contributing to {repo['repo'].split('/')[-1]}"))
    picked = []
    for _, line in sorted(events, reverse=True):
        if line not in picked:
            picked.append(line)
    for line in TYPING_FALLBACK:
        if line not in picked:
            picked.append(line)
    return [TYPING_LEAD] + picked[:3]


def banner(data, theme, now):
    c = THEMES[theme]
    typing = typing_lines(data)
    days = (data.get("calendar") or {}).get("days") or []
    cutoff = (now - dt.timedelta(days=365)).date().isoformat()
    contributions = sum(int(day.get("c") or 0) for day in days if str(day.get("d", "")) > cutoff)
    upstream = sorted(data.get("openSource") or [], key=lambda repo: -(repo.get("stars") or 0))
    pulls = data.get("pullRequests") or sum(repo.get("prs") or 0 for repo in upstream)
    stats = [(f"{contributions}", "contributions in the last year"), (f"{pulls}", "pull requests to open source")]
    if upstream:
        top = upstream[0]
        stats.append((f"{compact(top.get('stars') or 0)}★", top["repo"].split("/")[-1]))
    row, x = [], 0
    for value, label in stats:
        row.append(f'<tspan font-weight="700" fill="{c["ink"]}">{esc(value)}</tspan>'
                   f'<tspan fill="{c["muted"]}"> {esc(label)}</tspan>')
    stat_text = f'<tspan fill="{c["faint"]}">   ·   </tspan>'.join(row)
    lines = "".join(f'<text class="line l{i}" x="0" y="112">{esc(line)}</text>' for i, line in enumerate(typing))
    delays = "".join(f".l{i}{{animation-delay:{i * 3}s}}" for i in range(len(typing)))
    sun_x, horizon = 640, 172
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="840" height="226" viewBox="0 0 840 226" role="img" aria-label="Zenithy is making AI products. {esc(MOTTO)}">
<title>Zenithy is making AI products. {esc(MOTTO)}</title>
<style>
text{{font-family:{FONT}}}
.sun{{animation:rise 1.8s cubic-bezier(.16,1,.3,1) .2s both}}
.meridian{{stroke-dasharray:4 5;animation:fade 1.2s ease-out .6s both}}
.zenith{{animation:fade .6s ease-out 1.4s both}}
.seal{{transform-box:fill-box;transform-origin:center;transform:rotate(-5deg);animation:stamp .64s cubic-bezier(.16,1,.3,1) 1.7s both}}
.line{{font-size:22px;font-weight:600;fill:{c["text"]};clip-path:inset(0 100% 0 0);animation:type 12s infinite both}}
{delays}
@keyframes rise{{from{{transform:translateY(150px)}}to{{transform:translateY(0)}}}}
@keyframes fade{{from{{opacity:0}}}}
@keyframes stamp{{0%{{opacity:0;transform:rotate(-12deg) scale(1.6)}}55%{{opacity:.95;transform:rotate(-4deg) scale(.96)}}100%{{opacity:.95;transform:rotate(-5deg) scale(1)}}}}
@keyframes type{{0%{{opacity:1;clip-path:inset(0 100% 0 0);animation-timing-function:steps(22,end)}}11%{{clip-path:inset(0 0 0 0)}}23%{{opacity:1;clip-path:inset(0 0 0 0)}}25%,100%{{opacity:0;clip-path:inset(0 0 0 0)}}}}
@media (prefers-reduced-motion:reduce){{.sun,.meridian,.zenith,.seal{{animation:none}}.line{{animation:none;clip-path:none;opacity:0}}.l0{{opacity:1}}}}
</style>
<defs><clipPath id="sky"><rect x="0" y="0" width="840" height="{horizon}"/></clipPath></defs>
<text x="0" y="66" font-size="46" font-weight="800" letter-spacing="-1" fill="{c["ink"]}">Zenithy</text>
{lines}
<line class="meridian" x1="{sun_x}" y1="26" x2="{sun_x}" y2="{horizon}" stroke="{c["faint"]}" stroke-width="1"/>
<text class="zenith" x="{sun_x}" y="14" text-anchor="middle" font-size="10" font-weight="600" letter-spacing="3" fill="{c["muted"]}">ZENITH</text>
<g clip-path="url(#sky)"><g class="sun"><circle cx="{sun_x}" cy="72" r="40" fill="{c["sun"]}"/><circle cx="{sun_x}" cy="72" r="12" fill="none" stroke="{c["ring"]}" stroke-width="7.5"/></g></g>
<text x="0" y="{horizon - 9}" font-size="14" font-weight="650" fill="{c["ink"]}">{esc(MOTTO)}</text>
<line x1="0" y1="{horizon}" x2="840" y2="{horizon}" stroke="{c["ink"]}" stroke-width="1.5"/>
{seal(theme, 768, horizon - 34, 22)}
<text x="0" y="{horizon + 40}" font-size="13">{stat_text}</text>
</svg>
"""


def list_card(title, rows, theme, empty):
    """rows: (marker, lead, text, right) tuples; marker is merged/open/closed/date."""
    c = THEMES[theme]
    height = 48 + max(1, len(rows)) * 34 + 6
    parts = [f'<text x="0" y="22" font-size="13" font-weight="700" letter-spacing=".4" fill="{c["ink"]}">{esc(title)}</text>',
             f'<line x1="0" y1="36" x2="840" y2="36" stroke="{c["ink"]}" stroke-width="1.5"/>']
    if not rows:
        parts.append(f'<text x="0" y="66" font-size="13" fill="{c["muted"]}">{esc(empty)}</text>')
    for index, (marker, lead, text, right) in enumerate(rows):
        y = 48 + index * 34 + 21
        if marker == "merged":
            parts.append(f'<g transform="translate(0 {y - 13})"><rect width="18" height="18" rx="3" fill="{c["seal"]}" transform="rotate(-4 9 9)"/>'
                         f'<text x="9" y="13.5" text-anchor="middle" font-family="{SEAL_FONT}" font-size="11" font-weight="700" fill="{c["chop"]}">合</text></g>')
        elif marker in ("open", "closed"):
            parts.append(f'<rect x="7" y="{y - 11}" width="4" height="14" rx="1" fill="{c["open"] if marker == "open" else c["faint"]}"/>')
        lead_x = 30 if marker != "date" else 0
        parts.append(f'<text x="{lead_x}" y="{y}" font-size="13" font-weight="700" fill="{c["ink"] if marker != "date" else c["muted"]}" '
                     f'style="font-variant-numeric:tabular-nums">{esc(lead)}</text>')
        parts.append(f'<text x="{lead_x + (62 if marker != "date" else 96)}" y="{y}" font-size="13.5" fill="{c["text"]}">{esc(text)}</text>')
        if right:
            parts.append(f'<text x="840" y="{y}" text-anchor="end" font-size="12.5" fill="{c["muted"]}">{esc(right)}</text>')
        if index < len(rows) - 1:
            parts.append(f'<line x1="0" y1="{y + 13}" x2="840" y2="{y + 13}" stroke="{c["rule"]}" stroke-width="1"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="840" height="{height}" viewBox="0 0 840 {height}" role="img" aria-label="{esc(title)}">'
            f'<title>{esc(title)}</title><style>text{{font-family:{FONT}}}</style>{"".join(parts)}</svg>\n')


def pr_rows(data, now):
    pulls = []
    for repo in data.get("openSource") or []:
        for pull in repo.get("pulls") or []:
            pulls.append((pull.get("createdAt") or "", repo["repo"].split("/")[-1], pull))
    pulls.sort(key=lambda item: item[0], reverse=True)
    return [(pull.get("state") or "open", f"#{pull['number']}", clip(pull["title"], 64),
             f"{name} · {ago(created, now)}" if created else name)
            for created, name, pull in pulls[:5]]


def post_rows():
    posts = []
    try:
        root = ET.fromstring(fetch(f"{SITE}/blog/rss.xml"))
        for item in root.iter("item"):
            date = item.findtext("pubDate") or ""
            try:
                when = dt.datetime.strptime(date, "%a, %d %b %Y %H:%M:%S %Z").date().isoformat()
            except ValueError:
                when = ""
            posts.append((when, item.findtext("title") or ""))
    except Exception as error:  # noqa: BLE001 - fall back to the API, then to the old card
        print(f"rss unavailable ({error}); trying the posts API", file=sys.stderr)
        data = json.loads(fetch(f"{SITE}/api/blog/posts"))
        for post in data.get("posts") or []:
            if post.get("published") is not False:
                posts.append((str(post.get("date") or "")[:10], post.get("title") or post.get("slug") or ""))
        posts.sort(reverse=True)
    return [("date", when, clip(title, 70), "") for when, title in posts[:5]]


def keep_previous(owner, out, name):
    url = f"https://raw.githubusercontent.com/{owner}/{owner}/data/cards/{name}"
    try:
        body = fetch(url)
        if body.lstrip().startswith(b"<svg"):
            with open(os.path.join(out, name), "wb") as handle:
                handle.write(body)
            print(f"{name}: kept the previous copy")
            return
    except Exception as error:  # noqa: BLE001
        print(f"{name}: no previous copy ({error})", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--owner", required=True)
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    data = json.load(open(args.data, encoding="utf-8"))
    now = dt.datetime.now(dt.timezone.utc)

    def write(name, body):
        with open(os.path.join(args.out, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        print(f"{name}: {len(body)} bytes")

    prs = pr_rows(data, now)
    try:
        posts = post_rows()
    except Exception as error:  # noqa: BLE001
        print(f"posts unavailable ({error})", file=sys.stderr)
        posts = None
    for theme in THEMES:
        write(f"banner-{theme}.svg", banner(data, theme, now))
        write(f"prs-{theme}.svg", list_card("RECENT PULL REQUESTS", prs, theme, "No pull requests yet."))
        if posts is not None:
            write(f"posts-{theme}.svg", list_card("LATEST WRITING", posts, theme, "First posts are on the way."))
        else:
            keep_previous(args.owner, args.out, f"posts-{theme}.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
