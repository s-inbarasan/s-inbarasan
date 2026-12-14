import json
import os
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from html import escape

from PIL import Image, ImageDraw, ImageFont, ImageFilter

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


def font(path, size):
    return ImageFont.truetype(path, size)


def generate_banner():
    width, height = 960, 240
    frames = []
    regular_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    bold_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    title_font = font(bold_path, 62)
    label_font = font(bold_path, 12)
    sub_font = font(regular_path, 16)
    micro_font = font(regular_path, 11)

    # A restrained 4-second loop: a green signal travels along the baseline.
    frame_count = 48
    for frame in range(frame_count):
        image = Image.new("RGB", (width, height), (9, 16, 12))
        pixels = image.load()
        for y in range(height):
            for x in range(width):
                glow = max(0.0, 1.0 - (((x - 790) / 520) ** 2 + ((y - 15) / 250) ** 2) ** 0.5)
                pixels[x, y] = (
                    int(9 + glow * 2),
                    int(16 + glow * 16),
                    int(12 + glow * 8),
                )

        draw = ImageDraw.Draw(image, "RGBA")

        # Quiet technical grid, intentionally low contrast.
        for x in range(32, width, 48):
            draw.line((x, 24, x, 216), fill=(80, 125, 96, 15), width=1)
        for y in range(24, 216, 32):
            draw.line((32, y, width - 32, y), fill=(80, 125, 96, 13), width=1)

        # Abstract circuit traces on the right, kept behind the typography.
        trace = (77, 150, 101, 44)
        draw.line((720, 48, 852, 48, 882, 78), fill=trace, width=1)
        draw.line((758, 66, 858, 66, 900, 108), fill=trace, width=1)
        draw.line((800, 86, 866, 86, 914, 134), fill=trace, width=1)
        for cx, cy in [(852, 48), (858, 66), (866, 86), (882, 78), (900, 108), (914, 134)]:
            draw.ellipse((cx - 2, cy - 2, cx + 2, cy + 2), fill=(90, 180, 115, 90))

        # Editorial identity lockup.
        draw.rounded_rectangle((58, 47, 91, 50), radius=1, fill=(74, 222, 128, 230))
        draw.text((103, 39), "ENGINEERING / PERSONAL PROFILE", font=label_font, fill=(129, 163, 139, 255))
        draw.text((56, 83), "INBARASAN S", font=title_font, fill=(235, 242, 236, 255), stroke_width=0)
        draw.text((61, 157), "ELECTRONICS & COMMUNICATION ENGINEERING", font=sub_font, fill=(167, 184, 172, 255))
        draw.text((61, 190), "EMBEDDED SYSTEMS   /   AI   /   SEMICONDUCTORS", font=micro_font, fill=(111, 145, 119, 255))

        # Baseline and travelling signal; seamless wrap.
        line_y = 222
        draw.line((58, line_y, 902, line_y), fill=(51, 78, 59, 180), width=1)
        travel = (frame / frame_count) * 844
        segment_start = 58 + travel
        segment_end = min(902, segment_start + 150)
        draw.line((segment_start, line_y, segment_end, line_y), fill=(74, 222, 128, 245), width=2)
        if segment_start > 902:
            wrapped_end = 58 + (segment_start - 902)
            draw.line((58, line_y, min(902, wrapped_end), line_y), fill=(74, 222, 128, 245), width=2)

        # Small pulse at the leading edge.
        pulse_x = 58 + (travel % 844)
        glow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        glow_draw = ImageDraw.Draw(glow_layer)
        glow_draw.ellipse((pulse_x - 8, line_y - 8, pulse_x + 8, line_y + 8), fill=(74, 222, 128, 65))
        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(5))
        image = Image.alpha_composite(image.convert("RGBA"), glow_layer)
        final_draw = ImageDraw.Draw(image)
        final_draw.ellipse((pulse_x - 2, line_y - 2, pulse_x + 2, line_y + 2), fill=(151, 255, 185, 255))
        frames.append(image.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))

    os.makedirs("images", exist_ok=True)
    frames[0].save(
        "images/profile-banner.gif",
        save_all=True,
        append_images=frames[1:],
        duration=80,
        loop=0,
        optimize=True,
        disposal=2,
    )


