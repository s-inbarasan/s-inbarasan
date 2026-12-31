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
    """Render a restrained, responsive analytics panel with consistent real metrics."""
    palette = ["#B8F36B", "#8FA89A", "#B9C4BE", "#6E8277", "#D5DDD7"]
    best_month = metrics["best_month"]
    best_day = metrics["best_day"]
    month_label = datetime.strptime(best_month[0], "%Y-%m").strftime("%b %Y") if best_month else "—"
    stamp = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")

    payload = {
        "metrics": {key: value for key, value in metrics.items() if key not in ("best_day", "best_month")},
        "best_month": best_month,
        "best_day": best_day,
        "languages": top_languages,
        "language_total": language_total,
    }
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    style = """
    <style>
      text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
      .eyebrow{font-size:9px;font-weight:700;letter-spacing:1.7px;fill:#91A097}
      .metric-label{font-size:9px;font-weight:700;letter-spacing:1.2px;fill:#AAB7AF}
      .metric-value{font-size:29px;font-weight:760;letter-spacing:-1px;fill:#F0F4F0}
      .metric-detail{font-size:9px;font-weight:500;fill:#89978F}
      .section{font-size:9px;font-weight:700;letter-spacing:1.5px;fill:#AAB7AF}
      .submetric-label{font-size:8px;font-weight:700;letter-spacing:1px;fill:#89978F}
      .submetric-value{font-size:18px;font-weight:750;fill:#F0F4F0}
      .language{font-size:10px;font-weight:600;fill:#DDE5DE}
      .updated{font-size:8px;fill:#77857C;letter-spacing:.2px}
    </style>
    """
    background = (
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop stop-color="#111714"/><stop offset="1" stop-color="#090D0B"/>'
        '</linearGradient></defs>'
    )

    def metric_card(x, y, width, label, value, detail):
        return (
            f'<g><rect x="{x}" y="{y}" width="{width}" height="82" rx="11" '
            'fill="#141C17" stroke="#29372E"/>'
            f'<text class="metric-label" x="{x+14}" y="{y+21}">{escape(label)}</text>'
            f'<text class="metric-value" x="{x+14}" y="{y+54}">{escape(str(value))}</text>'
            f'<text class="metric-detail" x="{x+14}" y="{y+70}">{escape(detail)}</text></g>'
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
                    f'fill="{palette[index % len(palette)]}" clip-path="url(#{clip_id})"/>'
                )
            cursor += segment
        return "".join(parts)

    def desktop():
        width, height = 720, 326
        gap, card_w = 12, 165
        xs = [20 + i * (card_w + gap) for i in range(4)]
        cards = [
            ("PUBLIC REPOSITORIES", f'{metrics["repositories"]:,}', "owned by this account"),
            ("STARS EARNED", f'{metrics["stars"]:,}', "on original repositories"),
            ("FORKS", f'{metrics["forks"]:,}', "of original repositories"),
            ("FOLLOWERS", f'{metrics["followers"]:,}', "public profile"),
        ]
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
            '<title id="title">GitHub profile analytics</title>',
            '<desc id="desc">Live-generated repository totals, stars, forks, followers, contribution activity and language distribution.</desc>',
            f'<metadata id="stats-fingerprint">{fingerprint}</metadata>',
            background, style,
            f'<rect width="{width}" height="{height}" rx="16" fill="url(#bg)"/>',
            '<text class="eyebrow" x="20" y="22">PROFILE ANALYTICS</text>',
            '<circle cx="688" cy="18" r="3" fill="#B8F36B"/>',
            '<text class="updated" x="678" y="22" text-anchor="end">LIVE DATA SNAPSHOT</text>',
        ]
        for x, (label, value, detail) in zip(xs, cards):
            parts.append(metric_card(x, 34, card_w, label, value, detail))

        parts.extend([
            '<rect x="20" y="130" width="680" height="70" rx="11" fill="#111915" stroke="#29372E"/>',
            '<text class="section" x="34" y="150">CONTRIBUTION ACTIVITY · LAST 365 DAYS</text>',
            f'<text class="submetric-value" x="34" y="181">{metrics["total_contributions"]:,}</text>',
            '<text class="submetric-label" x="34" y="193">TOTAL CONTRIBUTIONS</text>',
            '<line x1="250" y1="145" x2="250" y2="187" stroke="#2B382F"/>',
            '<text class="submetric-label" x="270" y="155">CURRENT STREAK</text>',
            f'<text class="submetric-value" x="270" y="181">{metrics["current_streak"]} {"day" if metrics["current_streak"] == 1 else "days"}</text>',
            '<line x1="455" y1="145" x2="455" y2="187" stroke="#2B382F"/>',
            '<text class="submetric-label" x="475" y="155">LONGEST STREAK · 365D</text>',
            f'<text class="submetric-value" x="475" y="181">{metrics["longest_streak"]} days</text>',
            '<text class="section" x="20" y="224">LANGUAGE DISTRIBUTION</text>',
            language_bar(20, 235, 680, 8, "languageClip"),
        ])
        # A restrained single-line legend; preserve the complete language names where possible.
        for index, (name, count) in enumerate(top_languages):
            x = 20 + index * 136
            pct = count / language_total * 100 if language_total else 0
            label = name if len(name) <= 13 else name[:12] + "…"
            parts.append(
                f'<circle cx="{x+4}" cy="267" r="3.5" fill="{palette[index % len(palette)]}"/>'
                f'<text class="language" x="{x+13}" y="271">{escape(label)} {pct:.1f}%</text>'
            )
        parts.append(f'<text class="updated" x="700" y="306" text-anchor="end">UPDATED {escape(stamp)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    def mobile():
        width, height = 360, 430
        cards = [
            ("REPOSITORIES", f'{metrics["repositories"]:,}', "public projects"),
            ("STARS", f'{metrics["stars"]:,}', "on original repos"),
            ("FORKS", f'{metrics["forks"]:,}', "of original repos"),
            ("FOLLOWERS", f'{metrics["followers"]:,}', "public profile"),
        ]
        positions = [(18, 36), (188, 36), (18, 126), (188, 126)]
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
            '<title id="title">GitHub profile analytics</title>',
            '<desc id="desc">Live-generated repository totals, stars, forks, followers, contribution activity and language distribution.</desc>',
            f'<metadata id="stats-fingerprint">{fingerprint}</metadata>',
            background, style,
            f'<rect width="{width}" height="{height}" rx="16" fill="url(#bg)"/>',
            '<text class="eyebrow" x="18" y="22">PROFILE ANALYTICS</text>',
            '<circle cx="338" cy="18" r="3" fill="#B8F36B"/>',
        ]
        for (label, value, detail), (x, y) in zip(cards, positions):
            parts.append(
                f'<g><rect x="{x}" y="{y}" width="154" height="78" rx="11" fill="#141C17" stroke="#29372E"/>'
                f'<text class="metric-label" x="{x+12}" y="{y+20}">{escape(label)}</text>'
                f'<text class="metric-value" x="{x+12}" y="{y+50}">{escape(value)}</text>'
                f'<text class="metric-detail" x="{x+12}" y="{y+66}">{escape(detail)}</text></g>'
            )
        parts.extend([
            '<rect x="18" y="216" width="324" height="82" rx="11" fill="#111915" stroke="#29372E"/>',
            '<text class="section" x="30" y="236">CONTRIBUTIONS · LAST 365 DAYS</text>',
            f'<text class="submetric-value" x="30" y="265">{metrics["total_contributions"]:,}</text>',
            '<text class="submetric-label" x="30" y="282">TOTAL</text>',
            '<line x1="180" y1="244" x2="180" y2="284" stroke="#2B382F"/>',
            '<text class="submetric-label" x="198" y="249">CURRENT / BEST STREAK</text>',
            f'<text class="submetric-value" x="198" y="275">{metrics["current_streak"]} / {metrics["longest_streak"]}d</text>',
            '<text class="section" x="18" y="321">LANGUAGES</text>',
            language_bar(18, 332, 324, 8, "mobileLanguageClip"),
        ])
        for index, (name, count) in enumerate(top_languages):
            col, row = index % 2, index // 2
            x, y = 18 + col * 170, 361 + row * 21
            pct = count / language_total * 100 if language_total else 0
            label = name if len(name) <= 13 else name[:12] + "…"
            parts.append(
                f'<circle cx="{x+4}" cy="{y-3}" r="3.5" fill="{palette[index % len(palette)]}"/>'
                f'<text class="language" x="{x+13}" y="{y}">{escape(label)} {pct:.1f}%</text>'
            )
        parts.append(f'<text class="updated" x="342" y="416" text-anchor="end">UPDATED {escape(stamp)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    os.makedirs("images", exist_ok=True)
    with open("images/github-stats.svg", "w", encoding="utf-8") as output:
        output.write(desktop())
    with open("images/github-stats-mobile.svg", "w", encoding="utf-8") as output:
        output.write(mobile())


if __name__ == "__main__":
    import sys
    if "--stats-only" not in sys.argv:
        generate_banner()
    generate_stats()
