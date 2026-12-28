#!/usr/bin/env python3
"""Zero-dependency GitHub profile stats & top-languages SVG generator.

Generates light and dark theme SVG cards into the output directory so your
profile README stays fast and reliable without third-party Vercel rate limits.

Usage:
  GITHUB_TOKEN=... python generate_stats.py --username MHRAhamed --output-dir dist
  python generate_stats.py --sample --output-dir preview
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

GRAPHQL_URL = "https://api.github.com/graphql"
REST_BASE = "https://api.github.com"

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "title": "#58a6ff",
        "text": "#c9d1d9",
        "muted": "#8b949e",
        "icon": "#3fb950",
        "track": "#21262d",
        "accent": "#58a6ff",
    },
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "title": "#0969da",
        "text": "#1f2328",
        "muted": "#656d76",
        "icon": "#1a7f37",
        "track": "#eaeef2",
        "accent": "#0969da",
    },
}

KNOWN_LANG_COLORS: dict[str, str] = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "PHP": "#4F5D95",
    "C": "#555555",
    "C++": "#f34b7d",
    "C#": "#178600",
    "Java": "#b07219",
    "Dart": "#00B4AB",
    "Jupyter Notebook": "#DA5B0B",
    "Kotlin": "#A97BFF",
    "Shell": "#89e051",
    "Hack": "#878787",
}

FALLBACK_LANG_COLORS = [
    "#3572A5",
    "#f1e05a",
    "#02569B",
    "#4F5D95",
    "#e34c26",
    "#563d7c",
    "#00599C",
    "#178600",
    "#b07219",
    "#555555",
]

# Simple 16x16 Octicon-style SVG paths (single color via fill)
ICONS = {
    "star": "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.75.75 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z",
    "commit": "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
    "pr": "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z",
    "issue": "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z",
    "repo": "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z",
    "contrib": "M2 2.5a.5.5 0 0 0-.5.5v1a.5.5 0 0 0 .5.5h1a.5.5 0 0 0 .5-.5V3a.5.5 0 0 0-.5-.5H2Zm4 0a.5.5 0 0 0-.5.5v1a.5.5 0 0 0 .5.5h1a.5.5 0 0 0 .5-.5V3a.5.5 0 0 0-.5-.5H6Zm4 0a.5.5 0 0 0-.5.5v1a.5.5 0 0 0 .5.5h1a.5.5 0 0 0 .5-.5V3a.5.5 0 0 0-.5-.5h-1Zm-8 4a.5.5 0 0 0-.5.5v1a.5.5 0 0 0 .5.5h1a.5.5 0 0 0 .5-.5V7a.5.5 0 0 0-.5-.5H2Zm4 0a.5.5 0 0 0-.5.5v1a.5.5 0 0 0 .5.5h1a.5.5 0 0 0 .5-.5V7a.5.5 0 0 0-.5-.5H6Zm4 0a.5.5 0 0 0-.5.5v1a.5.5 0 0 0 .5.5h1a.5.5 0 0 0 .5-.5V7a.5.5 0 0 0-.5-.5h-1Zm-8 4a.5.5 0 0 0-.5.5v1a.5.5 0 0 0 .5.5h1a.5.5 0 0 0 .5-.5v-1a.5.5 0 0 0-.5-.5H2Zm4 0a.5.5 0 0 0-.5.5v1a.5.5 0 0 0 .5.5h1a.5.5 0 0 0 .5-.5v-1a.5.5 0 0 0-.5-.5H6Z",
}

USER_OVERVIEW_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    login
    followers { totalCount }
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      isFork: false
      privacy: PUBLIC
      orderBy: { field: UPDATED_AT, direction: DESC }
    ) {
      totalCount
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalPullRequestReviewContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
      }
    }
  }
}
"""


