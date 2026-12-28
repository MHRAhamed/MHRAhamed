#!/usr/bin/env python3
"""Self-hosted GitHub Profile SVG Design System (zero third-party dependencies).

Generates adaptive light & dark SVG assets directly from GitHub's GraphQL API
(with REST fallback) so your profile README stays fast, bespoke, and immune to
third-party Vercel/Heroku rate limits.

Outputs (12 SVGs):
  - hero-dark.svg / hero-light.svg         (Animated cyber-editorial hero banner)
  - terminal-dark.svg / terminal-light.svg (Animated AI × Security terminal card)
  - stats-dark.svg / stats-light.svg       (Executive KPIs + computed streaks)
  - langs-dark.svg / langs-light.svg       (Language telemetry donut ring chart)
  - activity-dark.svg / activity-light.svg (30-day contribution velocity spline)
  - divider-dark.svg / divider-light.svg   (Minimal hairline gradient divider)
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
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
        "bg": "#0b1120",
        "bg2": "#111b2e",
        "card": "#0f172a",
        "border": "#1e293b",
        "border_hi": "#334155",
        "grid": "#1e293b",
        "text": "#f1f5f9",
        "text_sub": "#cbd5e1",
        "muted": "#94a3b8",
        "dim": "#64748b",
        "accent": "#38bdf8",
        "accent2": "#818cf8",
        "accent3": "#2dd4bf",
        "green": "#34d399",
        "amber": "#fbbf24",
        "red": "#f87171",
        "pill_bg": "#0c2d3f",
        "pill_border": "#0284c7",
        "term_bar": "#111827",
        "track": "#1e293b",
        "tile_bg": "#0c1425",
    },
    "light": {
        "bg": "#f8fafc",
        "bg2": "#eff6ff",
        "card": "#ffffff",
        "border": "#e2e8f0",
        "border_hi": "#cbd5e1",
        "grid": "#e2e8f0",
        "text": "#0f172a",
        "text_sub": "#334155",
        "muted": "#475569",
        "dim": "#64748b",
        "accent": "#0284c7",
        "accent2": "#4f46e5",
        "accent3": "#0d9488",
        "green": "#059669",
        "amber": "#d97706",
        "red": "#dc2626",
        "pill_bg": "#e0f2fe",
        "pill_border": "#7dd3fc",
        "term_bar": "#f1f5f9",
        "track": "#e2e8f0",
        "tile_bg": "#f8fafc",
    },
}

KNOWN_LANG_COLORS: dict[str, str] = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "PHP": "#4F5D95",
    "C": "#6b7280",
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
    "#38bdf8",
    "#818cf8",
    "#2dd4bf",
    "#f59e0b",
    "#ec4899",
    "#10b981",
    "#6366f1",
    "#64748b",
]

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
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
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
        "User-Agent": "mhr-profile-svg-system/2.0",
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


def _compute_streaks(days: list[dict[str, Any]]) -> tuple[int, int]:
    """Compute (current_streak, longest_streak) from ordered contributionDays."""
    if not days:
        return 0, 0

    longest = 0
    run = 0
    for d in days:
        if int(d.get("contributionCount") or 0) > 0:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 0

    # Current streak: walk backwards from latest day; allow today == 0 if yesterday > 0
    current = 0
    idx = len(days) - 1
    if idx >= 0 and int(days[idx].get("contributionCount") or 0) == 0:
        idx -= 1
    while idx >= 0 and int(days[idx].get("contributionCount") or 0) > 0:
        current += 1
        idx -= 1

    return current, longest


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
    cal = contrib.get("contributionCalendar") or {}
    all_days: list[dict[str, Any]] = []
    for week in cal.get("weeks") or []:
        for day in week.get("contributionDays") or []:
            all_days.append(
                {
                    "date": day.get("date", ""),
                    "contributionCount": int(day.get("contributionCount") or 0),
                }
            )
    all_days.sort(key=lambda d: d["date"])
    current_streak, longest_streak = _compute_streaks(all_days)
    recent_30 = all_days[-30:] if len(all_days) >= 30 else all_days

    return {
        "username": user_meta["login"],
        "display_name": user_meta.get("name") or user_meta["login"],
        "stars": total_stars,
        "commits": int(contrib.get("totalCommitContributions") or 0),
        "prs": int(contrib.get("totalPullRequestContributions") or 0),
        "issues": int(contrib.get("totalIssueContributions") or 0),
        "reviews": int(contrib.get("totalPullRequestReviewContributions") or 0),
        "public_repos": public_repos,
        "followers": int((user_meta.get("followers") or {}).get("totalCount") or 0),
        "total_contributions": int(cal.get("totalContributions") or 0),
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "recent_30": recent_30,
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
        "reviews": 0,
        "public_repos": len(repos),
        "followers": int(user.get("followers") or 0),
        "total_contributions": 0,
        "current_streak": 0,
        "longest_streak": 0,
        "recent_30": [],
        "languages": _top_languages(lang_sizes, {}),
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def sample_stats(username: str) -> dict[str, Any]:
    today = dt.date.today()
    counts = [
        2, 5, 0, 8, 4, 11, 3, 1, 6, 9,
        14, 7, 2, 0, 5, 12, 8, 6, 18, 9,
        4, 7, 10, 15, 6, 3, 8, 12, 5, 9,
    ]
    recent_30 = [
        {"date": (today - dt.timedelta(days=29 - i)).isoformat(), "contributionCount": c}
        for i, c in enumerate(counts)
    ]
    cur, lng = _compute_streaks(recent_30)
    return {
        "username": username,
        "display_name": "Riham Ahamed",
        "stars": 5,
        "commits": 52,
        "prs": 4,
        "issues": 2,
        "reviews": 1,
        "public_repos": 16,
        "followers": 26,
        "total_contributions": 1191,
        "current_streak": cur,
        "longest_streak": lng,
        "recent_30": recent_30,
        "languages": [
            {"name": "HTML", "percent": 42.5, "color": "#e34c26"},
            {"name": "CSS", "percent": 17.1, "color": "#563d7c"},
            {"name": "Jupyter Notebook", "percent": 14.4, "color": "#DA5B0B"},
            {"name": "PHP", "percent": 14.2, "color": "#4F5D95"},
            {"name": "JavaScript", "percent": 9.5, "color": "#f1e05a"},
            {"name": "Python", "percent": 2.3, "color": "#3572A5"},
        ],
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def _fmt_num(val: int) -> str:
    if val >= 1_000_000:
        return f"{val / 1_000_000:.1f}M"
    if val >= 10_000:
        return f"{val / 1_000:.1f}k"
    return f"{val:,}"


def render_hero_svg(stats: dict[str, Any], theme_name: str) -> str:
    """Animated cyber-editorial hero banner with live GitHub KPI ribbon."""
    t = THEMES[theme_name]
    w, h = 900, 232
    contribs = _fmt_num(stats["total_contributions"])
    repos = _fmt_num(stats["public_repos"])
    followers = _fmt_num(stats["followers"])
    stars = _fmt_num(stats["stars"])
    updated = html.escape(stats["updated_at"])

    # Subtle radial glow opacity tuned for light vs dark
    glow_op = "0.24" if theme_name == "dark" else "0.14"

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Riham Ahamed Hero Banner">
  <defs>
    <linearGradient id="hero-bg-{theme_name}" x1="0" y1="0" x2="{w}" y2="{h}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{t['bg']}"/>
      <stop offset="100%" stop-color="{t['bg2']}"/>
    </linearGradient>
    <linearGradient id="brand-grad-{theme_name}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t['accent']}"/>
      <stop offset="50%" stop-color="{t['accent2']}"/>
      <stop offset="100%" stop-color="{t['accent3']}"/>
    </linearGradient>
    <linearGradient id="scan-grad-{theme_name}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t['accent']}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{t['accent']}" stop-opacity="0.7"/>
      <stop offset="100%" stop-color="{t['accent3']}" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="glow1-{theme_name}" cx="15%" cy="15%" r="48%">
      <stop offset="0%" stop-color="{t['accent']}" stop-opacity="{glow_op}"/>
      <stop offset="100%" stop-color="{t['accent']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="glow2-{theme_name}" cx="88%" cy="85%" r="45%">
      <stop offset="0%" stop-color="{t['accent2']}" stop-opacity="{glow_op}"/>
      <stop offset="100%" stop-color="{t['accent2']}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="dots-{theme_name}" width="24" height="24" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="{t['grid']}" opacity="0.85"/>
    </pattern>
    <clipPath id="hero-clip-{theme_name}">
      <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14"/>
    </clipPath>
  </defs>

  <style>
    .eyebrow {{ font: 600 11px 'SFMono-Regular', Consolas, 'Liberation Mono', monospace; fill: {t['accent']}; letter-spacing: 0.14em; }}
    .name {{ font: 800 44px 'Segoe UI', -apple-system, BlinkMacSystemFont, Ubuntu, sans-serif; fill: {t['text']}; letter-spacing: -0.02em; }}
    .role {{ font: 500 16px 'Segoe UI', -apple-system, BlinkMacSystemFont, Ubuntu, sans-serif; fill: {t['text_sub']}; }}
    .mono {{ font: 600 11px 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; }}
    .pill-txt {{ font: 700 10.5px 'SFMono-Regular', Consolas, monospace; fill: {t['accent']}; letter-spacing: 0.08em; }}
    .kpi-v {{ font: 800 19px 'Segoe UI', Ubuntu, sans-serif; fill: {t['text']}; }}
    .kpi-l {{ font: 600 10px 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; letter-spacing: 0.08em; }}
    @keyframes pulse {{ 0%,100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    @keyframes scan {{ 0% {{ transform: translateX(-320px); }} 100% {{ transform: translateX(920px); }} }}
    .dot-pulse {{ animation: pulse 2s ease-in-out infinite; }}
    .scan-bar {{ animation: scan 6.5s ease-in-out infinite; }}
  </style>

  <g clip-path="url(#hero-clip-{theme_name})">
    <rect width="{w}" height="{h}" fill="url(#hero-bg-{theme_name})"/>
    <rect width="{w}" height="{h}" fill="url(#dots-{theme_name})"/>
    <rect width="{w}" height="{h}" fill="url(#glow1-{theme_name})"/>
    <rect width="{w}" height="{h}" fill="url(#glow2-{theme_name})"/>

    <!-- Top brand bar & animated scan beam -->
    <rect x="0" y="0" width="{w}" height="3" fill="url(#brand-grad-{theme_name})"/>
    <rect class="scan-bar" x="0" y="0" width="280" height="3" fill="url(#scan-grad-{theme_name})"/>

    <!-- Eyebrow + Availability Pill -->
    <text x="40" y="46" class="eyebrow">// MHRAHAMED · SRI LANKA</text>
    <g transform="translate(658, 28)">
      <rect width="202" height="26" rx="13" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1"/>
      <circle cx="16" cy="13" r="4" fill="{t['green']}" class="dot-pulse"/>
      <text x="29" y="16.5" class="pill-txt">OPEN TO COLLAB &amp; HIRE</text>
    </g>

    <!-- Main Name & Role -->
    <text x="40" y="102" class="name">Riham Ahamed</text>
    <rect x="40" y="114" width="68" height="4" rx="2" fill="url(#brand-grad-{theme_name})"/>
    <text x="40" y="142" class="role">Associate Software Developer  ·  AI &amp; Cybersecurity  ·  BIT @ University of Moratuwa</text>

    <!-- Bottom Live KPI Ribbon -->
    <line x1="40" y1="166" x2="860" y2="166" stroke="{t['border']}" stroke-width="1"/>

    <g transform="translate(40, 180)">
      <text x="0" y="14" class="kpi-v">{contribs}</text>
      <text x="0" y="30" class="kpi-l">CONTRIBUTIONS (1Y)</text>
    </g>
    <line x1="210" y1="178" x2="210" y2="212" stroke="{t['border']}" stroke-width="1"/>

    <g transform="translate(232, 180)">
      <text x="0" y="14" class="kpi-v">{repos}</text>
      <text x="0" y="30" class="kpi-l">ORIGINAL REPOS</text>
    </g>
    <line x1="392" y1="178" x2="392" y2="212" stroke="{t['border']}" stroke-width="1"/>

    <g transform="translate(414, 180)">
      <text x="0" y="14" class="kpi-v">{followers}</text>
      <text x="0" y="30" class="kpi-l">FOLLOWERS</text>
    </g>
    <line x1="560" y1="178" x2="560" y2="212" stroke="{t['border']}" stroke-width="1"/>

    <g transform="translate(582, 180)">
      <text x="0" y="14" class="kpi-v">{stars}</text>
      <text x="0" y="30" class="kpi-l">STARS EARNED</text>
    </g>

    <text x="860" y="202" class="mono" text-anchor="end">AUTO-SYNCED · {updated}</text>
  </g>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14" stroke="{t['border_hi']}" stroke-width="1"/>
</svg>
"""


