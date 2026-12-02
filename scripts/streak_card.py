"""Draw a jungle-themed contribution streak card, refreshed by the GitHub Action every hour.

It replaces a third-party streak image that GitHub cached for up to a day. This one is built
from the same GitHub data as the egg graph and is served with a short cache, so it stays current.

The current streak follows GitHub's usual rule: a day with no contributions *today* doesn't break
the streak yet (the day isn't over), but the card warns that the streak is at risk.

Usage:  GITHUB_TOKEN=... python scripts/streak_card.py <github-login> <output-folder>
Writes streak-dark.svg and streak-light.svg. Uses only the Python standard library.
"""
import json
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

CREATED_QUERY = "query($login: String!) { user(login: $login) { createdAt } }"
RANGE_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""

THEMES = {
    "dark": {
        "bg": "#0b2e22", "stroke": "#2a9d8f", "text": "#f1faee", "label": "#b7e4c7", "muted": "#8fbfa8",
        "ring": "#e63946", "accent": "#ffd166", "shell": "#fdf6ec", "divider": "#1f5a44",
        "ok": "#74c69d", "warn": "#ffd166", "bad": "#ff8fa3", "chip": "#14392b",
    },
    "light": {
        "bg": "#f3faf5", "stroke": "#74c69d", "text": "#1b4332", "label": "#2d6a4f", "muted": "#52796f",
        "ring": "#d62839", "accent": "#b7791f", "shell": "#fffaf0", "divider": "#cde8d6",
        "ok": "#2d6a4f", "warn": "#9a6700", "bad": "#b42318", "chip": "#e4f3ea",
    },
}

WIDTH, HEIGHT = 1120, 262


def graphql(query, variables, token):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "streak-card"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if "errors" in data:
        raise SystemExit(f"GitHub API error: {data['errors']}")
    return data["data"]