def _http_json(
    url: str,
    *,
    token: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    headers = {
        "User-Agent": "profile-stats-svg-generator/1.0",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_stats_graphql(username: str, token: str) -> dict[str, Any]:
    cursor: str | None = None
    user_meta: dict[str, Any] | None = None
    total_stars = 0
    public_repos = 0
    lang_sizes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}

    while True:
        resp = _http_json(
            GRAPHQL_URL,
            token=token,
            payload={
                "query": USER_OVERVIEW_QUERY,
                "variables": {"login": username, "cursor": cursor},
            },
        )
        if resp.get("errors"):
            raise RuntimeError(f"GraphQL errors: {resp['errors']}")
        user = resp["data"]["user"]
        if not user:
            raise RuntimeError(f"GitHub user '{username}' not found")

        if user_meta is None:
            user_meta = user
        repos = user["repositories"]
        public_repos = repos["totalCount"]
        for repo in repos["nodes"]:
            total_stars += int(repo.get("stargazerCount") or 0)
            for edge in (repo.get("languages") or {}).get("edges") or []:
                size = int(edge.get("size") or 0)
                node = edge.get("node") or {}
                lname = node.get("name")
                if not lname or size <= 0:
                    continue
                lang_sizes[lname] = lang_sizes.get(lname, 0) + size
                if node.get("color"):
                    lang_colors[lname] = node["color"]

        page_info = repos["pageInfo"]
        if not page_info.get("hasNextPage"):
            break
        cursor = page_info.get("endCursor")

    assert user_meta is not None
    contrib = user_meta["contributionsCollection"]
    commits = int(contrib.get("totalCommitContributions") or 0)
    prs = int(contrib.get("totalPullRequestContributions") or 0)
    issues = int(contrib.get("totalIssueContributions") or 0)
    total_contribs = int(
        (contrib.get("contributionCalendar") or {}).get("totalContributions") or 0
    )

    return {
        "username": user_meta["login"],
        "display_name": user_meta.get("name") or user_meta["login"],
        "stars": total_stars,
        "commits": commits,
        "prs": prs,
        "issues": issues,
        "public_repos": public_repos,
        "followers": int((user_meta.get("followers") or {}).get("totalCount") or 0),
        "total_contributions": total_contribs,
        "languages": _top_languages(lang_sizes, lang_colors),
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def fetch_stats_rest(username: str, token: str | None) -> dict[str, Any]:
    """Fallback using public REST endpoints when GraphQL is unavailable."""
    user = _http_json(f"{REST_BASE}/users/{username}", token=token)
    repos: list[dict[str, Any]] = []
    page = 1
    while page <= 10:
        batch = _http_json(
            f"{REST_BASE}/users/{username}/repos?type=owner&per_page=100&page={page}",
            token=token,
        )
        if not isinstance(batch, list) or not batch:
            break
        repos.extend(r for r in batch if not r.get("fork"))
        if len(batch) < 100:
            break
        page += 1

    total_stars = sum(int(r.get("stargazers_count") or 0) for r in repos)
    lang_sizes: dict[str, int] = {}
    for repo in repos:
        lang = repo.get("language")
        if lang:
            lang_sizes[lang] = lang_sizes.get(lang, 0) + max(int(repo.get("size") or 1), 1)

    return {
        "username": user.get("login", username),
        "display_name": user.get("name") or username,
        "stars": total_stars,
        "commits": 0,
        "prs": 0,
        "issues": 0,
        "public_repos": int(user.get("public_repos") or len(repos)),
        "followers": int(user.get("followers") or 0),
        "total_contributions": 0,
        "languages": _top_languages(lang_sizes, {}),
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def sample_stats(username: str) -> dict[str, Any]:
    return {
        "username": username,
        "display_name": "Riham Ahamed",
        "stars": 24,
        "commits": 318,
        "prs": 19,
        "issues": 11,
        "public_repos": 16,
        "followers": 32,
        "total_contributions": 412,
        "languages": [
            {"name": "Python", "percent": 34.2, "color": "#3572A5"},
            {"name": "JavaScript", "percent": 22.8, "color": "#f1e05a"},
            {"name": "Dart", "percent": 17.5, "color": "#00B4AB"},
            {"name": "HTML", "percent": 11.4, "color": "#e34c26"},
            {"name": "PHP", "percent": 8.6, "color": "#4F5D95"},
            {"name": "C++", "percent": 5.5, "color": "#f34b7d"},
        ],
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def _top_languages(
    lang_sizes: dict[str, int],
    lang_colors: dict[str, str],
    limit: int = 6,
) -> list[dict[str, Any]]:
    total = sum(lang_sizes.values())
    if total <= 0:
        return []
    ranked = sorted(lang_sizes.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    subset_total = sum(v for _, v in ranked)
    out = []
    for idx, (name, size) in enumerate(ranked):
        color = (
            lang_colors.get(name)
            or KNOWN_LANG_COLORS.get(name)
            or FALLBACK_LANG_COLORS[idx % len(FALLBACK_LANG_COLORS)]
        )
        out.append(
            {
                "name": name,
                "percent": round((size / subset_total) * 100.0, 1),
                "color": color,
            }
        )
    return out


def _fmt_num(val: int) -> str:
    if val >= 1_000_000:
        return f"{val / 1_000_000:.1f}M"
    if val >= 10_000:
        return f"{val / 1_000:.1f}k"
    return f"{val:,}"


def render_stats_svg(stats: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    title = html.escape(f"{stats['display_name']}'s GitHub Stats")
    updated = html.escape(f"Updated {stats['updated_at']}")

    rows = [
        ("star", "Total Stars", _fmt_num(stats["stars"])),
        ("commit", "Commits (1y)", _fmt_num(stats["commits"])),
        ("pr", "Pull Requests (1y)", _fmt_num(stats["prs"])),
        ("issue", "Issues (1y)", _fmt_num(stats["issues"])),
        ("repo", "Public Repos", _fmt_num(stats["public_repos"])),
        ("contrib", "Contributions (1y)", _fmt_num(stats["total_contributions"])),
    ]

    row_svg = []
    start_y = 66
    step_y = 24
    for i, (icon_key, label, value) in enumerate(rows):
        y = start_y + i * step_y
        row_svg.append(
            f'<g transform="translate(24, {y})">'
            f'<svg width="16" height="16" viewBox="0 0 16 16" y="-12" fill="{t["icon"]}">'
            f'<path d="{ICONS[icon_key]}"/></svg>'
            f'<text x="26" y="0" class="label">{html.escape(label)}</text>'
            f'<text x="392" y="0" class="value" text-anchor="end">{html.escape(value)}</text>'
            f"</g>"
        )

    width = 440
    height = 216
    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="stats-title">
  <title id="stats-title">{title}</title>
  <style>
    .title {{ font: 700 17px 'Segoe UI', Ubuntu, Sans-Serif; fill: {t['title']}; }}
    .label {{ font: 500 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: {t['text']}; }}
    .value {{ font: 700 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: {t['text']}; }}
    .meta  {{ font: 400 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: {t['muted']}; }}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8" fill="{t['bg']}" stroke="{t['border']}"/>
  <text x="24" y="34" class="title">{title}</text>
  <text x="416" y="34" class="meta" text-anchor="end">{updated}</text>
  <line x1="24" y1="46" x2="416" y2="46" stroke="{t['border']}" stroke-width="1"/>
  {"".join(row_svg)}
</svg>
"""


def render_langs_svg(stats: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    langs: list[dict[str, Any]] = stats["languages"]
    title = "Top Languages"
    width = 440
    height = 216
    bar_x = 24
    bar_y = 62
    bar_w = 392
    bar_h = 12

    bar_segments = []
    if langs:
        cursor_x = float(bar_x)
        total_pct = sum(float(l["percent"]) for l in langs) or 100.0
        for idx, lang in enumerate(langs):
            seg_w = (float(lang["percent"]) / total_pct) * bar_w
            if idx == len(langs) - 1:
                seg_w = max(0.0, (bar_x + bar_w) - cursor_x)
            bar_segments.append(
                f'<rect x="{cursor_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="{bar_h}" fill="{html.escape(lang["color"])}"/>'
            )
            cursor_x += seg_w
    else:
        bar_segments.append(
            f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" fill="{t["track"]}"/>'
        )

    legend_items = []
    if langs:
        col_x = [24, 224]
        for idx, lang in enumerate(langs):
            col = idx % 2
            row = idx // 2
            x = col_x[col]
            y = 104 + row * 32
            name = html.escape(str(lang["name"]))
            pct = f"{float(lang['percent']):.1f}%"
            color = html.escape(str(lang["color"]))
            legend_items.append(
                f'<g transform="translate({x}, {y})">'
                f'<circle cx="6" cy="-4" r="5" fill="{color}"/>'
                f'<text x="18" y="0" class="lang">{name}</text>'
                f'<text x="18" y="14" class="meta">{pct}</text>'
                f"</g>"
            )
    else:
        legend_items.append(
            f'<text x="24" y="114" class="meta">No public language data yet.</text>'
        )

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="langs-title">
  <title id="langs-title">{title} for {html.escape(stats['username'])}</title>
  <defs>
    <clipPath id="lang-bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6"/>
    </clipPath>
  </defs>
  <style>
    .title {{ font: 700 17px 'Segoe UI', Ubuntu, Sans-Serif; fill: {t['title']}; }}
    .lang  {{ font: 600 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: {t['text']}; }}
    .meta  {{ font: 400 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: {t['muted']}; }}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8" fill="{t['bg']}" stroke="{t['border']}"/>
  <text x="24" y="34" class="title">{title}</text>
  <text x="416" y="34" class="meta" text-anchor="end">By repository bytes</text>
  <line x1="24" y1="46" x2="416" y2="46" stroke="{t['border']}" stroke-width="1"/>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6" fill="{t['track']}"/>
  <g clip-path="url(#lang-bar-clip)">
    {"".join(bar_segments)}
  </g>
  {"".join(legend_items)}
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate light/dark GitHub profile SVG cards.")
    parser.add_argument("--username", default=os.environ.get("GITHUB_REPOSITORY_OWNER", "MHRAhamed"))
    parser.add_argument("--output-dir", default="dist")
    parser.add_argument("--sample", action="store_true", help="Render SVGs with sample data (offline).")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    token = os.environ.get("GITHUB_TOKEN") or None
    if args.sample:
        stats = sample_stats(args.username)
    else:
        try:
            if not token:
                raise RuntimeError("GITHUB_TOKEN not set; falling back to REST API")
            stats = fetch_stats_graphql(args.username, token)
        except (urllib.error.URLError, RuntimeError, KeyError) as exc:
            print(f"[warn] GraphQL fetch failed ({exc}); trying REST API...", file=sys.stderr)
            stats = fetch_stats_rest(args.username, token)

    files = {
        "stats-dark.svg": render_stats_svg(stats, "dark"),
        "stats-light.svg": render_stats_svg(stats, "light"),
        "langs-dark.svg": render_langs_svg(stats, "dark"),
        "langs-light.svg": render_langs_svg(stats, "light"),
    }
    for fname, content in files.items():
        (out_dir / fname).write_text(content, encoding="utf-8")
        print(f"[ok] Wrote {out_dir / fname}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