def render_terminal_svg(stats: dict[str, Any], theme_name: str) -> str:
    """Animated developer terminal snapshot showcasing authentic profile & focus."""
    t = THEMES[theme_name]
    w, h = 900, 198
    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Riham Ahamed Terminal Card">
  <defs>
    <clipPath id="term-clip-{theme_name}">
      <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12"/>
    </clipPath>
  </defs>
  <style>
    .bar-t {{ font: 600 12px 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; }}
    .cmd   {{ font: 600 13px 'SFMono-Regular', Consolas, monospace; fill: {t['text']}; }}
    .pr    {{ font: 700 13px 'SFMono-Regular', Consolas, monospace; fill: {t['green']}; }}
    .out   {{ font: 400 12.5px 'SFMono-Regular', Consolas, monospace; fill: {t['text_sub']}; }}
    .key   {{ font: 600 12.5px 'SFMono-Regular', Consolas, monospace; fill: {t['accent']}; }}
    .val   {{ font: 400 12.5px 'SFMono-Regular', Consolas, monospace; fill: {t['accent3']}; }}
    .str   {{ font: 400 12.5px 'SFMono-Regular', Consolas, monospace; fill: {t['amber']}; }}
    @keyframes blink {{ 0%,49% {{ opacity: 1; }} 50%,100% {{ opacity: 0; }} }}
    .cursor {{ animation: blink 1.1s steps(1) infinite; }}
  </style>

  <g clip-path="url(#term-clip-{theme_name})">
    <rect width="{w}" height="{h}" fill="{t['card']}"/>
    <rect width="{w}" height="34" fill="{t['term_bar']}"/>
    <line x1="0" y1="34" x2="{w}" y2="34" stroke="{t['border']}" stroke-width="1"/>
    <circle cx="20" cy="17" r="5.5" fill="{t['red']}"/>
    <circle cx="38" cy="17" r="5.5" fill="{t['amber']}"/>
    <circle cx="56" cy="17" r="5.5" fill="{t['green']}"/>
    <text x="450" y="21" class="bar-t" text-anchor="middle">riham@mhrahamed — ~/profile — zsh</text>

    <text x="26" y="64" class="pr">❯</text>
    <text x="42" y="64" class="cmd">whoami --role</text>
    <text x="42" y="84" class="out">Associate Software Developer · Freelance Full-Stack Builder · BIT @ University of Moratuwa</text>

    <text x="26" y="114" class="pr">❯</text>
    <text x="42" y="114" class="cmd">cat focus.yml</text>
    <text x="42" y="134" class="key">building:</text><text x="122" y="134" class="val">[web_apps, flutter_mvps, admin_dashboards, ai_security_tools]</text>
    <text x="42" y="152" class="key">studying:</text><text x="122" y="152" class="str">"Cybersecurity &amp; AI @ Mars Tech  |  OSINT  |  ML / Deep Learning"</text>
    <text x="42" y="170" class="key">contact:</text><text x="122" y="170" class="val">mhr.ahamed.dev@gmail.com</text>

    <text x="26" y="190" class="pr">❯</text>
    <rect x="42" y="178" width="8" height="14" rx="1" fill="{t['accent']}" class="cursor"/>
  </g>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" stroke="{t['border_hi']}" stroke-width="1"/>
