import hashlib
import json
import os
import re
import time
import urllib.error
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



def graphql_json(payload, attempts=4):
    """Call GitHub GraphQL with bounded retries for transient/network/rate-limit failures."""
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN is missing; configure the repository Actions token.")
    body = json.dumps(payload).encode("utf-8")
    last_error = None
    for attempt in range(attempts):
        request = urllib.request.Request(
            "https://api.github.com/graphql",
            data=body,
            headers={
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "Authorization": f"Bearer {TOKEN}",
                "User-Agent": "profile-stats-generator",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                result = json.load(response)
            errors = result.get("errors") or []
            if errors:
                message = "; ".join(str(error.get("message", error)) for error in errors)
                retryable = any(
                    any(word in message.lower() for word in ("rate limit", "secondary rate", "temporarily unavailable", "internal server"))
                    for _ in errors
                )
                if retryable and attempt < attempts - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise RuntimeError(f"GitHub GraphQL returned errors: {message}")
            if not result.get("data", {}).get("user"):
                raise RuntimeError("GitHub GraphQL returned no user data; check the username and token permissions.")
            return result
        except urllib.error.HTTPError as exc:
            last_error = exc
            retryable = exc.code in (403, 429) or 500 <= exc.code < 600
            if not retryable or attempt == attempts - 1:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
                raise RuntimeError(f"GitHub API HTTP {exc.code}: {detail}") from exc
            retry_after = exc.headers.get("Retry-After")
            delay = min(30, int(retry_after)) if retry_after and retry_after.isdigit() else 2 ** attempt
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt == attempts - 1:
                raise RuntimeError(f"GitHub API request failed after {attempts} attempts: {exc}") from exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"GitHub API request failed: {last_error}")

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
    """Fetch complete public-profile data, then atomically render compact stats assets."""
    graphql_query = """
    query($login: String!, $from: DateTime!, $to: DateTime!, $after: String) {
      user(login: $login) {
        followers(first: 1) { totalCount }
        repositories(affiliations: [OWNER], privacy: PUBLIC, first: 100, after: $after) {
          totalCount
          pageInfo { hasNextPage endCursor }
          nodes {
            isFork
            stargazerCount
            forkCount
            languages(first: 100) { edges { size node { name } } }
          }
        }
        contributionsCollection(from: $from, to: $to) {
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
    all_repos, after, user_data, collection = [], None, None, None
    seen_cursors = set()

    while True:
        result = graphql_json({
            "query": graphql_query,
            "variables": {"login": USERNAME, "from": from_date, "to": to_date, "after": after},
        })
        user_data = result["data"]["user"]
        repo_connection = user_data.get("repositories") or {}
        all_repos.extend(repo_connection.get("nodes") or [])
        collection = user_data.get("contributionsCollection") or {}
        page = repo_connection.get("pageInfo") or {}
        if not page.get("hasNextPage"):
            break
        next_cursor = page.get("endCursor")
        if not next_cursor or next_cursor in seen_cursors:
            raise RuntimeError("GitHub repository pagination returned a missing or repeated cursor.")
        seen_cursors.add(next_cursor)
        after = next_cursor

    if user_data is None or collection is None:
        raise RuntimeError("GitHub returned an incomplete profile response.")

    original_repos = [repo for repo in all_repos if not repo.get("isFork", False)]
    stars = sum(int(repo.get("stargazerCount") or 0) for repo in original_repos)
    forks = sum(int(repo.get("forkCount") or 0) for repo in original_repos)
    languages = Counter()
    for repo in original_repos:
        for edge in (repo.get("languages") or {}).get("edges", []):
            node = edge.get("node") or {}
            name = node.get("name")
            size = int(edge.get("size") or 0)
            if name and size > 0:
                languages[name] += size

    calendar = collection.get("contributionCalendar") or {}
    days = [day for week in (calendar.get("weeks") or []) for day in (week.get("contributionDays") or [])]
    total_contributions = int(calendar.get("totalContributions") or 0)

    current_streak = 0
    for day in reversed(days):
        day_date = datetime.strptime(day["date"], "%Y-%m-%d").date()
        if int(day.get("contributionCount") or 0) > 0:
            current_streak += 1
        elif day_date == now.date():
            continue
        else:
            break
    longest_streak, running = 0, 0
    for day in days:
        running = running + 1 if int(day.get("contributionCount") or 0) > 0 else 0
        longest_streak = max(longest_streak, running)

    month_totals = Counter()
    best_day = None
    for day in days:
        count = int(day.get("contributionCount") or 0)
        month_totals[day["date"][:7]] += count
        if count > 0 and (best_day is None or count > int(best_day.get("contributionCount") or 0)):
            best_day = day
    best_month = month_totals.most_common(1)[0] if month_totals and month_totals.most_common(1)[0][1] > 0 else None

    # Show the four leading languages plus an "Other" segment so the bar always totals 100%.
    leading_languages = languages.most_common(4)
    other_bytes = sum(count for _, count in languages.most_common()[4:])
    top_languages = leading_languages + ([("Other", other_bytes)] if other_bytes else [])
    language_total = sum(languages.values())

    metrics = {
        "repositories": int((user_data.get("repositories") or {}).get("totalCount") or 0),
        "stars": stars,
        "forks": forks,
        "followers": int((user_data.get("followers") or {}).get("totalCount") or 0),
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "best_month": best_month,
        "best_day": best_day,
        "total_contributions": total_contributions,
    }
    generate_compact_stats(metrics, top_languages, language_total)


def generate_compact_stats(metrics, top_languages, language_total):
    """Render spacious desktop/mobile dashboards with non-overlapping fixed geometry."""
    # Match GitHub Linguist's language colors; keep the aggregated remainder neutral.
    language_colors = {
        "1C Enterprise": "#814CCC", "Assembly": "#6E4C13", "C": "#555555",
        "C#": "#178600", "C++": "#f34b7d", "CMake": "#DA3434",
        "CSS": "#663399", "Dart": "#00B4AB", "Dockerfile": "#384d54",
        "Elixir": "#6e4a7e", "Go": "#00ADD8", "HCL": "#844FBA",
        "HTML": "#e34c26", "Java": "#b07219", "JavaScript": "#f1e05a",
        "Jupyter Notebook": "#DA5B0B", "Kotlin": "#A97BFF", "Lua": "#000080",
        "Makefile": "#427819", "Markdown": "#083fa1", "Objective-C": "#438eff",
        "Perl": "#0298c3", "PHP": "#4F5D95", "PowerShell": "#012456",
        "Python": "#3572A5", "R": "#198CE7", "Ruby": "#701516",
        "Rust": "#dea584", "Scala": "#c22d40", "SCSS": "#c6538c",
        "Shell": "#89e051", "Svelte": "#ff3e00", "Swift": "#F05138",
        "TypeScript": "#3178c6", "Vue": "#41b883",
    }
    fallback_colors = ["#8B5CF6", "#06B6D4", "#E3B341", "#F778BA", "#A5D6FF", "#7EE787"]
    def color_for_language(name, index):
        if name == "Other":
            return "#8B949E"
        if name in language_colors:
            return language_colors[name]
        digest = hashlib.sha256(name.encode("utf-8")).digest()
        return fallback_colors[digest[0] % len(fallback_colors)]

    stamp = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")
    payload = {
        "metrics": {key: value for key, value in metrics.items() if key not in ("best_day", "best_month")},
        "best_month": metrics["best_month"],
        "best_day": metrics["best_day"],
        "languages": top_languages,
        "language_total": language_total,
    }
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    style = """
    <style>
      text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
      .eyebrow{font-size:11px;font-weight:700;letter-spacing:2px;fill:#AAB7AF}
      .metric-label{font-size:10px;font-weight:700;letter-spacing:1.1px;fill:#AAB7AF}
      .metric-value{font-size:34px;font-weight:760;letter-spacing:-1px;fill:#F0F4F0}
      .metric-detail{font-size:10px;font-weight:500;fill:#89978F}
      .section{font-size:11px;font-weight:700;letter-spacing:1.5px;fill:#AAB7AF}
      .submetric-label{font-size:9px;font-weight:700;letter-spacing:.8px;fill:#89978F}
      .submetric-value{font-size:23px;font-weight:750;fill:#F0F4F0}
      .language{font-size:11px;font-weight:600;fill:#DDE5DE}
      .updated{font-size:9px;fill:#77857C;letter-spacing:.2px}
    </style>
    """
    defs = (
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop stop-color="#111714"/><stop offset="1" stop-color="#090D0B"/>'
        '</linearGradient></defs>'
    )

    def language_bar(x, y, width, height, clip_id):
        parts = [
            f'<defs><clipPath id="{clip_id}"><rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{height/2}"/></clipPath></defs>',
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{height/2}" fill="#26322A"/>'
        ]
        cursor = x
        for index, (_, count) in enumerate(top_languages):
            segment = width * count / language_total if language_total else 0
            if segment > 0:
                parts.append(
                    f'<rect x="{cursor:.2f}" y="{y}" width="{segment:.2f}" height="{height}" '
                    f'fill="{color_for_language(top_languages[index][0], index)}" clip-path="url(#{clip_id})"/>'
                )
            cursor += segment
        return "".join(parts)

    def metric_card(x, y, width, height, label, value, detail, mobile=False):
        label_size = 9 if mobile else 10
        value_size = 29 if mobile else 34
        detail_size = 9 if mobile else 10
        return (
            f'<g><rect x="{x}" y="{y}" width="{width}" height="{height}" rx="13" '
            'fill="#141C17" stroke="#29372E"/>'
            f'<text x="{x+16}" y="{y+23}" font-size="{label_size}" font-weight="700" '
            f'letter-spacing="1" fill="#AAB7AF">{escape(label)}</text>'
            f'<text x="{x+16}" y="{y+61}" font-size="{value_size}" font-weight="760" '
            f'letter-spacing="-1" fill="#F0F4F0">{escape(str(value))}</text>'
            f'<text x="{x+16}" y="{y+height-12}" font-size="{detail_size}" '
            f'font-weight="500" fill="#89978F">{escape(detail)}</text></g>'
        )

    def desktop():
        width, height = 900, 420
        margin, gap = 24, 14
        card_w = (width - 2 * margin - 3 * gap) / 4
        cards = [
            ("PUBLIC REPOSITORIES", f'{metrics["repositories"]:,}', "Owned by this account"),
            ("STARS EARNED", f'{metrics["stars"]:,}', "On original repositories"),
            ("FORKS", f'{metrics["forks"]:,}', "On original repositories"),
            ("FOLLOWERS", f'{metrics["followers"]:,}', "Public profile"),
        ]
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
            '<title id="title">GitHub profile analytics</title>',
            '<desc id="desc">GitHub profile metrics, contribution activity and programming language distribution.</desc>',
            f'<metadata id="stats-fingerprint">{fingerprint}</metadata>',
            defs, style,
            f'<rect width="{width}" height="{height}" rx="18" fill="url(#bg)"/>',
            '<text class="eyebrow" x="24" y="32">GITHUB PROFILE / ANALYTICS</text>',
            '<circle cx="872" cy="28" r="4" fill="#B8F36B"/>',
        ]
        for i, (label, value, detail) in enumerate(cards):
            x = margin + i * (card_w + gap)
            parts.append(metric_card(x, 52, card_w, 100, label, value, detail))

        parts.extend([
            '<rect x="24" y="170" width="852" height="104" rx="13" fill="#111915" stroke="#29372E"/>',
            '<text class="section" x="44" y="195">CONTRIBUTION</text>',
            '<text class="submetric-label" x="44" y="218">LAST 365 DAYS</text>',
            f'<text class="submetric-value" x="44" y="251">{metrics["total_contributions"]:,}</text>',
            '<line x1="330" y1="190" x2="330" y2="254" stroke="#2B382F"/>',
            '<text class="submetric-label" x="360" y="218">CURRENT STREAK</text>',
            f'<text class="submetric-value" x="360" y="251">{metrics["current_streak"]} {"day" if metrics["current_streak"] == 1 else "days"}</text>',
            '<line x1="610" y1="190" x2="610" y2="254" stroke="#2B382F"/>',
            '<text class="submetric-label" x="640" y="218">LONGEST STREAK · 365 DAYS</text>',
            f'<text class="submetric-value" x="640" y="251">{metrics["longest_streak"]} days</text>',
            '<text class="section" x="24" y="310">LANGUAGE DISTRIBUTION</text>',
            language_bar(24, 324, 852, 10, "desktopLanguageClip"),
        ])
        # Five equal legend slots: each label stays within its own slot.
        slot = 852 / max(1, len(top_languages))
        for i, (name, count) in enumerate(top_languages):
            x = margin + i * slot
            pct = count / language_total * 100 if language_total else 0
            parts.append(
                f'<circle cx="{x+5}" cy="357" r="4" fill="{color_for_language(name, i)}"/>'
                f'<text class="language" x="{x+17}" y="361">{escape(name)} · {pct:.1f}%</text>'
            )
        parts.append(f'<text class="updated" x="876" y="398" text-anchor="end">DATA REFRESHED {escape(stamp)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    def mobile():
        width, height = 390, 570
        cards = [
            ("REPOSITORIES", f'{metrics["repositories"]:,}', "Public projects"),
            ("STARS", f'{metrics["stars"]:,}', "On original repos"),
            ("FORKS", f'{metrics["forks"]:,}', "On original repos"),
            ("FOLLOWERS", f'{metrics["followers"]:,}', "Public profile"),
        ]
        positions = [(20, 52), (202, 52), (20, 150), (202, 150)]
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
            '<title id="title">GitHub profile analytics</title>',
            '<desc id="desc">GitHub profile metrics, contribution activity and programming language distribution.</desc>',
            f'<metadata id="stats-fingerprint">{fingerprint}</metadata>',
            defs, style,
            f'<rect width="{width}" height="{height}" rx="18" fill="url(#bg)"/>',
            '<text class="eyebrow" x="20" y="30">GITHUB PROFILE / ANALYTICS</text>',
            '<circle cx="366" cy="26" r="4" fill="#B8F36B"/>',
        ]
        for (label, value, detail), (x, y) in zip(cards, positions):
            parts.append(metric_card(x, y, 168, 84, label, value, detail, mobile=True))

        parts.extend([
            '<rect x="20" y="252" width="350" height="112" rx="13" fill="#111915" stroke="#29372E"/>',
            '<text class="section" x="36" y="276">CONTRIBUTION</text>',
            '<line x1="36" y1="290" x2="354" y2="290" stroke="#29372E"/>',
            '<text class="submetric-label" x="36" y="310">365-DAY TOTAL</text>',
            f'<text x="36" y="341" font-size="22" font-weight="750" fill="#F0F4F0">{metrics["total_contributions"]:,}</text>',
            '<text class="submetric-label" x="178" y="310">CURRENT STREAK</text>',
            f'<text x="178" y="341" font-size="20" font-weight="750" fill="#F0F4F0">{metrics["current_streak"]}d</text>',
            '<text class="submetric-label" x="278" y="310">BEST</text>',
            f'<text x="278" y="341" font-size="20" font-weight="750" fill="#F0F4F0">{metrics["longest_streak"]}d</text>',
            '<text class="section" x="20" y="397">LANGUAGE DISTRIBUTION</text>',
            language_bar(20, 411, 350, 9, "mobileLanguageClip"),
        ])
        for i, (name, count) in enumerate(top_languages):
            y = 445 + i * 22
            pct = count / language_total * 100 if language_total else 0
            parts.append(
                f'<circle cx="25" cy="{y-4}" r="4" fill="{color_for_language(name, i)}"/>'
                f'<text class="language" x="38" y="{y}">{escape(name)} · {pct:.1f}%</text>'
            )
        parts.append(f'<text class="updated" x="370" y="555" text-anchor="end">REFRESHED {escape(stamp)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    os.makedirs("images", exist_ok=True)
    for path, content in (
        ("images/github-stats.svg", desktop()),
        ("images/github-stats-mobile.svg", mobile()),
    ):
        temporary_path = path + ".tmp"
        with open(temporary_path, "w", encoding="utf-8") as output:
            output.write(content)
        os.replace(temporary_path, path)


if __name__ == "__main__":
    import sys
    if "--stats-only" not in sys.argv:
        generate_banner()
    generate_stats()
