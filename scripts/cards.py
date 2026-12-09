"""Render animated GitHub stats and top-language cards as SVG.

Run in GitHub Actions with GITHUB_TOKEN and USER set:
    python scripts/cards.py dist
For a local preview with sample numbers (not real data):
    python scripts/cards.py dist --sample
"""
import json
import os
import sys
import urllib.request
from html import escape

BG, FG, MUTED, ACCENT, LINE = "#0f172a", "#f8fafc", "#94a3b8", "#d62d1f", "#1e293b"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection { contributionCalendar { totalContributions } totalCommitContributions }
    pullRequests { totalCount }
    merged: pullRequests(states: MERGED) { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    data = json.load(urllib.request.urlopen(req))
    if "errors" in data:
        raise SystemExit(data["errors"])
    u = data["data"]["user"]
    langs = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            prev = langs.get(name, (0, e["node"]["color"] or MUTED))
            langs[name] = (prev[0] + e["size"], prev[1])
    stats = [
        ("Contributions (last year)", u["contributionsCollection"]["contributionCalendar"]["totalContributions"]),
        ("Commits (last year)", u["contributionsCollection"]["totalCommitContributions"]),
        ("Pull requests", u["pullRequests"]["totalCount"]),
        ("Merged PRs", u["merged"]["totalCount"]),
        ("Public repositories", u["repositories"]["totalCount"]),
        ("Stars earned", sum(r["stargazerCount"] for r in u["repositories"]["nodes"])),
    ]
    return stats, langs


def sample():
    stats = [("Contributions (last year)", 123), ("Commits (last year)", 100), ("Pull requests", 12),
             ("Merged PRs", 10), ("Public repositories", 30), ("Stars earned", 5)]
    langs = {"TypeScript": (500, "#3178c6"), "Python": (400, "#3572A5"), "HTML": (300, "#e34c26"),
             "JavaScript": (200, "#f1e05a"), "CSS": (100, "#563d7c"), "Dart": (50, "#00B4AB")}
    return stats, langs


def frame(width, height, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
<style>
  text {{ font-family: {FONT}; }}
  .title {{ font-size: 17px; font-weight: 700; fill: {FG}; }}
  .label {{ font-size: 13px; fill: {MUTED}; }}
  .value {{ font-size: 14px; font-weight: 700; fill: {FG}; }}
  .row {{ animation: in .5s ease-out both; }}
  .bar {{ animation: grow .9s cubic-bezier(.2,.8,.2,1) both; }}
  .pulse {{ animation: pulse 2.4s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }}
  @keyframes in {{ from {{ opacity: 0; transform: translateX(-8px); }} to {{ opacity: 1; transform: none; }} }}
  @keyframes grow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
  @keyframes pulse {{ 0%,100% {{ opacity: 1; }} 50% {{ opacity: .35; }} }}
</style>
<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="12" fill="{BG}" stroke="{LINE}"/>
<circle class="pulse" cx="28" cy="31" r="5" fill="{ACCENT}"/>
<text class="title" x="42" y="37">{escape(title)}</text>
{body}
</svg>
"""


def stats_card(stats):
    rows = []
    for i, (label, value) in enumerate(stats):
        y = 72 + i * 26
        rows.append(
            f'<g class="row" style="animation-delay:{0.15 + i * 0.12:.2f}s">'
            f'<rect x="24" y="{y - 9}" width="3" height="12" rx="1.5" fill="{ACCENT}"/>'
            f'<text class="label" x="36" y="{y + 2}">{escape(label)}</text>'
            f'<text class="value" x="371" y="{y + 2}" text-anchor="end">{value:,}</text></g>'
        )
    return frame(395, 72 + len(stats) * 26 + 6, "GitHub stats", "\n".join(rows))


def langs_card(langs, top=6):
    ranked = sorted(langs.items(), key=lambda kv: kv[1][0], reverse=True)[:top]
    total = sum(size for _, (size, _) in ranked) or 1
    rows, bar_x, bar_w = [], 24, 347
    # stacked bar
    x = bar_x
    segs = []
    for i, (name, (size, color)) in enumerate(ranked):
        w = bar_w * size / total
        segs.append(f'<rect class="bar" style="animation-delay:{0.1 + i * 0.08:.2f}s;transform-origin:{x:.1f}px 0" '
                    f'x="{x:.1f}" y="58" width="{w:.1f}" height="8" fill="{color}"/>')
        x += w
    rows.append(f'<clipPath id="r"><rect x="{bar_x}" y="58" width="{bar_w}" height="8" rx="4"/></clipPath>'
                f'<rect x="{bar_x}" y="58" width="{bar_w}" height="8" rx="4" fill="{LINE}"/>'
                f'<g clip-path="url(#r)">{"".join(segs)}</g>')
    for i, (name, (size, color)) in enumerate(ranked):
        col, line = i % 2, i // 2
        x, y = 24 + col * 180, 108 + line * 40
        rows.append(
            f'<g class="row" style="animation-delay:{0.5 + i * 0.1:.2f}s">'
            f'<circle cx="{x + 5}" cy="{y - 4}" r="5" fill="{color}"/>'
            f'<text class="label" x="{x + 16}" y="{y}"><tspan fill="{FG}">{escape(name)}</tspan> {100 * size / total:.1f}%</text></g>'
        )
    return frame(395, 72 + 6 * 26 + 6, "Top languages", "\n".join(rows))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "dist"
    if "--sample" in sys.argv:
        stats, langs = sample()
    else:
        stats, langs = fetch(os.environ["USER_LOGIN"], os.environ["GITHUB_TOKEN"])
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "stats.svg"), "w") as f:
        f.write(stats_card(stats))
    with open(os.path.join(out, "langs.svg"), "w") as f:
        f.write(langs_card(langs))
    print("wrote", out, stats)


if __name__ == "__main__":
    main()