</svg>
"""


def render_stats_svg(stats: dict[str, Any], theme_name: str) -> str:
    """Executive KPI tiles + computed streak metrics."""
    t = THEMES[theme_name]
    w, h = 440, 250
    updated = html.escape(stats["updated_at"])

    tiles = [
        ("CONTRIBUTIONS (1Y)", _fmt_num(stats["total_contributions"]), t["accent"]),
        ("CURRENT STREAK", f"{stats['current_streak']}d", t["green"]),
        ("LONGEST STREAK", f"{stats['longest_streak']}d", t["accent2"]),
        ("TOTAL STARS", _fmt_num(stats["stars"]), t["amber"]),
    ]

    tile_svgs = []
    positions = [(24, 62), (226, 62), (24, 134), (226, 134)]
    for (lbl, val, accent), (x, y) in zip(tiles, positions):
        tile_svgs.append(
            f'<g transform="translate({x}, {y})">'
            f'<rect width="190" height="60" rx="8" fill="{t["tile_bg"]}" stroke="{t["border"]}"/>'
            f'<rect x="0" y="12" width="3" height="36" rx="1.5" fill="{accent}"/>'
            f'<text x="16" y="25" class="kpi-l">{html.escape(lbl)}</text>'
            f'<text x="16" y="48" class="kpi-v">{html.escape(val)}</text>'
            f"</g>"
        )

    footer_items = [
        ("COMMITS", _fmt_num(stats["commits"])),
        ("PRs", _fmt_num(stats["prs"])),
        ("ISSUES", _fmt_num(stats["issues"])),
        ("FOLLOWERS", _fmt_num(stats["followers"])),
    ]
    foot_svgs = []
    for idx, (lbl, val) in enumerate(footer_items):
        fx = 24 + idx * 100
        foot_svgs.append(
            f'<text x="{fx}" y="220" class="f-l">{html.escape(lbl)}</text>'
            f'<text x="{fx}" y="236" class="f-v">{html.escape(val)}</text>'
        )

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="GitHub Metrics Dashboard">
  <style>
    .title {{ font: 700 16px 'Segoe UI', Ubuntu, sans-serif; fill: {t['text']}; }}
    .meta  {{ font: 500 10.5px 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; }}
    .kpi-l {{ font: 600 9.5px 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; letter-spacing: 0.06em; }}
    .kpi-v {{ font: 800 22px 'Segoe UI', Ubuntu, sans-serif; fill: {t['text']}; }}
    .f-l   {{ font: 600 9px 'SFMono-Regular', Consolas, monospace; fill: {t['dim']}; letter-spacing: 0.06em; }}
    .f-v   {{ font: 700 13.5px 'Segoe UI', Ubuntu, sans-serif; fill: {t['text_sub']}; }}
  </style>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t['card']}" stroke="{t['border_hi']}"/>
  <circle cx="28" cy="30" r="4.5" fill="{t['accent']}"/>
  <text x="40" y="35" class="title">Engineering Telemetry</text>
  <text x="416" y="34" class="meta" text-anchor="end">{updated}</text>
  <line x1="24" y1="48" x2="416" y2="48" stroke="{t['border']}" stroke-width="1"/>
  {"".join(tile_svgs)}
  <line x1="24" y1="205" x2="416" y2="205" stroke="{t['border']}" stroke-width="1"/>
  {"".join(foot_svgs)}
</svg>
"""


