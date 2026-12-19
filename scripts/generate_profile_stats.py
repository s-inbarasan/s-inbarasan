import hashlib
import json
import os
import re
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape

from PIL import Image, ImageDraw, ImageFont, ImageFilter

USERNAME = "s-inbarasan"  # Public profile owner; dashboard assets are generated from live API responses.
# Keep generated dashboard files in images/; the scheduled workflow owns their refresh.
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
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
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

    generate_wrapped_dashboard(metrics, top_languages, language_total, collection, user_data)




def generate_wrapped_dashboard(metrics, top_languages, language_total, collection, user_data):
    """Render desktop and narrow-screen SVG dashboards from the same live API payload."""
    calendar = collection.get("contributionCalendar", {})
    days = [day for week in calendar.get("weeks", []) for day in week.get("contributionDays", [])]
    today = datetime.now(timezone.utc).date()
    # GitHub streak convention: if today has no contribution yet, count from yesterday.
    reverse_days = list(reversed(days))
    current_streak = 0
    for day in reverse_days:
        day_date = datetime.strptime(day["date"], "%Y-%m-%d").date()
        if day["contributionCount"] > 0:
            current_streak += 1
        elif day_date == today:
            continue
        else:
            break
    longest_streak = 0
    running = 0
    for day in days:
        running = running + 1 if day["contributionCount"] > 0 else 0
        longest_streak = max(longest_streak, running)

    month_totals = Counter()
    best_day = None
    for day in days:
        month_totals[day["date"][:7]] += day["contributionCount"]
        if best_day is None or day["contributionCount"] > best_day["contributionCount"]:
            best_day = day
    best_month = month_totals.most_common(1)[0] if month_totals else None

    metric_map = {label: value for label, value in metrics}
    public_repos = metric_map.get("PUBLIC REPOSITORIES", 0)
    followers = metric_map.get("FOLLOWERS", 0)
    stars = metric_map.get("STARS ON OWN REPOS", 0)
    forks = metric_map.get("FORKS OF OWN REPOS", 0)
    total_contributions = calendar.get("totalContributions", 0)
    palette = ["#C8FF45", "#FF4FA3", "#BFA5FF", "#FF7138", "#56B8FF"]
    total_bytes = language_total or 1
    lang_segments = []
    cursor = 34
    bar_width = 892
    for index, (name, count) in enumerate(top_languages):
        width = bar_width * count / total_bytes
        lang_segments.append(
            f'<rect x="{cursor:.2f}" y="744" width="{width:.2f}" height="14" fill="{palette[index % len(palette)]}"/>'
        )
        cursor += width

    legend = []
    for index, (name, count) in enumerate(top_languages):
        col, row = index % 3, index // 3
        lx, ly = 34 + col * 294, 0 + row * 28
        pct = count / language_total * 100 if language_total else 0
        legend.append(
            f'<circle cx="{lx}" cy="{ly}" r="5" fill="{palette[index % len(palette)]}"/>'
            f'<text class="legend" x="{lx+14}" y="{ly+5}">{escape(name)}</text>'
            f'<text class="muted" x="{lx+250}" y="{ly+5}" text-anchor="end">{pct:.1f}%</text>'
        )

    # 53-week contribution heatmap, with native SVG titles for day-by-day detail.
    heat_cells = []
    mobile_heat_cells = []
    max_count = max((d["contributionCount"] for d in days), default=1) or 1
    for index, day in enumerate(days):
        count = day["contributionCount"]
        level = 0 if count == 0 else min(4, max(1, int((count / max_count) * 4 + 0.999)))
        fill = ["#18231B", "#244B2C", "#2F813D", "#43B94F", "#74E36B"][level]
        x = 34 + (index // 7) * 14
        y = index % 7 * 14
        heat_cells.append(
            f'<rect x="{x}" y="{y}" width="10" height="10" rx="2.5" fill="{fill}">'
            f'<title>{escape(day["date"])} · {count} contributions</title></rect>'
        )
        mx = 28 + (index // 7) * 12
        my = index % 7 * 12
        mobile_heat_cells.append(
            f'<rect x="{mx}" y="{my}" width="8" height="8" rx="2" fill="{fill}">'
            f'<title>{escape(day["date"])} · {count} contributions</title></rect>'
        )
    heat_markup = "".join(heat_cells) or '<text class="muted" x="34" y="24">Contribution calendar unavailable</text>'
    mobile_heat_markup = "".join(mobile_heat_cells) or '<text class="muted" x="28" y="24">Contribution calendar unavailable</text>'

    best_month_label = "—"
    best_month_detail = "Contribution data unavailable"
    if best_month:
        month_date = datetime.strptime(best_month[0], "%Y-%m")
        best_month_label = month_date.strftime("%b %Y")
        best_month_detail = f"{best_month[1]:,} contributions"
    best_day_label = "—"
    best_day_detail = "Contribution data unavailable"
    if best_day:
        best_day_label = datetime.strptime(best_day["date"], "%Y-%m-%d").strftime("%d %b")
        best_day_detail = f'{best_day["contributionCount"]:,} contributions'
    fingerprint_payload = {
        "metrics": metrics,
        "languages": sorted((name, count) for name, count in top_languages),
        "calendar": [(day["date"], day["contributionCount"]) for day in days],
    }
    fingerprint = hashlib.sha256(
        json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    stamp = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")
    previous_path = "images/github-wrapped.svg"
    if os.path.exists(previous_path):
        with open(previous_path, "r", encoding="utf-8") as previous_file:
            previous_svg = previous_file.read()
        old_fingerprint = re.search(r'<metadata id="wrapped-fingerprint">([0-9a-f]{64})</metadata>', previous_svg)
        old_stamp = re.search(r'UPDATED ([^<]+)</text>', previous_svg)
        if old_fingerprint and old_fingerprint.group(1) == fingerprint and old_stamp:
            stamp = old_stamp.group(1)
    repo_rows = [
        ("PUBLIC REPOSITORIES", public_repos),
        ("STARS ON OWN REPOS", stars),
        ("FORKS", forks),
        ("FOLLOWERS", followers),
    ]

    style = """
    <style>
    text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
    .eyebrow{font-size:13px;font-weight:800;letter-spacing:2.5px;fill:#A3B0A7}
    .name{font-size:48px;font-weight:850;letter-spacing:-1.8px;fill:#F4F7F4}
    .handle{font-size:16px;font-weight:550;fill:#AEB9B1}
    .section{font-size:14px;font-weight:800;letter-spacing:2px;fill:#F1F5F1}
    .label{font-size:12px;font-weight:750;letter-spacing:1.5px;fill:#AAB6AD}
    .metric{font-size:48px;font-weight:850;letter-spacing:-1.5px;fill:#F4F7F4}
    .sub{font-size:13px;fill:#89968D}
    .legend{font-size:13px;font-weight:650;fill:#DCE5DE}
    .muted{font-size:12px;fill:#829087}
    </style>
    """
    defs = """
    <defs>
      <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#0C100E"/><stop offset="1" stop-color="#080A09"/></linearGradient>
      <linearGradient id="lime" x1="0" x2="1"><stop stop-color="#D7FF5B"/><stop offset="1" stop-color="#A9F53B"/></linearGradient>
      <linearGradient id="pink" x1="0" x2="1"><stop stop-color="#FF54AD"/><stop offset="1" stop-color="#E93691"/></linearGradient>
    </defs>
    """
    def card(x, y, label, value, accent, sub, width=432, height=140, metric_size=48):
        return (
            f'<g><rect x="{x}" y="{y}" width="{width}" height="{height}" rx="20" fill="#111613" stroke="#28332B"/>'
            f'<rect x="{x}" y="{y}" width="4" height="{height}" rx="2" fill="{accent}"/>'
            f'<text class="label" x="{x+22}" y="{y+30}">{escape(label)}</text>'
            f'<text x="{x+22}" y="{y+88}" font-size="{metric_size}" font-weight="850" letter-spacing="-1.5" fill="#F4F7F4">{escape(str(value))}</text>'
            f'<text class="sub" x="{x+22}" y="{y+116}">{escape(sub)}</text></g>'
        )

    def render_dashboard(width, height, mobile=False):
        if not mobile:
            pieces = [
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
                '<title id="title">GitHub Wrapped — s-inbarasan</title>',
                '<desc id="desc">Live public GitHub repository metrics, contribution streak, language distribution and activity heatmap.</desc>',
                '<metadata id="wrapped-fingerprint">' + fingerprint + '</metadata>',
                defs, style,
                f'<rect width="{width}" height="{height}" rx="28" fill="url(#bg)"/><rect x="1" y="1" width="{width-2}" height="{height-2}" rx="27" fill="none" stroke="#26312A"/>',
                '<rect x="34" y="32" width="5" height="52" rx="2.5" fill="#C8FF45"/>',
                '<text class="eyebrow" x="54" y="47">GITHUB WRAPPED / 2026</text>',
                '<text class="name" x="54" y="99">INBARASAN</text>',
                '<text class="handle" x="56" y="126">@s-inbarasan · ELECTRONICS &amp; COMMUNICATION ENGINEERING</text>',
                '<rect x="780" y="40" width="146" height="34" rx="17" fill="#17251A" stroke="#36583A"/>',
                '<circle cx="798" cy="57" r="4" fill="#8DEB6B"/><text x="811" y="61" font-size="11" font-weight="700" fill="#B8EBAE" letter-spacing="1">LIVE DATA</text>',
                '<text class="section" x="34" y="178">THE YEAR IN NUMBERS</text>',
                card(34,198,"CONTRIBUTIONS · LAST 365 DAYS",f"{total_contributions:,}","#C8FF45","Public GitHub contribution calendar"),
                card(494,198,"CURRENT STREAK",f"{current_streak} days","#FF4FA3",f"Longest streak: {longest_streak} days"),
                card(34,358,"BEST MONTH",best_month_label,"#BFA5FF",best_month_detail),
                card(494,358,"BEST DAY",best_day_label,"#FF7138",best_day_detail),
                '<text class="section" x="34" y="554">REPOSITORY FOOTPRINT</text>',
                '<rect x="34" y="574" width="892" height="104" rx="18" fill="#111613" stroke="#28332B"/>',
            ]
            for i, (label, value) in enumerate(repo_rows):
                x = 58 + i * 220
                pieces.append(f'<text class="label" x="{x}" y="607">{escape(label)}</text><text x="{x}" y="652" font-size="34" font-weight="850" fill="#F4F7F4">{value:,}</text>')
            pieces.extend([
                '<text class="section" x="34" y="724">LANGUAGE MIX</text>',
                '<rect x="34" y="744" width="892" height="14" rx="7" fill="#202A23"/>',
                f'<clipPath id="languageClip"><rect x="34" y="744" width="892" height="14" rx="7"/></clipPath><g clip-path="url(#languageClip)">{"".join(lang_segments)}</g>',
                f'<g transform="translate(0 790)">{"".join(legend)}</g>',
                '<text class="section" x="34" y="866">CONTRIBUTION ACTIVITY · 365 DAYS</text>',
                f'<g transform="translate(0 884)">{heat_markup}</g>',
                f'<text class="muted" x="34" y="1005">Source: GitHub public profile &amp; contribution calendar</text><text class="muted" x="926" y="1005" text-anchor="end">UPDATED {escape(stamp)}</text>',
                '<line x1="34" y1="1022" x2="926" y2="1022" stroke="#26312A"/>',
                '<text x="34" y="1040" font-size="11" fill="#65736A" letter-spacing="1.2">NO RANKINGS. NO GUESSES. JUST THE WORK.</text>',
                '<text x="926" y="1040" text-anchor="end" font-size="11" fill="#65736A">github.com/s-inbarasan</text></svg>',
            ])
            return "".join(pieces)

        # Narrow-screen variant: single-column cards, larger type and a compact heatmap.
        pieces = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
            '<title id="title">GitHub Wrapped — s-inbarasan (mobile)</title>',
            '<desc id="desc">Mobile layout of live GitHub statistics and contribution activity.</desc>',
            '<metadata id="wrapped-fingerprint">' + fingerprint + '</metadata>',
            defs, style,
            f'<rect width="{width}" height="{height}" rx="26" fill="url(#bg)"/><rect x="1" y="1" width="{width-2}" height="{height-2}" rx="25" fill="none" stroke="#26312A"/>',
            '<rect x="28" y="28" width="5" height="58" rx="2.5" fill="#C8FF45"/>',
            '<text x="48" y="48" class="eyebrow" font-size="17">GITHUB WRAPPED / 2026</text>',
            '<text x="48" y="112" class="name" font-size="58">INBARASAN</text>',
            '<text x="50" y="148" class="handle" font-size="21">@s-inbarasan · ECE STUDENT</text>',
            '<text x="28" y="208" class="section" font-size="19">THE YEAR IN NUMBERS</text>',
            card(28,230,"CONTRIBUTIONS · LAST 365 DAYS",f"{total_contributions:,}","#C8FF45","Public GitHub contribution calendar",664,160,58),
            card(28,410,"CURRENT STREAK",f"{current_streak} days","#FF4FA3",f"Longest streak: {longest_streak} days",664,160,58),
            card(28,590,"BEST MONTH",best_month_label,"#BFA5FF",best_month_detail,664,160,54),
            card(28,770,"BEST DAY",best_day_label,"#FF7138",best_day_detail,664,160,54),
            '<text class="section" x="28" y="980" font-size="19">REPOSITORY FOOTPRINT</text>',
        ]
        for i, (label, value) in enumerate(repo_rows):
            x = 28 + (i % 2) * 340
            y = 1002 + (i // 2) * 110
            pieces.append(
                f'<rect x="{x}" y="{y}" width="324" height="92" rx="16" fill="#111613" stroke="#28332B"/>'
                f'<text class="label" x="{x+18}" y="{y+30}" font-size="12">{escape(label)}</text>'
                f'<text x="{x+18}" y="{y+72}" font-size="36" font-weight="850" fill="#F4F7F4">{value:,}</text>'
            )
        pieces.extend([
            '<text class="section" x="28" y="1248" font-size="19">LANGUAGE MIX</text>',
            '<rect x="28" y="1270" width="664" height="16" rx="8" fill="#202A23"/>',
            f'<clipPath id="languageClipMobile"><rect x="28" y="1270" width="664" height="16" rx="8"/></clipPath>',
        ])
        mobile_cursor = 28
        for index, (name, count) in enumerate(top_languages):
            seg_width = 664 * count / total_bytes
            pieces.append(f'<rect x="{mobile_cursor:.2f}" y="1270" width="{seg_width:.2f}" height="16" fill="{palette[index % len(palette)]}" clip-path="url(#languageClipMobile)"/>')
            mobile_cursor += seg_width
        for index, (name, count) in enumerate(top_languages):
            y = 1320 + index * 30
            pct = count / language_total * 100 if language_total else 0
            pieces.append(f'<circle cx="34" cy="{y-5}" r="6" fill="{palette[index % len(palette)]}"/><text class="legend" x="52" y="{y}" font-size="17">{escape(name)}</text><text class="muted" x="690" y="{y}" text-anchor="end" font-size="16">{pct:.1f}%</text>')
        pieces.extend([
            '<text class="section" x="28" y="1460" font-size="19">CONTRIBUTION ACTIVITY · 365 DAYS</text>',
            f'<g transform="translate(0 1480)">{mobile_heat_markup}</g>',
            f'<text class="muted" x="28" y="1640" font-size="15">UPDATED {escape(stamp)}</text>',
            '<text x="28" y="1680" font-size="14" fill="#65736A" letter-spacing="1">NO RANKINGS. NO GUESSES. JUST THE WORK.</text></svg>',
        ])
        return "".join(pieces)

    os.makedirs("images", exist_ok=True)
    with open("images/github-wrapped.svg", "w", encoding="utf-8") as output:
        output.write(render_dashboard(960, 1050, mobile=False))
    with open("images/github-wrapped-mobile.svg", "w", encoding="utf-8") as output:
        output.write(render_dashboard(720, 1700, mobile=True))


if __name__ == "__main__":
    generate_banner()
    generate_stats()
