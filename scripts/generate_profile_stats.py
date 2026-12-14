import json
import os
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from html import escape

USERNAME = "s-inbarasan"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
API = "https://api.github.com"

def get_json(url):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "profile-stats-generator",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)

user = get_json(f"{API}/users/{USERNAME}")
repos = []
page = 1
while True:
    batch = get_json(f"{API}/users/{USERNAME}/repos?type=owner&per_page=100&page={page}")
    if not batch:
        break
    repos.extend(batch)
    if len(batch) < 100:
        break
    page += 1

public_repos = [r for r in repos if not r.get("private")]
original_repos = [r for r in public_repos if not r.get("fork")]
stars = sum(r.get("stargazers_count", 0) for r in original_repos)
forks = sum(r.get("forks_count", 0) for r in original_repos)

languages = Counter()
for repo in original_repos:
    if repo.get("languages_url"):
        languages.update(get_json(repo["languages_url"]))

# GitHub's public Events API exposes recent public activity, not lifetime contributions.
events = get_json(f"{API}/users/{USERNAME}/events/public?per_page=100")
recent_events = len(events)

metrics = [
    ("PUBLIC REPOSITORIES", len(public_repos), "repo"),
    ("STARS EARNED", stars, "star"),
    ("FOLLOWERS", user.get("followers", 0), "people"),
    ("FOLLOWING", user.get("following", 0), "following"),
    ("REPOSITORY FORKS", forks, "fork"),
    ("PUBLIC GISTS", user.get("public_gists", 0), "gist"),
    ("PUBLIC EVENTS · RECENT", recent_events, "activity"),
    ("ORIGINAL PROJECTS", len(original_repos), "code"),
]

palette = ["#4ade80", "#22c55e", "#16a34a", "#15803d", "#166534"]
top = languages.most_common(5)
language_total = sum(languages.values()) or 1
updated = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")

parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="216" viewBox="0 0 760 216" role="img" aria-labelledby="title desc">',
    '<title id="title">GitHub profile statistics for s-inbarasan</title>',
    '<desc id="desc">Automatically refreshed public GitHub account metrics, recent public event count, and language distribution.</desc>',
    '<style>',
    'text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}',
    '.label{font-size:9px;letter-spacing:1.05px;fill:#8b9690;font-weight:600}',
    '.value{font-size:24px;fill:#e4eee8;font-weight:650;letter-spacing:-.7px}',
    '.lang{font-size:10px;fill:#cbd5cf;font-weight:500}',
    '.pct{font-size:9px;fill:#84928a}',
    '.meta{font-size:9px;fill:#68756d;letter-spacing:.35px}',
    '</style>',
    # Very subtle green accent rule; transparent background and no outer frame.
    '<rect x="0" y="0" width="34" height="2" rx="1" fill="#4ade80"/>',
]

# Two balanced rows, four metrics per row.
col_width = 190
row_y = [18, 79]
for index, (label, value, icon_name) in enumerate(metrics):
    row = index // 4
    col = index % 4
    x = col * col_width
    y = row_y[row]
    # Tiny geometric glyphs: consistent visual markers, not emoji.
    glyphs = {
        "repo": '<path d="M3 3h8l2 2h4v10H3z"/>',
        "star": '<path d="m10 2 2.4 5 5.5.8-4 3.9.9 5.5-4.8-2.6-4.8 2.6.9-5.5-4-3.9 5.5-.8z"/>',
        "people": '<circle cx="7" cy="7" r="3"/><path d="M1.5 17c.5-3 2.2-4.5 5.5-4.5s5 1.5 5.5 4.5M13 4.5a3 3 0 0 1 0 5.8M14 13c2.5.2 3.8 1.5 4.3 4"/>',
        "following": '<circle cx="7" cy="7" r="3"/><path d="M1.5 17c.5-3 2.2-4.5 5.5-4.5M14 8h5m-2.5-2.5L19 8l-2.5 2.5"/>',
        "fork": '<circle cx="5" cy="4" r="2"/><circle cx="15" cy="4" r="2"/><circle cx="10" cy="16" r="2"/><path d="M5 6v3a3 3 0 0 0 3 3h2m5-6v3a3 3 0 0 1-3 3h-2v2"/>',
        "gist": '<path d="M4 2h9l4 4v12H4zM13 2v4h4M7 10h7M7 14h7"/>',
        "activity": '<path d="M2 10h3l2-6 4 12 2-6h5"/>',
        "code": '<path d="m7 5-5 5 5 5m6-10 5 5-5 5m-2-12-2 14"/>',
    }
    parts.append(f'<g transform="translate({x}, {y})" fill="none" stroke="#4ade80" stroke-width="1.15" stroke-linecap="round" stroke-linejoin="round">{glyphs[icon_name]}</g>')
    parts.append(f'<text class="label" x="{x+25}" y="{y+8}">{escape(label)}</text>')
    parts.append(f'<text class="value" x="{x}" y="{y+42}">{int(value):,}</text>')
    if col < 3:
        parts.append(f'<line x1="{x+174}" y1="{y-3}" x2="{x+174}" y2="{y+49}" stroke="#263a2e" stroke-width="1"/>')

parts.append('<line x1="0" y1="143" x2="760" y2="143" stroke="#263a2e" stroke-width="1"/>')
parts.append('<text class="label" x="0" y="162">LANGUAGE MIX · ORIGINAL PUBLIC REPOSITORIES</text>')

if top:
    bar_y = 174
    gap = 3
    cursor = 0.0
    usable_width = 760 - gap * (len(top) - 1)
    for i, (name, byte_count) in enumerate(top):
        width = byte_count / language_total * usable_width
        if width > 0.5:
            parts.append(f'<rect x="{cursor:.2f}" y="{bar_y}" width="{width:.2f}" height="5" rx="2.5" fill="{palette[i]}"/>')
        cursor += width + gap

    legend_slot = 760 / len(top)
    for i, (name, byte_count) in enumerate(top):
        x = i * legend_slot
        pct = byte_count / language_total * 100
        parts.append(f'<circle cx="{x+4:.1f}" cy="196" r="3" fill="{palette[i]}"/>')
        parts.append(f'<text class="lang" x="{x+12:.1f}" y="200">{escape(name)}</text>')
        parts.append(f'<text class="pct" x="{x+legend_slot-8:.1f}" y="200" text-anchor="end">{pct:.1f}%</text>')
else:
    parts.append('<text class="lang" x="0" y="193">No language data available yet</text>')

parts.append(f'<text class="meta" x="760" y="214" text-anchor="end">UPDATED {updated}</text>')
parts.append('</svg>')

os.makedirs("images", exist_ok=True)
with open("images/userstats.svg", "w", encoding="utf-8") as output:
    output.write("\n".join(parts))