def fetch_all_days(login, token):
    """Every day since the account was created. GitHub allows at most one year per request."""
    created = graphql(CREATED_QUERY, {"login": login}, token)["user"]["createdAt"]
    start = datetime.fromisoformat(created.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    counts = {}
    while start < now:
        end = min(start + timedelta(days=365), now)
        cal = graphql(RANGE_QUERY, {"login": login, "from": start.isoformat(), "to": end.isoformat()}, token)
        for week in cal["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                counts[date.fromisoformat(d["date"])] = d["contributionCount"]
        start = end
    return sorted(counts.items())


def compute_stats(days):
    """Total, current streak (with today's grace rule), longest streak, and today's status."""
    total = sum(c for _, c in days)
    first = days[0][0]

    longest = (0, None, None)
    run, run_start = 0, None
    for d, c in days:
        if c > 0:
            run_start = d if run == 0 else run_start
            run += 1
            if run > longest[0]:
                longest = (run, run_start, d)
        else:
            run = 0

    today, today_count = days[-1]
    i = len(days) - 1
    if today_count == 0:
        i -= 1                      # today isn't over yet: start counting from yesterday
    current, cur_end = 0, None
    while i >= 0 and days[i][1] > 0:
        cur_end = cur_end or days[i][0]
        current += 1
        i -= 1
    cur_start = days[i + 1][0] if current else None

    if today_count > 0:
        status = "active"
    elif current > 0:
        status = "at_risk"
    else:
        status = "none"
    return {
        "total": total, "first": first, "today_count": today_count, "status": status,
        "current": current, "cur_start": cur_start, "cur_end": cur_end,
        "longest": longest[0], "long_start": longest[1], "long_end": longest[2],
    }


def fmt(d, with_year=False):
    text = f"{d.strftime('%b')} {d.day}"
    return f"{text}, {d.year}" if with_year else text


def date_range(start, end):
    if not start:
        return "No streak yet"
    if start == end:
        return fmt(start, start.year != date.today().year)
    same_year = start.year == end.year == date.today().year
    return f"{fmt(start, not same_year)} – {fmt(end, not same_year)}"


def updated_label():
    """The time the card was drawn, in Ottawa time if the time-zone database is available."""
    now = datetime.now(timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        local, zone = now.astimezone(ZoneInfo("America/Toronto")), "ET"
    except Exception:
        local, zone = now, "UTC"
    hour = local.strftime("%I").lstrip("0")
    return f"Updated {fmt(local.date())} · {hour}:{local.strftime('%M %p')} {zone} · refreshes hourly"


def build_svg(s, theme_name):
    t = THEMES[theme_name]
    cx, cy = WIDTH / 2, 88

    status = {
        "active": (t["ok"], "🐣 Hatched today: streak is safe"),
        "at_risk": (t["warn"], "🥚 No contributions yet today: commit to keep the streak"),
        "none": (t["bad"], "Streak ended: start a new one today"),
    }[s["status"]]
    chip_w = 22 + len(status[1]) * 7.4
    wobble = "wobble" if s["status"] == "at_risk" else ""

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" role="img" aria-label="Contribution streak: {s["current"]} day current streak, {s["longest"]} day longest streak, {s["total"]} total contributions">
<style>
  text {{ font-family: "Segoe UI", -apple-system, "Helvetica Neue", Arial, sans-serif; }}
  .big {{ font-size: 40px; font-weight: 700; fill: {t["text"]}; }}
  .lbl {{ font-size: 16px; fill: {t["label"]}; }}
  .sub {{ font-size: 13px; fill: {t["muted"]}; }}
  .ring {{ stroke-dasharray: 360; stroke-dashoffset: 360; animation: draw 1.4s ease-out .2s forwards; }}
  @keyframes draw {{ to {{ stroke-dashoffset: 0; }} }}
  .wobble {{ transform-box: fill-box; transform-origin: 50% 100%; animation: wobble 2.4s ease-in-out infinite; }}
  @keyframes wobble {{ 0%,60%,100% {{ transform: rotate(0); }} 70% {{ transform: rotate(-6deg); }} 80% {{ transform: rotate(6deg); }} 90% {{ transform: rotate(-3deg); }} }}
</style>
<rect x=".5" y=".5" width="{WIDTH - 1}" height="{HEIGHT - 1}" rx="14" fill="{t["bg"]}" stroke="{t["stroke"]}" stroke-opacity=".6"/>
<line x1="{WIDTH / 3}" y1="34" x2="{WIDTH / 3}" y2="190" stroke="{t["divider"]}"/>
<line x1="{2 * WIDTH / 3}" y1="34" x2="{2 * WIDTH / 3}" y2="190" stroke="{t["divider"]}"/>

<g text-anchor="middle">
  <text x="{WIDTH / 6}" y="96" class="big">{s["total"]:,}</text>
  <text x="{WIDTH / 6}" y="126" class="lbl">Total contributions</text>
  <text x="{WIDTH / 6}" y="150" class="sub">{fmt(s["first"], True)} – Present</text>

  <g class="{wobble}">
    <path d="M{cx} {cy - 52} C {cx + 40} {cy - 52}, {cx + 50} {cy - 4}, {cx + 48} {cy + 12} C {cx + 45} {cy + 40}, {cx + 26} {cy + 52}, {cx} {cy + 52} C {cx - 26} {cy + 52}, {cx - 45} {cy + 40}, {cx - 48} {cy + 12} C {cx - 50} {cy - 4}, {cx - 40} {cy - 52}, {cx} {cy - 52} Z" fill="{t["shell"]}" fill-opacity=".06"/>
    <path class="ring" d="M{cx} {cy - 52} C {cx + 40} {cy - 52}, {cx + 50} {cy - 4}, {cx + 48} {cy + 12} C {cx + 45} {cy + 40}, {cx + 26} {cy + 52}, {cx} {cy + 52} C {cx - 26} {cy + 52}, {cx - 45} {cy + 40}, {cx - 48} {cy + 12} C {cx - 50} {cy - 4}, {cx - 40} {cy - 52}, {cx} {cy - 52} Z" fill="none" stroke="{t["ring"]}" stroke-width="5" stroke-linecap="round"/>
    <text x="{cx}" y="{cy + 14}" class="big">{s["current"]}</text>
  </g>
  <text x="{cx}" y="{cy + 80}" class="lbl" style="font-weight:700;fill:{t["accent"]}">Current streak</text>
  <text x="{cx}" y="{cy + 102}" class="sub">{date_range(s["cur_start"], s["cur_end"])}</text>

  <text x="{5 * WIDTH / 6}" y="96" class="big">{s["longest"]}</text>
  <text x="{5 * WIDTH / 6}" y="126" class="lbl">Longest streak</text>
  <text x="{5 * WIDTH / 6}" y="150" class="sub">{date_range(s["long_start"], s["long_end"])}</text>
</g>

<rect x="{cx - chip_w / 2}" y="{HEIGHT - 58}" width="{chip_w}" height="26" rx="13" fill="{t["chip"]}" stroke="{status[0]}" stroke-opacity=".7"/>
<text x="{cx}" y="{HEIGHT - 40}" text-anchor="middle" style="font-size:13px;font-weight:600;fill:{status[0]}">{status[1]}</text>
<text x="{WIDTH - 18}" y="{HEIGHT - 12}" text-anchor="end" class="sub" style="font-size:11px">{updated_label()}</text>
</svg>
'''


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: python scripts/streak_card.py <github-login> <output-folder>")
    login, out_dir = sys.argv[1], sys.argv[2]
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN so the script can read your contribution calendar.")
    stats = compute_stats(fetch_all_days(login, token))
    os.makedirs(out_dir, exist_ok=True)
    for theme in THEMES:
        path = os.path.join(out_dir, f"streak-{theme}.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(build_svg(stats, theme))
        print("wrote", path)
    print({k: str(v) for k, v in stats.items()})


if __name__ == "__main__":
    main()