def generate_stats():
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

    # Snapshot of events currently exposed by GitHub's public Events API.
    recent_events = len(get_json(f"{API}/users/{USERNAME}/events/public?per_page=100"))
    metrics = [
        ("PUBLIC REPOSITORIES", len(public_repos)),
        ("STARS EARNED", stars),
        ("FOLLOWERS", user.get("followers", 0)),
        ("FOLLOWING", user.get("following", 0)),
        ("REPOSITORY FORKS", forks),
        ("PUBLIC GISTS", user.get("public_gists", 0)),
        ("RECENT PUBLIC EVENTS", recent_events),
        ("ORIGINAL REPOSITORIES", len(original_repos)),
    ]

    top_languages = languages.most_common(5)
    language_total = sum(languages.values()) or 1
    palette = ["#4ade80", "#22c55e", "#16a34a", "#15803d", "#166534"]
    updated = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="226" viewBox="0 0 760 226" role="img" aria-labelledby="title desc">',
        '<title id="title">GitHub profile statistics for s-inbarasan</title>',
        '<desc id="desc">Automatically refreshed public GitHub metrics and programming language distribution.</desc>',
        '<style>',
        'text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}',
        '.label{font-size:10px;letter-spacing:1.15px;fill:#8b9b90;font-weight:600}',
        '.value{font-size:27px;fill:#e8f1ea;font-weight:650;letter-spacing:-.7px}',
        '.lang{font-size:10px;fill:#cbd5cf;font-weight:500}',
        '.pct{font-size:9px;fill:#84928a}',
        '.meta{font-size:9px;fill:#718077;letter-spacing:.3px}',
        '</style>',
        '<rect x="0" y="0" width="30" height="2" rx="1" fill="#4ade80"/>',
    ]

    # Aligned, icon-free typographic grid. Labels and values share one left edge.
    col_x = [0, 194, 388, 582]
    row_label_y = [25, 91]
    row_value_y = [58, 124]
    for index, (label, value) in enumerate(metrics):
        row, col = divmod(index, 4)
        x = col_x[col]
        parts.append(f'<text class="label" x="{x}" y="{row_label_y[row]}">{escape(label)}</text>')
        parts.append(f'<text class="value" x="{x}" y="{row_value_y[row]}">{int(value):,}</text>')

    for x in [176, 370, 564]:
        parts.append(f'<line x1="{x}" y1="10" x2="{x}" y2="65" stroke="#263a2e" stroke-width="1"/>')
        parts.append(f'<line x1="{x}" y1="76" x2="{x}" y2="131" stroke="#263a2e" stroke-width="1"/>')
    parts.append('<line x1="0" y1="75" x2="760" y2="75" stroke="#263a2e" stroke-width="1"/>')
    parts.append('<line x1="0" y1="146" x2="760" y2="146" stroke="#263a2e" stroke-width="1"/>')
    parts.append('<text class="label" x="0" y="166">LANGUAGE DISTRIBUTION</text>')

    if top_languages:
        gap = 3
        top_total = sum(count for _, count in top_languages)
        usable_width = 760 - gap * (len(top_languages) - 1)
        cursor = 0.0
        for index, (_, count) in enumerate(top_languages):
            segment_width = count / top_total * usable_width
            if segment_width >= 1:
                parts.append(f'<rect x="{cursor:.2f}" y="176" width="{segment_width:.2f}" height="5" rx="2.5" fill="{palette[index]}"/>')
            cursor += segment_width + gap

        slot = 760 / len(top_languages)
        for index, (name, count) in enumerate(top_languages):
            x = index * slot
            percentage = count / language_total * 100
            parts.append(f'<circle cx="{x+4:.1f}" cy="198" r="3" fill="{palette[index]}"/>')
            parts.append(f'<text class="lang" x="{x+12:.1f}" y="202">{escape(name)}</text>')
            parts.append(f'<text class="pct" x="{x+slot-8:.1f}" y="202" text-anchor="end">{percentage:.1f}%</text>')
    else:
        parts.append('<text class="lang" x="0" y="194">No language data available yet</text>')

    parts.append(f'<text class="meta" x="760" y="222" text-anchor="end">UPDATED {updated}</text>')
    parts.append('</svg>')
    with open("images/userstats.svg", "w", encoding="utf-8") as output:
        output.write("\n".join(parts))


if __name__ == "__main__":
    generate_banner()
    generate_stats()
