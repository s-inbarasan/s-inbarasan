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

repos = [r for r in repos if not r.get("fork") and not r.get("private")]
stars = sum(r.get("stargazers_count", 0) for r in repos)
forks = sum(r.get("forks_count", 0) for r in repos)
languages = Counter()
for repo in repos:
    lang = repo.get("language")
    if lang:
        languages[lang] += max(repo.get("size", 1), 1)

top = languages.most_common(5)
total = sum(v for _, v in top) or 1
palette = ["#c9b88a", "#a99b7b", "#858078", "#686b70", "#4f555d"]
labels = [
    ("PUBLIC REPOS", str(user.get("public_repos", 0))),
    ("TOTAL STARS", str(stars)),
    ("FOLLOWERS", str(user.get("followers", 0))),
    ("FORKS", str(forks)),
]

parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="154" viewBox="0 0 760 154" role="img" aria-labelledby="title desc">',
    '<title id="title">GitHub profile statistics</title>',
    '<desc id="desc">Automatically updated public repository statistics and top programming languages.</desc>',
    '<style>',
    'text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}',
    '.label{font-size:10px;letter-spacing:1.55px;fill:#8d8b85;font-weight:600}',
    '.value{font-size:27px;fill:#e7e1d5;font-weight:600;letter-spacing:-.6px}',
    '.lang{font-size:11px;fill:#c9c5bc;font-weight:500}',
    '</style>',
]
# Metric row: intentionally unboxed, with hairline separators.
x_positions = [0, 194, 388, 582]
for i, ((label, value), x) in enumerate(zip(labels, x_positions)):
    parts.append(f'<text class="label" x="{x}" y="18">{label}</text>')
    parts.append(f'<text class="value" x="{x}" y="52">{escape(value)}</text>')
    if i < 3:
        parts.append(f'<line x1="{x+164}" y1="5" x2="{x+164}" y2="61" stroke="#3a3a38" stroke-width="1"/>')
parts.append('<line x1="0" y1="78" x2="760" y2="78" stroke="#343432" stroke-width="1"/>')
parts.append('<text class="label" x="0" y="101">LANGUAGES ACROSS PUBLIC REPOSITORIES</text>')
bar_x, bar_y, bar_w, gap = 0, 115, 760, 3
if top:
    cursor = bar_x
    for i, (name, size) in enumerate(top):
        width = (size / total) * (bar_w - gap * (len(top) - 1))
        parts.append(f'<rect x="{cursor:.2f}" y="{bar_y}" width="{width:.2f}" height="4" rx="2" fill="{palette[i]}"/>')
        cursor += width + gap
    cursor = 0
    for i, (name, size) in enumerate(top):
        width = (size / total) * bar_w
        parts.append(f'<circle cx="{cursor+4}" cy="140" r="3" fill="{palette[i]}"/>')
        parts.append(f'<text class="lang" x="{cursor+13}" y="144">{escape(name)}</text>')
        cursor += max(110, min(190, width))
else:
    parts.append('<text class="lang" x="0" y="141">No language data yet</text>')
parts.append('</svg>')
os.makedirs("images", exist_ok=True)
with open("images/userstats.svg", "w", encoding="utf-8") as f:
    f.write("\n".join(parts))
