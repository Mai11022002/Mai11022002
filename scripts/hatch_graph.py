"""Draw the GitHub contribution graph as a field of eggs that hatch baby parrots.

Every day of the last year is one egg. Days with no contributions stay as small dots.
The more contributions a day has, the brighter its egg and the faster it hatches:
the busiest day hatches about every 1.5 seconds, a one-contribution day about every 8.

Usage:  GITHUB_TOKEN=... python scripts/hatch_graph.py <github-login> <output-folder>
Writes eggs-dark.svg and eggs-light.svg. Uses only the Python standard library.
"""
import json
import math
import os
import sys
import urllib.request
from datetime import date

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}
"""

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

THEMES = {
    "dark": {
        "empty": "#163a2c", "shell": ["", "#2d6a4f", "#40916c", "#74c69d", "#d8f3dc"],
        "speck": "#ffd166", "text": "#b7e4c7", "muted": "#6fa88c", "chick": "#e63946", "face": "#fdf6ec",
    },
    "light": {
        "empty": "#e4efe7", "shell": ["", "#b7e4c7", "#74c69d", "#40916c", "#1b4332"],
        "speck": "#e0a800", "text": "#1b4332", "muted": "#52796f", "chick": "#d62839", "face": "#fffaf0",
    },
}

CELL = 20          # distance between eggs
LEFT, TOP = 40, 58  # room for day and month labels
FAST, SLOW = 1.5, 8.0


def fetch_calendar(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "hatch-graph"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if "errors" in data:
        raise SystemExit(f"GitHub API error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def hatch_seconds(count, busiest):
    """More contributions means a shorter hatch cycle (log scale, so one huge day doesn't flatten the rest)."""
    if busiest <= 1:
        return FAST
    share = math.log1p(count) / math.log1p(busiest)
    return round(SLOW - (SLOW - FAST) * share, 2)


def egg(x, y, level, seconds, delay, t):
    shell = t["shell"][level]
    timing = f"animation-duration:{seconds}s;animation-delay:-{delay}s"
    return (
        f'<g transform="translate({x},{y})">'
        f'<g class="w" style="{timing}">'
        # baby parrot, hidden inside the egg until the top pops off
        f'<g class="c" style="{timing}"><circle cy="-3" r="4.6" fill="{t["chick"]}"/>'
        f'<circle cx="1.6" cy="-3.6" r="1.1" fill="#111"/><path d="M3.6 -3 l3 1 -3 1.4 z" fill="{t["face"]}"/></g>'
        # bottom of the shell
        f'<path d="M-6.2 0 L-4 -1.4 -2 0.4 0 -1.4 2 0.4 4 -1.4 6.2 0 C6.4 4.6 3.6 7.8 0 7.8 C-3.6 7.8 -6.4 4.6 -6.2 0 Z" fill="{shell}"/>'
        # top of the shell, which pops off
        f'<path class="l" style="{timing}" d="M0 -9.6 C4 -9.6 6.2 -4 6.2 0 L4 -1.4 2 0.4 0 -1.4 -2 0.4 -4 -1.4 -6.2 0 C-6.2 -4 -4 -9.6 0 -9.6 Z" fill="{shell}"/>'
        f'<circle cx="-2" cy="-4.6" r="1" fill="{t["speck"]}" opacity=".8"/>'
        "</g></g>"
    )


def build_svg(calendar, theme_name):
    t = THEMES[theme_name]
    weeks = calendar["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    busiest = max((d["contributionCount"] for d in days), default=0)
    width = LEFT + len(weeks) * CELL + 20
    height = TOP + 7 * CELL + 46

    cells, months, last_month = [], [], None
    for wi, week in enumerate(weeks):
        for d in week["contributionDays"]:
            day = date.fromisoformat(d["date"])
            row = (day.weekday() + 1) % 7          # GitHub rows start on Sunday
            x, y = LEFT + wi * CELL + CELL / 2, TOP + row * CELL + CELL / 2
            level, count = LEVELS[d["contributionLevel"]], d["contributionCount"]
            if count == 0:
                cells.append(f'<circle cx="{x}" cy="{y}" r="3" fill="{t["empty"]}"/>')
            else:
                seconds = hatch_seconds(count, busiest)
                delay = round((wi * 7 + row) * 0.37 % seconds, 2)  # spread the hatches out
                cells.append(egg(x, y, level, seconds, delay, t))
            if day.day <= 7 and row == 0 and day.month != last_month:
                months.append(f'<text x="{LEFT + wi * CELL}" y="{TOP - 10}" class="m">{day.strftime("%b")}</text>')
                last_month = day.month

    day_labels = "".join(
        f'<text x="{LEFT - 8}" y="{TOP + r * CELL + CELL / 2 + 4}" class="m" text-anchor="end">{n}</text>'
        for r, n in ((1, "Mon"), (3, "Wed"), (5, "Fri"))
    )
    total = calendar["totalContributions"]
    legend_y = TOP + 7 * CELL + 30
    legend = (
        f'<text x="{LEFT}" y="{legend_y}" class="m">{total} contributions in the last year · '
        f"busier days hatch faster (busiest: {busiest} in a day, hatching every {FAST}s)</text>"
    )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Contribution graph drawn as eggs: {total} contributions in the last year; busier days hatch baby parrots faster">
<style>
  text {{ font-family: "Segoe UI", -apple-system, "Helvetica Neue", Arial, sans-serif; }}
  .t {{ font-size: 15px; font-weight: 600; fill: {t["text"]}; }}
  .m {{ font-size: 11px; fill: {t["muted"]}; }}
  .w, .l, .c {{ animation-iteration-count: infinite; animation-timing-function: ease-in-out; transform-box: fill-box; }}
  .w {{ animation-name: wobble; transform-origin: 50% 100%; }}
  .l {{ animation-name: lid; transform-origin: 50% 100%; }}
  .c {{ animation-name: rise; }}
  @keyframes wobble {{ 0%,18%,34%,100% {{ transform: rotate(0); }} 22% {{ transform: rotate(-10deg); }} 26% {{ transform: rotate(10deg); }} 30% {{ transform: rotate(-6deg); }} }}
  @keyframes lid {{ 0%,36% {{ transform: translate(0,0) rotate(0); opacity: 1; }} 46% {{ transform: translate(-4px,-9px) rotate(-40deg); opacity: 1; }} 58%,86% {{ transform: translate(-7px,-2px) rotate(-100deg); opacity: 0; }} 92%,100% {{ transform: translate(0,0) rotate(0); opacity: 1; }} }}
  @keyframes rise {{ 0%,38% {{ transform: translateY(7px); }} 48% {{ transform: translateY(-2px); }} 54%,84% {{ transform: translateY(0); }} 92%,100% {{ transform: translateY(7px); }} }}
</style>
<text x="{LEFT}" y="22" class="t">🥚 My contribution graph, hatching</text>
{"".join(months)}{day_labels}
{"".join(cells)}
{legend}
</svg>
'''


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: python scripts/hatch_graph.py <github-login> <output-folder>")
    login, out_dir = sys.argv[1], sys.argv[2]
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN so the script can read your contribution calendar.")
    calendar = fetch_calendar(login, token)
    os.makedirs(out_dir, exist_ok=True)
    for theme in THEMES:
        path = os.path.join(out_dir, f"eggs-{theme}.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(build_svg(calendar, theme))
        print("wrote", path)


if __name__ == "__main__":
    main()
