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
    # Minimal name-only banner. Render at 2x, then downsample for crisp edges.
    width, height = 1200, 300
    scale = 2
    W, H = width * scale, height * scale
    frame_count = 48
    frames_rgb = []

    font_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    font_path = next((path for path in font_candidates if os.path.exists(path)), None)
    if not font_path:
        raise RuntimeError("A supported TrueType font is required to render the profile banner.")
    title_font = ImageFont.truetype(font_path, 112 * scale)

    # Static composition: deep forest-charcoal, restrained green geometry,
    # and a single name lockup. Only the thin lower accent animates.
    base = Image.new("RGB", (W, H), (7, 14, 10))
    px = base.load()
    for y in range(H):
        for x in range(W):
            nx = x / W
            ny = y / H
            glow = max(0.0, 1.0 - (((nx - 0.78) / 0.62) ** 2 + ((ny - 0.18) / 0.95) ** 2) ** 0.5)
            edge = min(1.0, 0.25 + 0.75 * min(nx, 1 - nx) * 2)
            px[x, y] = (
                int(7 + glow * 3),
                int(14 + glow * 15),
                int(10 + glow * 7),
            )

    draw = ImageDraw.Draw(base)
    # Very subtle corner geometry; leave the central wordmark completely clear.
    line = (42, 79, 54)
    faint = (25, 48, 33)
    draw.rounded_rectangle((32*scale, 28*scale, W-32*scale, H-28*scale), radius=18*scale, outline=faint, width=scale)
    draw.line((54*scale, 72*scale, 220*scale, 72*scale), fill=line, width=scale)
    draw.line((W-220*scale, H-72*scale, W-54*scale, H-72*scale), fill=line, width=scale)
    draw.arc((W-210*scale, 36*scale, W-70*scale, 176*scale), start=205, end=330, fill=faint, width=scale)
    draw.arc((70*scale, H-176*scale, 210*scale, H-36*scale), start=25, end=150, fill=faint, width=scale)

    name = "INBARASAN S"
    bbox = draw.textbbox((0, 0), name, font=title_font, stroke_width=0)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    text_x = (W - text_w) // 2
    text_y = (H - text_h) // 2 - bbox[1] - 4*scale

    # Subtle static shadow for contrast, not a glow; glyph edges stay sharp.
    draw.text((text_x + 2*scale, text_y + 3*scale), name, font=title_font, fill=(4, 9, 6))
    draw.text((text_x, text_y), name, font=title_font, fill=(239, 246, 240))

    # Prepare one shared palette to prevent frame-to-frame colour flicker.
    palette_source = base.resize((256, 1))
    palette_image = palette_source.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)

    for frame in range(frame_count):
        image = base.copy()
        d = ImageDraw.Draw(image)
        y = H - 45*scale
        # A slow, thin emerald signal glides along the bottom edge.
        track_left = 92*scale
        track_right = W - 92*scale
        d.line((track_left, y, track_right, y), fill=(28, 55, 36), width=2*scale)
        progress = frame / frame_count
        head = track_left + int(progress * (track_right - track_left))
        trail = 170*scale
        d.line((max(track_left, head-trail), y, head, y), fill=(74, 222, 128), width=2*scale)
        d.ellipse((head-3*scale, y-3*scale, head+3*scale, y+3*scale), fill=(176, 255, 198))
        # Supersampling keeps typography and all static edges clean.
        image = image.resize((width, height), Image.Resampling.LANCZOS)
        frames_rgb.append(image)

    # Quantize every frame against the same palette; no text shimmer/flicker.
    frames = [
        frame.quantize(palette=palette_image, dither=Image.Dither.NONE)
        for frame in frames_rgb
    ]
    os.makedirs("images", exist_ok=True)
    frames[0].save(
        "images/profile-banner.gif",
        save_all=True,
        append_images=frames[1:],
        duration=70,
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