def render_langs_svg(stats: dict[str, Any], theme_name: str) -> str:
    """Donut ring chart showing top repository languages."""
    t = THEMES[theme_name]
    langs: list[dict[str, Any]] = stats["languages"]
    w, h = 440, 250
    cx, cy, r = 104, 148, 56
    circumference = 2.0 * math.pi * r

    ring_segments = []
    if langs:
        total_pct = sum(float(l["percent"]) for l in langs) or 100.0
        offset = 0.0
        for lang in langs:
            pct = float(lang["percent"]) / total_pct
            dash = max(pct * circumference - 1.5, 1.0)
            color = html.escape(str(lang["color"]))
            ring_segments.append(
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" '
                f'stroke-width="16" stroke-dasharray="{dash:.2f} {circumference:.2f}" '
                f'stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 {cx} {cy})"/>'
            )
            offset += pct * circumference

    legend_items = []
    for idx, lang in enumerate(langs[:6]):
        y = 78 + idx * 26
        name = html.escape(str(lang["name"]))
        if len(name) > 18:
            name = name[:16] + ".."
        pct = f"{float(lang['percent']):.1f}%"
        color = html.escape(str(lang["color"]))
        legend_items.append(
            f'<g transform="translate(198, {y})">'
            f'<rect x="0" y="-8" width="10" height="10" rx="3" fill="{color}"/>'
            f'<text x="18" y="1" class="lang">{name}</text>'
            f'<text x="218" y="1" class="pct" text-anchor="end">{pct}</text>'
            f"</g>"
        )

    if not legend_items:
        legend_items.append(
            f'<text x="198" y="148" class="meta">No public language data yet.</text>'
        )

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Top Languages Donut Chart">
  <style>
    .title  {{ font: 700 16px 'Segoe UI', Ubuntu, sans-serif; fill: {t['text']}; }}
    .meta   {{ font: 500 10.5px 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; }}
    .lang   {{ font: 600 12.5px 'Segoe UI', Ubuntu, sans-serif; fill: {t['text_sub']}; }}
    .pct    {{ font: 700 12px 'SFMono-Regular', Consolas, monospace; fill: {t['text']}; }}
    .ctr-v  {{ font: 800 22px 'Segoe UI', Ubuntu, sans-serif; fill: {t['text']}; }}
    .ctr-l  {{ font: 600 9px 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; letter-spacing: 0.08em; }}
  </style>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t['card']}" stroke="{t['border_hi']}"/>
  <circle cx="28" cy="30" r="4.5" fill="{t['accent3']}"/>
  <text x="40" y="35" class="title">Language Telemetry</text>
  <text x="416" y="34" class="meta" text-anchor="end">BY BYTES</text>
  <line x1="24" y1="48" x2="416" y2="48" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t['track']}" stroke-width="16"/>
  {"".join(ring_segments)}
  <text x="{cx}" y="{cy + 4}" class="ctr-v" text-anchor="middle">{_fmt_num(stats['public_repos'])}</text>
  <text x="{cx}" y="{cy + 20}" class="ctr-l" text-anchor="middle">REPOS</text>
  {"".join(legend_items)}
