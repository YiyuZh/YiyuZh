#!/usr/bin/env python3
"""Rewrite the profile README's Open source and Projects tables from github.json.

Runs in the profile repository's six-hourly data workflow (copied there as
.github/scripts/readme-sections.py), after star-badges.py has put the stars
badges on the data branch. It replaces what sits between these markers in
README.md:

    <!-- open-source:start --> ... <!-- open-source:end -->
    <!-- projects:start --> ... <!-- projects:end -->

- Open source: one cell per repository I have sent pull requests to, most
  merged first, with its stars badge, the pull request counts and a line on
  what the work was. A new upstream repository shows up on its own.
- Projects: my own repositories, most recently pushed first, with a line on
  each, its stars badge and the date of the last push; zenithy.art last.

The workflow commits README.md to main only when the text changed.

Usage: readme-sections.py --data dist/github.json --readme README.md --owner YiyuZh
"""
import argparse
import datetime as dt
import html
import json
import re
import sys

# What the work was, in a line, for repositories whose name alone doesn't say.
OSS_NOTES = {
    "mvanhorn/last30days-skill": "GitHub picks, news coverage, evidence, video comments, Windows",
    "jingyaogong/minimind": "Tool rewards, SFT loss, token usage, retrieval evals, distillation memory",
    "TencentCloud/TencentDB-Agent-Memory": "SDK, panel, wiki import, offload, storage",
    "magpie-community/plugins": "Codex-free-api provider plugin",
}
# Shown in full where the repository name alone is too generic.
OSS_FULL_NAME = {"magpie-community/plugins"}
PROJECT_NOTES = {
    "Codex-free-api": "Magpie provider plugin: cleans Codex requests and sends them straight to the official OpenAI API",
    "HireMate": "AI hiring assistant: resume parsing, candidate screening, batch first-round review",
    "ai-interview": "AI interview practice",
    "dsh-skillflux": "Runtime skill manager for DeepSeek Harness: discover, route, mount and unload agent skills",
    "grab.dev": "Login-free article extraction and Markdown export, with an optional self-hosted archive",
    "schedule-sync": "Account and multi-device sync service for Schedule",
}
SITE_ROW = ("zenithy.art", "https://zenithy.art",
            "Personal portal: blog, idea board, an AI assistant over my projects, and small tools such as a cross-device capture app")


def esc(value):
    return html.escape(str(value), quote=True)


def slug(repo):
    return re.sub(r"[^a-z0-9]+", "-", repo.lower()).strip("-")


def badge(owner, repo):
    # The count lives in the badge image, so the README text stays the same
    # from run to run and main only gets a commit when a table really changed.
    src = f"https://raw.githubusercontent.com/{owner}/{owner}/data/badges/stars-{slug(repo)}.svg"
    return f'<img src="{src}" alt="GitHub stars" />'


def counts(repo):
    pulls = repo.get("pulls") or []
    total = repo.get("prs") if repo.get("prs") is not None else len(pulls)
    merged = repo.get("merged") if repo.get("merged") is not None else sum(p.get("state") == "merged" for p in pulls)
    opened = repo.get("open") if repo.get("open") is not None else sum(p.get("state") == "open" for p in pulls)
    return int(total or 0), int(merged or 0), int(opened or 0)


def open_source(data, owner):
    repos = [repo for repo in data.get("openSource") or [] if repo.get("repo")]
    repos.sort(key=lambda repo: (-counts(repo)[1], -counts(repo)[0], -(repo.get("stars") or 0)))
    cells = []
    for repo in repos:
        full = repo["repo"]
        name = full if full in OSS_FULL_NAME else full.split("/")[-1]
        total, merged, opened = counts(repo)
        tally = f"{total} PR{'s' if total != 1 else ''}"
        if merged:
            tally += f" · {merged} merged"
        elif opened:
            tally += " · in review"
        note = OSS_NOTES.get(full) or (repo.get("description") or "")[:70]
        link = repo.get("pullsUrl") or repo.get("url") or f"https://github.com/{full}"
        sub = esc(tally) + (f"<br/>{esc(note)}" if note else "")
        cells.append(
            '    <td align="center" width="50%">\n'
            f'      <a href="{esc(link)}"><b>{esc(name)}</b></a><br/><br/>\n'
            f"      {badge(owner, full)}<br/>\n"
            f"      <sub>{sub}</sub>\n"
            "    </td>"
        )
    if not cells:
        return None
    rows = ["  <tr>\n" + "\n".join(cells[i:i + 2]) + "\n  </tr>" for i in range(0, len(cells), 2)]
    return "<table>\n" + "\n".join(rows) + "\n</table>"


def pushed(iso, today):
    try:
        day = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).date()
    except ValueError:
        return ""
    return day.strftime("%b %d").replace(" 0", " ") + ("" if day.year == today.year else f", {day.year}")


def projects(data, owner, today):
    login = str(data.get("login") or owner).lower()
    repos = [repo for repo in data.get("repos") or []
             if repo.get("name") and str(repo["name"]).lower() != login]
    repos.sort(key=lambda repo: str(repo.get("pushedAt") or ""), reverse=True)
    rows = []
    for repo in repos:
        name = str(repo["name"])
        note = PROJECT_NOTES.get(name) or repo.get("description") or ""
        url = repo.get("url") or f"https://github.com/{owner}/{name}"
        rows.append(
            "  <tr>\n"
            f'    <td><a href="{esc(url)}"><b>{esc(name)}</b></a></td>\n'
            f"    <td>{esc(note)}</td>\n"
            f"    <td>{badge(owner, f'{owner}/{name}')}</td>\n"
            f"    <td>{esc(pushed(repo.get('pushedAt'), today))}</td>\n"
            "  </tr>"
        )
    if not rows:
        return None
    name, url, note = SITE_ROW
    rows.append(
        "  <tr>\n"
        f'    <td><a href="{url}"><b>{name}</b></a></td>\n'
        f"    <td>{esc(note)}</td>\n"
        "    <td></td>\n"
        "    <td></td>\n"
        "  </tr>"
    )
    return "<table>\n" + "\n".join(rows) + "\n</table>"


def replace(text, key, body):
    pattern = re.compile(rf"(<!-- {key}:start -->\n).*?(\n<!-- {key}:end -->)", re.S)
    if not pattern.search(text):
        print(f"{key}: markers not found, left as is", file=sys.stderr)
        return text
    if body is None:
        print(f"{key}: no data, left as is", file=sys.stderr)
        return text
    return pattern.sub(lambda match: match.group(1) + body + match.group(2), text, count=1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--readme", required=True)
    parser.add_argument("--owner", required=True)
    args = parser.parse_args()
    data = json.load(open(args.data, encoding="utf-8"))
    with open(args.readme, encoding="utf-8") as handle:
        before = handle.read()
    today = dt.datetime.now(dt.timezone.utc).date()
    after = replace(before, "open-source", open_source(data, args.owner))
    after = replace(after, "projects", projects(data, args.owner, today))
    if after != before:
        with open(args.readme, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(after)
        print("README.md updated")
    else:
        print("README.md unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
