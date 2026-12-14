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

public_repos = [repo for repo in repos if not repo.get("private")]
original_repos = [repo for repo in public_repos if not repo.get("fork")]
stars = sum(repo.get("stargazers_count", 0) for repo in original_repos)
forks = sum(repo.get("forks_count", 0) for repo in original_repos)

languages = Counter()
for repo in original_repos:
    if repo.get("languages_url"):
        languages.update(get_json(repo["languages_url"]))

# This is the number of events currently exposed by GitHub's public events API,
# not a lifetime contribution count.
recent_events = len(get_json(f"{API}/users/{USERNAME}/events/public?per_page=100"))

metrics = [
    ("Repositories", len(public_repos)),
    ("Stars", stars),
    ("Followers", user.get("followers", 0)),
    ("Following", user.get("following", 0)),
    ("Forks", forks),
    ("Public gists", user.get("public_gists", 0)),
    ("Recent public events", recent_events),
    ("Original repositories", len(original_repos)),
]

palette = ["#4ade80", "#22c55e", "#16a34a", "#15803d", "#166534"]
top_languages = languages.most_common(5)
language_total = sum(languages.values()) or 1
updated = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")

parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="236" viewBox="0 0 760 236" role="img" aria-labelledby="title desc">',
    '<title id="title">GitHub profile statistics for s-inbarasan</title>',
    '<desc id="desc">Automatically refreshed public GitHub metrics and programming language distribution.</desc>',
    '<style>',
    'text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}',
    '.label{font-size:11px;fill:#9aa69e;font-weight:500;letter-spacing:.1px}',
    '.value{font-size:29px;fill:#edf5ef;font-weight:650;letter-spacing:-.8px}',
    '.lang{font-size:10px;fill:#cbd5cf;font-weight:500}',
    '.pct{font-size:9px;fill:#84928a}',
    '.meta{font-size:9px;fill:#68756d;letter-spacing:.25px}',
    '</style>',
    # Restrained green accent; transparent background and no enclosing card.
    '<rect x="0" y="0" width="28" height="2" rx="1" fill="#4ade80"/>',
]

# Clean two-row grid: labels and values share the same center axis.
centers = [95, 285, 475, 665]
row_label_y = [28, 104]
row_value_y = [62, 138]
for index, (label, value) in enumerate(metrics):
    row = index // 4
    col = index % 4
    x = centers[col]
    parts.append(f'<text class="label" x="{x}" y="{row_label_y[row]}" text-anchor="middle">{escape(label)}</text>')
    parts.append(f'<text class="value" x="{x}" y="{row_value_y[row]}" text-anchor="middle">{int(value):,}</text>')

# Quiet separators, kept away from text and numbers.
for x in [190, 380, 570]:
    parts.append(f'<line x1="{x}" y1="13" x2="{x}" y2="68" stroke="#263a2e" stroke-width="1"/>')
    parts.append(f'<line x1="{x}" y1="89" x2="{x}" y2="144" stroke="#263a2e" stroke-width="1"/>')
parts.append('<line x1="0" y1="78" x2="760" y2="78" stroke="#263a2e" stroke-width="1"/>')

parts.append('<line x1="0" y1="160" x2="760" y2="160" stroke="#263a2e" stroke-width="1"/>')
parts.append('<text class="label" x="0" y="179">LANGUAGES</text>')

if top_languages:
    bar_y = 188
    gap = 3
    usable_width = 760 - gap * (len(top_languages) - 1)
    top_total = sum(count for _, count in top_languages)
    cursor = 0.0
    for index, (name, count) in enumerate(top_languages):
        width = count / top_total * usable_width
        if width >= 1:
            parts.append(f'<rect x="{cursor:.2f}" y="{bar_y}" width="{width:.2f}" height="5" rx="2.5" fill="{palette[index]}"/>')
        cursor += width + gap

    slot = 760 / len(top_languages)
    for index, (name, count) in enumerate(top_languages):
        x = index * slot
        percentage = count / language_total * 100
        parts.append(f'<circle cx="{x+4:.1f}" cy="210" r="3" fill="{palette[index]}"/>')
        parts.append(f'<text class="lang" x="{x+12:.1f}" y="214">{escape(name)}</text>')
        parts.append(f'<text class="pct" x="{x+slot-8:.1f}" y="214" text-anchor="end">{percentage:.1f}%</text>')
else:
    parts.append('<text class="lang" x="0" y="203">No language data available yet</text>')

parts.append(f'<text class="meta" x="760" y="233" text-anchor="end">UPDATED {updated}</text>')
parts.append('</svg>')

os.makedirs("images", exist_ok=True)
with open("images/userstats.svg", "w", encoding="utf-8") as output:
    output.write("\\n".join(parts))
