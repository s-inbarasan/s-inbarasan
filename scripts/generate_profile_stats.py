import json
import os
import urllib.request
from collections import Counter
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

repos = [repo for repo in repos if not repo.get("fork") and not repo.get("private")]
stars = sum(repo.get("stargazers_count", 0) for repo in repos)
forks = sum(repo.get("forks_count", 0) for repo in repos)
languages = Counter()
for repo in repos:
    languages.update(get_json(repo["languages_url"]))

top = languages.most_common(5)
language_total = sum(languages.values()) or 1
palette = ["#34d399", "#22c55e", "#10b981", "#059669", "#047857"]
metrics = [
    ("PUBLIC REPOS", user.get("public_repos", 0)),
    ("TOTAL STARS", stars),
    ("FOLLOWERS", user.get("followers", 0)),
    ("FORKS", forks),
    ("FOLLOWING", user.get("following", 0)),
    ("PUBLIC GISTS", user.get("public_gists", 0)),
]

parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="158" viewBox="0 0 760 158" role="img" aria-labelledby="title desc">',
    '<title id="title">GitHub profile statistics</title>',
    '<desc id="desc">Automatically refreshed public GitHub profile metrics and programming language distribution.</desc>',
    '<style>',
    'text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}',
    '.label{font-size:9px;letter-spacing:1.15px;fill:#8b9690;font-weight:600}',
    '.value{font-size:25px;fill:#e4eee8;font-weight:600;letter-spacing:-.6px}',
    '.lang{font-size:10px;fill:#cbd5cf;font-weight:500}',
    '.pct{font-size:9px;fill:#84928a}',
    '</style>',
]

# Six evenly spaced metrics, kept open and frameless.
slot = 760 / len(metrics)
for i, (label, value) in enumerate(metrics):
    x = i * slot
    parts.append(f'<text class="label" x="{x:.1f}" y="17">{label}</text>')
    parts.append(f'<text class="value" x="{x:.1f}" y="49">{value:,}</text>')
    if i < len(metrics) - 1:
        divider_x = x + slot - 13
        parts.append(f'<line x1="{divider_x:.1f}" y1="5" x2="{divider_x:.1f}" y2="58" stroke="#293b32" stroke-width="1"/>')

parts.append('<line x1="0" y1="73" x2="760" y2="73" stroke="#293b32" stroke-width="1"/>')
parts.append('<text class="label" x="0" y="94">LANGUAGE DISTRIBUTION · PUBLIC REPOSITORIES</text>')

bar_y = 107
gap = 3
if top:
    bar_width = 760 - gap * (len(top) - 1)
    cursor = 0.0
    for i, (name, byte_count) in enumerate(top):
        width = byte_count / sum(value for _, value in top) * bar_width
        parts.append(f'<rect x="{cursor:.2f}" y="{bar_y}" width="{width:.2f}" height="5" rx="2.5" fill="{palette[i]}"/>')
        cursor += width + gap

    legend_slot = 760 / len(top)
    for i, (name, byte_count) in enumerate(top):
        x = i * legend_slot
        percentage = byte_count / language_total * 100
        parts.append(f'<circle cx="{x+4:.1f}" cy="137" r="3" fill="{palette[i]}"/>')
        parts.append(f'<text class="lang" x="{x+12:.1f}" y="141">{escape(name)}</text>')
        parts.append(f'<text class="pct" x="{x+legend_slot-8:.1f}" y="141" text-anchor="end">{percentage:.1f}%</text>')
else:
    parts.append('<text class="lang" x="0" y="137">No language data available yet</text>')

parts.append('</svg>')
os.makedirs("images", exist_ok=True)
with open("images/userstats.svg", "w", encoding="utf-8") as output:
    output.write("\n".join(parts))