</svg>
"""


def _smooth_path(pts: list[tuple[float, float]]) -> str:
    """Create a smooth Catmull-Rom-like cubic Bezier SVG path through points."""
    if not pts:
        return ""
    if len(pts) == 1:
        return f"M {pts[0][0]:.2f} {pts[0][1]:.2f}"
    parts = [f"M {pts[0][0]:.2f} {pts[0][1]:.2f}"]
    for i in range(len(pts) - 1):
        p0 = pts[max(i - 1, 0)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        c1x = p1[0] + (p2[0] - p0[0]) / 6.0
        c1y = p1[1] + (p2[1] - p0[1]) / 6.0
        c2x = p2[0] - (p3[0] - p1[0]) / 6.0
        c2y = p2[1] - (p3[1] - p1[1]) / 6.0
        parts.append(
            f"C {c1x:.2f} {c1y:.2f}, {c2x:.2f} {c2y:.2f}, {p2[0]:.2f} {p2[1]:.2f}"
        )
    return " ".join(parts)


def render_activity_svg(stats: dict[str, Any], theme_name: str) -> str:
    """Self-hosted 30-day contribution velocity spline area chart."""
    t = THEMES[theme_name]
    w, h = 900, 224
    pad_l, pad_r, pad_t, pad_b = 52, 28, 62, 38
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    days: list[dict[str, Any]] = stats.get("recent_30") or []
    counts = [int(d.get("contributionCount") or 0) for d in days]
    total_30 = sum(counts)
    max_val = max(counts) if counts else 1
    y_max = max(max_val, 4)
    # Round y_max up to a neat multiple of 2 or 5
    if y_max > 10:
        y_max = int(math.ceil(y_max / 5.0) * 5)
    else:
        y_max = int(math.ceil(y_max / 2.0) * 2)

    grid_lines = []
    for step in range(4):
        frac = step / 3.0
        gy = pad_t + plot_h * (1.0 - frac)
        val_lbl = int(round(y_max * frac))
        grid_lines.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="{t["grid"]}" stroke-dasharray="3 4"/>'
            f'<text x="{pad_l - 10}" y="{gy + 3.5:.1f}" class="axis" text-anchor="end">{val_lbl}</text>'
        )

    pts: list[tuple[float, float]] = []
    if counts:
        n = max(len(counts) - 1, 1)
        for i, c in enumerate(counts):
            x = pad_l + (i / n) * plot_w
            # Clamp slightly inside plot height for curve overshoot safety
            y = pad_t + plot_h * (1.0 - (c / y_max))
            pts.append((x, y))

    line_path = _smooth_path(pts)
    area_path = ""
    peak_marker = ""
    if pts:
        base_y = pad_t + plot_h
        area_path = f"{line_path} L {pts[-1][0]:.2f} {base_y:.2f} L {pts[0][0]:.2f} {base_y:.2f} Z"
        peak_idx = counts.index(max(counts))
        px, py = pts[peak_idx]
        pdate = days[peak_idx].get("date", "")[5:]
        pval = counts[peak_idx]
        if pval > 0:
            lbl_anchor = "middle"
            if peak_idx < 3:
                lbl_anchor = "start"
            elif peak_idx > len(counts) - 4:
                lbl_anchor = "end"
            peak_marker = (
                f'<circle cx="{px:.2f}" cy="{py:.2f}" r="6" fill="{t["accent"]}" opacity="0.25"/>'
                f'<circle cx="{px:.2f}" cy="{py:.2f}" r="3.5" fill="{t["card"]}" stroke="{t["accent"]}" stroke-width="2"/>'
                f'<text x="{px:.2f}" y="{max(py - 11, pad_t - 4):.2f}" class="peak" text-anchor="{lbl_anchor}">Peak: {pval} ({html.escape(pdate)})</text>'
            )

    x_labels = []
    if days:
        idxs = sorted({0, len(days) // 4, len(days) // 2, (3 * len(days)) // 4, len(days) - 1})
        n = max(len(days) - 1, 1)
        for i in idxs:
            lx = pad_l + (i / n) * plot_w
            anchor = "start" if i == 0 else ("end" if i == len(days) - 1 else "middle")
            lbl = html.escape(days[i].get("date", "")[5:])
            x_labels.append(f'<text x="{lx:.1f}" y="{h - 14}" class="axis" text-anchor="{anchor}">{lbl}</text>')

    no_data = ""
    if not days:
        no_data = f'<text x="{w / 2:.0f}" y="{pad_t + plot_h / 2:.0f}" class="meta" text-anchor="middle">Connect GITHUB_TOKEN inside Actions to populate 30-day velocity.</text>'

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="30-Day Contribution Velocity Chart">
  <defs>
    <linearGradient id="area-grad-{theme_name}" x1="0" y1="{pad_t}" x2="0" y2="{pad_t + plot_h}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{t['accent']}" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="{t['accent']}" stop-opacity="0.01"/>
    </linearGradient>
    <linearGradient id="line-grad-{theme_name}" x1="{pad_l}" y1="0" x2="{w - pad_r}" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{t['accent2']}"/>
      <stop offset="50%" stop-color="{t['accent']}"/>
      <stop offset="100%" stop-color="{t['accent3']}"/>
    </linearGradient>
    <clipPath id="plot-clip-{theme_name}">
      <rect x="{pad_l - 4}" y="{pad_t - 6}" width="{plot_w + 8}" height="{plot_h + 10}"/>
    </clipPath>
  </defs>
  <style>
    .title {{ font: 700 16px 'Segoe UI', Ubuntu, sans-serif; fill: {t['text']}; }}
    .meta  {{ font: 500 11px 'SFMono-Regular', Consolas, monospace; fill: {t['muted']}; }}
    .badge {{ font: 700 11px 'SFMono-Regular', Consolas, monospace; fill: {t['accent']}; }}
    .axis  {{ font: 500 10px 'SFMono-Regular', Consolas, monospace; fill: {t['dim']}; }}
    .peak  {{ font: 700 10.5px 'SFMono-Regular', Consolas, monospace; fill: {t['accent']}; }}
  </style>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t['card']}" stroke="{t['border_hi']}"/>
  <circle cx="28" cy="28" r="4.5" fill="{t['accent2']}"/>
  <text x="40" y="33" class="title">30-Day Contribution Velocity</text>
  <rect x="720" y="16" width="152" height="24" rx="12" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1"/>
  <text x="796" y="32" class="badge" text-anchor="middle">{_fmt_num(total_30)} CONTRIBS / 30D</text>
  {"".join(grid_lines)}
  <g clip-path="url(#plot-clip-{theme_name})">
    {f'<path d="{area_path}" fill="url(#area-grad-{theme_name})"/>' if area_path else ''}
    {f'<path d="{line_path}" fill="none" stroke="url(#line-grad-{theme_name})" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>' if line_path else ''}
  </g>
  {peak_marker}
  {"".join(x_labels)}
  {no_data}
</svg>
"""


