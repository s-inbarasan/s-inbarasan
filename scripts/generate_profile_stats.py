import hashlib
import json
import os
import re
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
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
    # Matrix rain with a custom Orbitron neon wordmark; no plate, panel or frame.
    import random
    from PIL import ImageFilter

    width, height = 1200, 300
    scale = 2
    W, H = width * scale, height * scale
    frame_count = 48
    rng = random.Random(241214)

    # Use Orbitron for a sharper futuristic logo face; retain a local fallback.
    orbitron_path = "/tmp/Orbitron-Variable.ttf"
    if not os.path.exists(orbitron_path):
        try:
            font_url = "https://raw.githubusercontent.com/google/fonts/main/ofl/orbitron/Orbitron%5Bwght%5D.ttf"
            request = urllib.request.Request(font_url, headers={"User-Agent": "profile-banner-generator"})
            with urllib.request.urlopen(request, timeout=25) as response:
                with open(orbitron_path, "wb") as font_file:
                    font_file.write(response.read())
        except Exception:
            orbitron_path = ""

    if orbitron_path and os.path.exists(orbitron_path):
        title_font = ImageFont.truetype(orbitron_path, 104 * scale)
        try:
            title_font.set_variation_by_axes([800])
        except Exception:
            pass
    else:
        fallback = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        title_font = ImageFont.truetype(fallback, 104 * scale)

    mono_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf",
    ]
    mono_path = next((p for p in mono_candidates if os.path.exists(p)), None)
    if not mono_path:
        raise RuntimeError("A monospace TrueType font is required to render the profile banner.")
    digit_font = ImageFont.truetype(mono_path, 13 * scale)
    small_digit_font = ImageFont.truetype(mono_path, 10 * scale)

    # Preserve the existing dark green background and saturated Matrix rain palette.
    base = Image.new("RGB", (W, H))
    px = base.load()
    for y in range(H):
        ny = y / H
        for x in range(W):
            nx = x / W
            center = max(0.0, 1.0 - abs(nx - 0.5) * 1.25 - abs(ny - 0.5) * 0.55)
            px[x, y] = (int(1 + center), int(5 + center * 10), int(4 + center * 5))

    name = "INBARASAN S"
    measure = ImageDraw.Draw(base)
    bbox = measure.textbbox((0, 0), name, font=title_font, stroke_width=2 * scale)
    text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    text_x = (W - text_w) // 2 - bbox[0]
    text_y = (H - text_h) // 2 - bbox[1]

    # Protect only the glyph silhouette from rain, not a rectangular nameplate area.
    letter_mask = Image.new("L", (W, H), 0)
    lm = ImageDraw.Draw(letter_mask)
    lm.text((text_x, text_y), name, font=title_font, fill=255)
    rain_mask = letter_mask.filter(ImageFilter.MaxFilter(13 * scale + 1))

    streams = []
    for x in range(14 * scale, W - 8 * scale, 21 * scale):
        streams.append({
            "x": x + rng.randint(-5, 5) * scale,
            "phase": rng.randint(-H, H),
            "speed": rng.randint(3, 8) * scale,
            "length": rng.randint(10, 24),
            "chars": [str(rng.randrange(10)) for _ in range(30)],
        })

    frames = []
    for frame_index in range(frame_count):
        image = base.copy()
        d = ImageDraw.Draw(image)

        for stream_index, stream in enumerate(streams):
            x = stream["x"]
            head_y = (stream["phase"] + frame_index * stream["speed"]) % (H + 240 * scale) - 120 * scale
            for offset in range(stream["length"]):
                y = int(head_y - offset * 15 * scale)
                if y < -24 * scale or y > H + 12 * scale:
                    continue
                mx = min(W - 1, max(0, x + 5 * scale))
                my = min(H - 1, max(0, y + 10 * scale))
                if rain_mask.getpixel((mx, my)) > 12:
                    continue

                digit = stream["chars"][(offset + frame_index // 2 + stream_index) % 30]
                if offset == 0:
                    color, font = (90, 255, 145), digit_font
                elif offset < 4:
                    color, font = (0, 205, 88), digit_font
                else:
                    fade = max(0.22, 1.0 - offset / stream["length"])
                    color, font = (0, int(125 * fade), int(58 * fade)), small_digit_font
                d.text((x, y), digit, font=font, fill=color)

        # Neon sign treatment: broad green spill, tight green aura, bright inner tube.
        glow_mask = Image.new("L", (W, H), 0)
        gm = ImageDraw.Draw(glow_mask)
        gm.text((text_x, text_y), name, font=title_font, fill=255)

        outer = Image.new("RGBA", (W, H), (0, 255, 92, 0))
        outer.putalpha(glow_mask.filter(ImageFilter.GaussianBlur(22 * scale)).point(lambda p: int(p * 0.52)))
        image = Image.alpha_composite(image.convert("RGBA"), outer)

        inner_glow = Image.new("RGBA", (W, H), (55, 255, 125, 0))
        inner_glow.putalpha(glow_mask.filter(ImageFilter.GaussianBlur(8 * scale)).point(lambda p: int(p * 0.78)))
        image = Image.alpha_composite(image, inner_glow)

        # Add a restrained white halo to the name only, keeping the green neon dominant.
        white_halo = Image.new("RGBA", (W, H), (245, 255, 250, 0))
        white_halo.putalpha(glow_mask.filter(ImageFilter.GaussianBlur(4 * scale)).point(lambda p: int(p * 0.24)))
        image = Image.alpha_composite(image, white_halo)

        # Draw a green neon tube with a slightly brighter near-white inner core.
        d = ImageDraw.Draw(image)
        d.text((text_x, text_y), name, font=title_font, fill=(0, 255, 105),
               stroke_width=3 * scale, stroke_fill=(0, 220, 88))
        d.text((text_x, text_y), name, font=title_font, fill=(245, 255, 248),
               stroke_width=1 * scale, stroke_fill=(195, 255, 215))

        image = image.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
        frames.append(image)

    # Shared palette and no dithering prevent animation flicker.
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
    # Fetch every displayed metric from GitHub GraphQL in one paginated query.
    graphql_query = """
    query($login: String!, $from: DateTime!, $to: DateTime!, $after: String) {
      user(login: $login) {
        followers(first: 1) { totalCount }
        following(first: 1) { totalCount }
        repositories(affiliations: [OWNER], privacy: PUBLIC, first: 100, after: $after) {
          totalCount
          pageInfo { hasNextPage endCursor }
          nodes {
            isFork
            stargazerCount
            forkCount
            languages(first: 100) {
              edges { size node { name } }
            }
          }
        }
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          totalIssueContributions
          totalPullRequestContributions
          totalPullRequestReviewContributions
          totalRepositoriesWithContributedCommits
        }
      }
    }
    """
    now = datetime.now(timezone.utc)
    from_date = (now - timedelta(days=365)).isoformat(timespec="seconds").replace("+00:00", "Z")
    to_date = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    all_repos = []
    after = None
    user_data = None
    collection = None

    while True:
        graphql_request = urllib.request.Request(
            "https://api.github.com/graphql",
            data=json.dumps({
                "query": graphql_query,
                "variables": {
                    "login": USERNAME,
                    "from": from_date,
                    "to": to_date,
                    "after": after,
                },
            }).encode("utf-8"),
            headers={
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "Authorization": f"Bearer {TOKEN}",
                "User-Agent": "profile-stats-generator",
            },
            method="POST",
        )
        with urllib.request.urlopen(graphql_request, timeout=30) as response:
            graphql_data = json.load(response)
        if graphql_data.get("errors") or not graphql_data.get("data", {}).get("user"):
            raise RuntimeError(f"GitHub GraphQL query failed: {graphql_data.get('errors', graphql_data)}")

        user_data = graphql_data["data"]["user"]
        repo_connection = user_data["repositories"]
        all_repos.extend(repo_connection["nodes"])
        collection = user_data["contributionsCollection"]
        if not repo_connection["pageInfo"]["hasNextPage"]:
            break
        after = repo_connection["pageInfo"]["endCursor"]

    original_repos = [repo for repo in all_repos if not repo["isFork"]]
    stars = sum(repo["stargazerCount"] for repo in original_repos)
    forks = sum(repo["forkCount"] for repo in original_repos)

    languages = Counter()
    for repo in original_repos:
        for edge in repo["languages"]["edges"]:
            languages[edge["node"]["name"]] += edge["size"]

    contributions = sum([
        collection["totalCommitContributions"],
        collection["totalIssueContributions"],
        collection["totalPullRequestContributions"],
        collection["totalPullRequestReviewContributions"],
    ])

    metrics = [
        ("PUBLIC REPOSITORIES", user_data["repositories"]["totalCount"]),
        ("FOLLOWERS", user_data["followers"]["totalCount"]),
        ("FOLLOWING", user_data["following"]["totalCount"]),
        ("STARS ON OWN REPOS", stars),
        ("PUBLIC CONTRIBUTIONS · 365D", contributions),
        ("REPOS WITH CONTRIBUTIONS", collection["totalRepositoriesWithContributedCommits"]),
        ("FORKS OF OWN REPOS", forks),
        ("ORIGINAL PUBLIC REPOS", len(original_repos)),
    ]

    top_languages = languages.most_common(5)
    language_total = sum(languages.values()) or 1

    # Stable fingerprint for the change detector. Excludes the display timestamp.
    fingerprint_payload = {
        "metrics": metrics,
        "languages": sorted(languages.items()),
    }
    stats_fingerprint = hashlib.sha256(
        json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    palette = ["#4ade80", "#22c55e", "#16a34a", "#15803d", "#166534"]
    # Keep the visible timestamp stable when the underlying statistics are unchanged.
    updated = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")
    existing_svg_path = "images/userstats.svg"
    if os.path.exists(existing_svg_path):
        with open(existing_svg_path, "r", encoding="utf-8") as existing_file:
            existing_svg = existing_file.read()
        old_fingerprint = re.search(
            r'<metadata id="profile-stats-fingerprint">([0-9a-f]{64})</metadata>',
            existing_svg,
        )
        old_updated = re.search(
            r'<text class="meta"[^>]*>UPDATED (.*?)</text>',
            existing_svg,
        )
        if old_fingerprint and old_fingerprint.group(1) == stats_fingerprint and old_updated:
            updated = old_updated.group(1)

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="226" viewBox="0 0 760 226" role="img" aria-labelledby="title desc">',
        '<title id="title">GitHub profile statistics for s-inbarasan</title>',
        '<desc id="desc">Automatically refreshed public GitHub metrics and programming language distribution.</desc>',
        f'<metadata id="profile-stats-fingerprint">{stats_fingerprint}</metadata>',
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
