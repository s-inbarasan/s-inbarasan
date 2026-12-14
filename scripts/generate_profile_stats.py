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
    # Vivid Matrix-rain banner with a clean, glowing wordmark and no nameplate/frame.
    import random
    from PIL import ImageFilter

    width, height = 1200, 300
    scale = 2
    W, H = width * scale, height * scale
    frame_count = 48
    rng = random.Random(241214)

    font_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    mono_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf",
    ]
    font_path = next((p for p in font_candidates if os.path.exists(p)), None)
    mono_path = next((p for p in mono_candidates if os.path.exists(p)), None)
    if not font_path or not mono_path:
        raise RuntimeError("Supported TrueType fonts are required to render the profile banner.")

    title_font = ImageFont.truetype(font_path, 112 * scale)
    digit_font = ImageFont.truetype(mono_path, 13 * scale)
    small_digit_font = ImageFont.truetype(mono_path, 10 * scale)

    # Deep green-black base with a subtle emerald center lift.
    base = Image.new("RGB", (W, H))
    px = base.load()
    for y in range(H):
        ny = y / H
        for x in range(W):
            nx = x / W
            center = max(0.0, 1.0 - abs(nx - 0.5) * 1.25 - abs(ny - 0.5) * 0.55)
            px[x, y] = (
                int(1 + center * 1),
                int(5 + center * 12),
                int(3 + center * 5),
            )

    # Dense columns of falling digits; vivid heads, emerald trails, dark green tails.
    streams = []
    for x in range(16 * scale, W - 8 * scale, 22 * scale):
        streams.append({
            "x": x + rng.randint(-5, 5) * scale,
            "phase": rng.randint(-H, H),
            "speed": rng.randint(3, 8) * scale,
            "length": rng.randint(9, 23),
            "chars": [str(rng.randrange(10)) for _ in range(28)],
        })

    name = "INBARASAN S"
    measure = ImageDraw.Draw(base)
    bbox = measure.textbbox((0, 0), name, font=title_font)
    text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    text_x = (W - text_w) // 2
    text_y = (H - text_h) // 2 - bbox[1] - 3 * scale

    # Keep a generous quiet zone behind the lettering, but do not draw a panel or border.
    safe_left = text_x - 42 * scale
    safe_right = text_x + text_w + 42 * scale
    safe_top = text_y - 30 * scale
    safe_bottom = text_y + text_h + 30 * scale

    frames = []
    for frame_index in range(frame_count):
        image = base.copy()
        d = ImageDraw.Draw(image)

        for stream_index, stream in enumerate(streams):
            x = stream["x"]
            head_y = (stream["phase"] + frame_index * stream["speed"]) % (H + 240 * scale) - 120 * scale
            for offset in range(stream["length"]):
                y = head_y - offset * 15 * scale
                if y < -24 * scale or y > H + 12 * scale:
                    continue
                if safe_left <= x <= safe_right and safe_top <= y <= safe_bottom:
                    continue

                digit = stream["chars"][(offset + frame_index // 2 + stream_index) % 28]
                if offset == 0:
                    color, font = (105, 255, 145), digit_font
                elif offset < 4:
                    color, font = (35, 225, 105), digit_font
                else:
                    fade = max(0.16, 1.0 - offset / stream["length"])
                    color, font = (int(8 * fade), int(150 * fade), int(55 * fade)), small_digit_font
                d.text((x, int(y)), digit, font=font, fill=color)

        # Build a soft emerald halo, then redraw the wordmark sharply on top.
        glow_mask = Image.new("L", (W, H), 0)
        gm = ImageDraw.Draw(glow_mask)
        gm.text((text_x, text_y), name, font=title_font, fill=210)
        glow = Image.new("RGBA", (W, H), (20, 255, 105, 0))
        glow.putalpha(glow_mask.filter(ImageFilter.GaussianBlur(19 * scale)))
        image = Image.alpha_composite(image.convert("RGBA"), glow)

        tight_glow = Image.new("RGBA", (W, H), (75, 255, 135, 0))
        tight_glow.putalpha(glow_mask.filter(ImageFilter.GaussianBlur(5 * scale)))
        image = Image.alpha_composite(image, tight_glow)

        # Crisp foreground lettering; no surrounding frame, box, outline or backing.
        d = ImageDraw.Draw(image)
        d.text((text_x, text_y), name, font=title_font, fill=(238, 255, 243),
               stroke_width=1 * scale, stroke_fill=(165, 255, 190, 255))

        image = image.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
        frames.append(image)

    # A shared palette and no dithering keep the lettering stable across the loop.
    palette_source = frames[0].resize((256, 1))
    palette_image = palette_source.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
    indexed = [
        frame.quantize(palette=palette_image, dither=Image.Dither.NONE)
        for frame in frames
    ]
    os.makedirs("images", exist_ok=True)
    indexed[0].save(
        "images/profile-banner.gif",
        save_all=True,
        append_images=indexed[1:],
        duration=75,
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
