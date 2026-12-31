#!/usr/bin/env python3
"""Draw yearly GitHub contribution skylines as SVG files."""

from __future__ import annotations

import json
import math
import os
import subprocess
import urllib.request
from datetime import date
from pathlib import Path

LOGIN = os.environ.get("SKYLINE_LOGIN", "MohamedAbuSamra")
START_YEAR = int(os.environ.get("SKYLINE_START_YEAR", "2018"))
OUTPUT_DIR = Path(os.environ.get("SKYLINE_OUTPUT", "."))

# Warm rose / dusk palette. Stronger contrast than the old neon city.
THEME = {
    "skyTop": "#1a1016",
    "skyBottom": "#2a1822",
    "star": "#f3d5c8",
    "buildingA": "#3a2430",
    "buildingB": "#452a38",
    "roof": "#f0b7a4",
    "street": "#e39a86",
    "label": "#d7b3aa",
    "title": "#fff4ee",
    "muted": "#c9a39a",
    "windows": ["#5a3a46", "#c46b7a", "#e8897a", "#f0b48a", "#ffe3b0"],
}

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
LEVELS = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def githubToken() -> str:
    for key in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    token = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    if not token:
        raise SystemExit("No GitHub token found.")
    return token


def fetchYear(token: str, year: int) -> dict:
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { contributionCount contributionLevel date } }
          }
        }
      }
    }
    """
    payload = json.dumps(
        {
            "query": query,
            "variables": {
                "login": LOGIN,
                "from": f"{year}-01-01T00:00:00Z",
                "to": f"{year}-12-31T23:59:59Z",
            },
        }
    ).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request) as response:
        body = json.loads(response.read().decode())
    if body.get("errors"):
        raise SystemExit(body["errors"][0]["message"])
    user = body["data"]["user"]
    if user is None:
        raise SystemExit(f"GitHub user {LOGIN} was not found.")
    return user["contributionsCollection"]["contributionCalendar"]


def weekTotal(week: dict) -> int:
    return sum(day["contributionCount"] for day in week["contributionDays"])


def buildingHeight(total: int, peak: int, maxHeight: int) -> int:
    if total <= 0 or peak <= 0:
        return 2
    scaled = math.log1p(total) / math.log1p(peak)
    return max(3, round(2 + scaled * (maxHeight - 2)))


def starField(width: int, height: int) -> str:
    marks = []
    seed = 17
    for _ in range(28):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = 12 + seed % (width - 24)
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = 10 + seed % max(18, height // 3)
        radius = 0.7 if seed % 3 else 1.2
        marks.append(
            f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{THEME["star"]}" opacity="0.7"/>'
        )
    return "\n".join(marks)


def renderYear(year: int, calendar: dict) -> str:
    weeks = calendar["weeks"]
    peak = max((weekTotal(week) for week in weeks), default=1)
    padX = 18
    padTop = 42
    streetY = 168
    maxBuilding = 108
    weekWidth = 14
    gap = 3
    width = padX * 2 + len(weeks) * (weekWidth + gap)
    height = 198

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{LOGIN} contributions in {year}">',
        "<defs>",
        f'<linearGradient id="sky{year}" x1="0" y1="0" x2="0" y2="1">',
        f'<stop offset="0%" stop-color="{THEME["skyTop"]}"/>',
        f'<stop offset="100%" stop-color="{THEME["skyBottom"]}"/>',
        "</linearGradient>",
        "</defs>",
        f'<rect width="{width}" height="{height}" rx="12" fill="url(#sky{year})"/>',
        starField(width, height),
        f'<text x="{padX}" y="26" fill="{THEME["title"]}" font-family="ui-sans-serif, system-ui, sans-serif" font-size="16" font-weight="700">{year}</text>',
        f'<text x="{width - padX}" y="26" fill="{THEME["muted"]}" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12" text-anchor="end">{calendar["totalContributions"]:,} contributions</text>',
    ]

    monthDrawn = set()
    for index, week in enumerate(weeks):
        days = week["contributionDays"]
        total = weekTotal(week)
        buildingH = buildingHeight(total, peak, maxBuilding)
        x = padX + index * (weekWidth + gap)
        y = streetY - buildingH
        shade = THEME["buildingA"] if index % 2 == 0 else THEME["buildingB"]
        parts.append(
            f'<rect x="{x}" y="{y}" width="{weekWidth}" height="{buildingH}" rx="1.5" fill="{shade}"/>'
        )
        parts.append(
            f'<rect x="{x}" y="{y}" width="{weekWidth}" height="2.2" fill="{THEME["roof"]}"/>'
        )

        windowSlots = min(7, max(0, (buildingH - 8) // 8))
        for dayIndex, day in enumerate(days[:windowSlots]):
            level = LEVELS.get(day["contributionLevel"], 0)
            wx = x + 3
            wy = streetY - 8 - dayIndex * 8
            if wy < y + 4:
                continue
            parts.append(
                f'<rect x="{wx}" y="{wy}" width="8" height="5" rx="1" fill="{THEME["windows"][level]}"/>'
            )

        firstDate = days[0]["date"] if days else None
        if firstDate:
            month = date.fromisoformat(firstDate).month
            if month not in monthDrawn and date.fromisoformat(firstDate).day <= 7:
                monthDrawn.add(month)
                parts.append(
                    f'<text x="{x}" y="{streetY + 16}" fill="{THEME["label"]}" font-family="ui-sans-serif, system-ui, sans-serif" font-size="9">{MONTHS[month - 1]}</text>'
                )

    parts.append(
        f'<rect x="{padX - 4}" y="{streetY}" width="{width - padX * 2 + 8}" height="3" rx="1.5" fill="{THEME["street"]}"/>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def renderYearLine(yearCalendars: list[tuple[int, dict]], width: int) -> str:
    padX = 28
    chartTop = 46
    chartBottom = 108
    height = 136
    peak = max((calendar["totalContributions"] for _year, calendar in yearCalendars), default=1)
    lifetimeTotal = sum(calendar["totalContributions"] for _year, calendar in yearCalendars)
    firstYear = yearCalendars[0][0]
    lastYear = yearCalendars[-1][0]
    span = max(len(yearCalendars) - 1, 1)
    points = []
    for index, (year, calendar) in enumerate(yearCalendars):
        x = padX + index * (width - padX * 2) / span
        ratio = calendar["totalContributions"] / peak if peak else 0
        y = chartBottom - ratio * (chartBottom - chartTop)
        points.append((year, calendar["totalContributions"], x, y))

    polyline = " ".join(f"{x:.1f},{y:.1f}" for _year, _total, x, y in points)
    parts = [
        f'<g transform="translate(0 0)">',
        "<defs>",
        '<linearGradient id="skyYears" x1="0" y1="0" x2="0" y2="1">',
        f'<stop offset="0%" stop-color="{THEME["skyTop"]}"/>',
        f'<stop offset="100%" stop-color="{THEME["skyBottom"]}"/>',
        "</linearGradient>",
        "</defs>",
        f'<rect width="{width}" height="{height}" rx="12" fill="url(#skyYears)"/>',
        starField(width, height),
        f'<text x="18" y="20" fill="{THEME["title"]}" font-family="ui-sans-serif, system-ui, sans-serif" font-size="13" font-weight="700">{firstYear} – {lastYear}</text>',
        f'<text x="{width - 18}" y="20" fill="{THEME["muted"]}" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12" text-anchor="end">{lifetimeTotal:,} contributions over the years</text>',
        f'<polyline points="{polyline}" fill="none" stroke="{THEME["roof"]}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>',
    ]
    for year, total, x, y in points:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{THEME["street"]}"/>')
        parts.append(
            f'<text x="{x:.1f}" y="{y - 8:.1f}" fill="{THEME["title"]}" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10" text-anchor="middle">{total:,}</text>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{height - 10}" fill="{THEME["label"]}" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10" text-anchor="middle">{year}</text>'
        )
    parts.append("</g>")
    return "\n".join(parts)


def renderProfile(yearCalendars: list[tuple[int, dict]]) -> str:
    latestYear, latestCalendar = yearCalendars[-1]
    yearSvg = renderYear(latestYear, latestCalendar)
    width = int(yearSvg.split('width="', 1)[1].split('"', 1)[0])
    yearHeight = 198
    gap = 10
    lineHeight = 136
    height = yearHeight + gap + lineHeight
    yearInner = yearSvg.split(">", 1)[1].rsplit("</svg>", 1)[0]
    firstYear = yearCalendars[0][0]
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{LOGIN} contributions in {latestYear}, and yearly totals from {firstYear} to today">',
            yearInner,
            f'<g transform="translate(0 {yearHeight + gap})">{renderYearLine(yearCalendars, width)}</g>',
            "</svg>",
        ]
    )


def main() -> None:
    token = githubToken()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    currentYear = date.today().year
    yearCalendars: list[tuple[int, dict]] = []
    for year in range(START_YEAR, currentYear + 1):
        calendar = fetchYear(token, year)
        svg = renderYear(year, calendar)
        path = OUTPUT_DIR / f"skyline-{year}.svg"
        path.write_text(svg, encoding="utf-8")
        yearCalendars.append((year, calendar))
        print(f"wrote {path} ({calendar['totalContributions']} contributions)")
    profileSvg = renderProfile(yearCalendars)
    for name in ("skyline.svg", "skyline-year.svg"):
        path = OUTPUT_DIR / name
        path.write_text(profileSvg, encoding="utf-8")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