def render_divider_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 900, 14
    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="presentation">
  <defs>
    <linearGradient id="div-g-{theme_name}" x1="0" y1="0" x2="{w}" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{t['accent']}" stop-opacity="0"/>
      <stop offset="25%" stop-color="{t['accent']}" stop-opacity="0.65"/>
      <stop offset="50%" stop-color="{t['accent2']}" stop-opacity="0.85"/>
      <stop offset="75%" stop-color="{t['accent3']}" stop-opacity="0.65"/>
      <stop offset="100%" stop-color="{t['accent3']}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <rect x="0" y="6" width="{w}" height="1.5" rx="0.75" fill="url(#div-g-{theme_name})"/>
  <rect x="434" y="4.5" width="32" height="4.5" rx="2.25" fill="url(#div-g-{theme_name})"/>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate bespoke light/dark GitHub profile SVG system.")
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

    # Shields.io dynamic endpoint JSONs (auto-updated real metrics, no hardcoding)
    badge_payloads = {
        "badge-streak.json": {
            "schemaVersion": 1,
            "label": "Current Streak",
            "message": f"{stats['current_streak']} Days Active",
            "color": "22c55e",
        },
        "badge-contribs.json": {
            "schemaVersion": 1,
            "label": "Contributions",
            "message": f"{_fmt_num(stats['total_contributions'])} (1Y)",
            "color": "0284c7",
        },
        "badge-repos.json": {
            "schemaVersion": 1,
            "label": "Public Repos",
            "message": f"{_fmt_num(stats['public_repos'])} Original",
            "color": "7c3aed",
        },
    }
    for fname, data in badge_payloads.items():
        (out_dir / fname).write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"[ok] Wrote {out_dir / fname}")

    for theme in ("dark", "light"):
        outputs = {
            f"hero-{theme}.svg": render_hero_svg(stats, theme),
            f"terminal-{theme}.svg": render_terminal_svg(stats, theme),
            f"stats-{theme}.svg": render_stats_svg(stats, theme),
            f"langs-{theme}.svg": render_langs_svg(stats, theme),
            f"activity-{theme}.svg": render_activity_svg(stats, theme),
            f"divider-{theme}.svg": render_divider_svg(theme),
        }
        for fname, content in outputs.items():
            (out_dir / fname).write_text(content, encoding="utf-8")
            print(f"[ok] Wrote {out_dir / fname}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
