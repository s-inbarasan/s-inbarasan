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
    """Render a small, wrapper-inspired stats panel with no in-image title or oversized blocks."""
    palette = ["#C8FF45", "#FF4FA3", "#BFA5FF", "#FF7138", "#56B8FF"]
    best_month = metrics["best_month"]
    best_day = metrics["best_day"]
    month_label = datetime.strptime(best_month[0], "%Y-%m").strftime("%b") if best_month else "—"
    best_day_label = datetime.strptime(best_day["date"], "%Y-%m-%d").strftime("%a") if best_day else "—"
    stamp = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")

    payload = {
        "metrics": {key: value for key, value in metrics.items() if key not in ("best_day", "best_month")},
        "best_month": best_month,
        "best_day": best_day,
        "languages": top_languages,
        "language_total": language_total,
    }
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")).hexdigest()
    old_path = "images/github-stats.svg"
    if os.path.exists(old_path):
        with open(old_path, "r", encoding="utf-8") as old_file:
            old_svg = old_file.read()
        old_fingerprint = re.search(r'<metadata id="stats-fingerprint">([0-9a-f]{64})</metadata>', old_svg)
        old_stamp = re.search(r'<text class="updated"[^>]*>(.*?)</text>', old_svg)
        if old_fingerprint and old_fingerprint.group(1) == fingerprint and old_stamp:
            stamp = old_stamp.group(1)

    style = """
    <style>
      text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
      .label{font-size:9px;font-weight:750;letter-spacing:1.35px;fill:#10120E}
      .detail{font-size:9px;font-weight:550;fill:#252820}
      .micro-label{font-size:8px;font-weight:700;letter-spacing:1.15px;fill:#AEB8AE}
      .micro-value{font-size:19px;font-weight:850;letter-spacing:-.5px;fill:#F5F7F3}
      .language{font-size:10px;font-weight:650;fill:#E9EEE8}
      .updated{font-size:8px;fill:#778178;letter-spacing:.25px}
    </style>
    """
    defs = '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#10110F"/><stop offset="1" stop-color="#080908"/></linearGradient><clipPath id="languageBar"><rect x="20" y="273" width="680" height="8" rx="4"/></clipPath></defs>'

    def stat_card(x, y, title, value, detail, color, mobile=False):
        w, h = (154, 72) if mobile else (330, 84)
        label_x, label_y = x + (13 if mobile else 16), y + (19 if mobile else 21)
        value_y = y + (52 if mobile else 59)
        value_size = 26 if mobile else 34
        detail_y = y + (65 if mobile else 74)
        detail_size = 8 if mobile else 9
        return (
            f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="13" fill="{color}"/>'
            f'<text class="label" x="{label_x}" y="{label_y}">{escape(title)}</text>'
            f'<text x="{label_x}" y="{value_y}" font-size="{value_size}" font-weight="900" letter-spacing="-1.2" fill="#080A08">{escape(str(value))}</text>'
            f'<text x="{label_x}" y="{detail_y}" font-size="{detail_size}" font-weight="600" fill="#252820">{escape(detail)}</text></g>'
        )

    def language_segments(x, y, width, height, clip_id):
        parts = [f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{height/2}" fill="#252B26"/>']
        cursor = x
        for index, (_, count) in enumerate(top_languages):
            segment = width * count / language_total if language_total else 0
            if segment > 0:
                parts.append(f'<rect x="{cursor:.2f}" y="{y}" width="{segment:.2f}" height="{height}" fill="{palette[index % len(palette)]}" clip-path="url(#{clip_id})"/>')
            cursor += segment
        return "".join(parts)

    def build_desktop():
        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="340" viewBox="0 0 720 340" role="img" aria-labelledby="title desc">',
            '<title id="title">GitHub profile statistics</title>',
            '<desc id="desc">Compact automatically refreshed repository, activity and language statistics.</desc>',
            f'<metadata id="stats-fingerprint">{fingerprint}</metadata>',
            defs, style,
            '<rect width="720" height="340" rx="18" fill="url(#bg)"/>',
            stat_card(20, 18, "REPOSITORIES", f'{metrics["repositories"]:,}', "public projects", "#C8FF45"),
            stat_card(370, 18, "STARS", f'{metrics["stars"]:,}', "on original repositories", "#FF4FA3"),
            stat_card(20, 112, "FORKS", f'{metrics["forks"]:,}', "across original repositories", "#BFA5FF"),
            stat_card(370, 112, "FOLLOWERS", f'{metrics["followers"]:,}', "public profile", "#FF7138"),
            '<g>',
            '<rect x="20" y="208" width="218" height="48" rx="10" fill="#171F19" stroke="#29372C"/>',
            '<rect x="251" y="208" width="218" height="48" rx="10" fill="#211B2B" stroke="#382D45"/>',
            '<rect x="482" y="208" width="218" height="48" rx="10" fill="#261B16" stroke="#443027"/>',
            f'<text class="micro-label" x="32" y="224">STREAK · NOW / BEST</text><text class="micro-value" x="32" y="246">{metrics["current_streak"]} / {metrics["longest_streak"]}d</text>',
            f'<text class="micro-label" x="263" y="224">BEST MONTH</text><text class="micro-value" x="263" y="246">{escape(month_label)}</text>',
            f'<text class="micro-label" x="494" y="224">BEST DAY</text><text class="micro-value" x="494" y="246">{escape(best_day_label)}</text>',
            '</g>',
            '<text class="micro-label" x="20" y="269">LANGUAGES</text>',
            '<defs><clipPath id="languageBar"><rect x="20" y="273" width="680" height="8" rx="4"/></clipPath></defs>',
            language_segments(20, 273, 680, 8, "languageBar"),
        ]
        # A single concise legend row; long names are safely truncated to keep the layout bounded.
        for index, (name, count) in enumerate(top_languages):
            col = index
            x = 20 + col * 136
            pct = count / language_total * 100 if language_total else 0
            label = name if len(name) <= 12 else name[:11] + "…"
            parts.append(f'<rect x="{x}" y="298" width="7" height="7" rx="2" fill="{palette[index % len(palette)]}"/><text class="language" x="{x+12}" y="305">{escape(label)} {pct:.1f}%</text>')
        parts.append(f'<text class="updated" x="700" y="326" text-anchor="end">UPDATED {escape(stamp)}</text>')
        parts.append('</svg>')
        return "".join(parts)

    def build_mobile():
        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="360" height="390" viewBox="0 0 360 390" role="img" aria-labelledby="title desc">',
            '<title id="title">GitHub profile statistics</title>',
            '<desc id="desc">Compact automatically refreshed repository, activity and language statistics.</desc>',
            f'<metadata id="stats-fingerprint">{fingerprint}</metadata>',
            '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#10110F"/><stop offset="1" stop-color="#080908"/></linearGradient></defs>',
            style,
            '<rect width="360" height="390" rx="16" fill="url(#bg)"/>',
            stat_card(18, 16, "REPOSITORIES", f'{metrics["repositories"]:,}', "public projects", "#C8FF45", True),
            stat_card(188, 16, "STARS", f'{metrics["stars"]:,}', "original repos", "#FF4FA3", True),
            stat_card(18, 98, "FORKS", f'{metrics["forks"]:,}', "original repos", "#BFA5FF", True),
            stat_card(188, 98, "FOLLOWERS", f'{metrics["followers"]:,}', "public profile", "#FF7138", True),
            '<rect x="18" y="180" width="102" height="49" rx="9" fill="#171F19" stroke="#29372C"/>',
            '<rect x="129" y="180" width="102" height="49" rx="9" fill="#211B2B" stroke="#382D45"/>',
            '<rect x="240" y="180" width="102" height="49" rx="9" fill="#261B16" stroke="#443027"/>',
            f'<text class="micro-label" x="26" y="194">STREAK</text><text x="26" y="218" font-size="16" font-weight="850" fill="#F5F7F3">{metrics["current_streak"]}/{metrics["longest_streak"]}d</text>',
            f'<text class="micro-label" x="137" y="194">BEST MONTH</text><text x="137" y="218" font-size="16" font-weight="850" fill="#F5F7F3">{escape(month_label)}</text>',
            f'<text class="micro-label" x="248" y="194">BEST DAY</text><text x="248" y="218" font-size="16" font-weight="850" fill="#F5F7F3">{escape(best_day_label)}</text>',
            '<text class="micro-label" x="18" y="251">LANGUAGES</text>',
            '<defs><clipPath id="mobileLanguageBar"><rect x="18" y="258" width="324" height="8" rx="4"/></clipPath></defs>',
            language_segments(18, 258, 324, 8, "mobileLanguageBar"),
        ]
        for index, (name, count) in enumerate(top_languages):
            col, row = index % 2, index // 2
            x, y = 18 + col * 170, 291 + row * 23
            pct = count / language_total * 100 if language_total else 0
            label = name if len(name) <= 13 else name[:12] + "…"
            parts.append(f'<rect x="{x}" y="{y-7}" width="7" height="7" rx="2" fill="{palette[index % len(palette)]}"/><text class="language" x="{x+12}" y="{y}">{escape(label)} {pct:.1f}%</text>')
        parts.append(f'<text class="updated" x="342" y="374" text-anchor="end">UPDATED {escape(stamp)}</text>')
        parts.append('</svg>')
        return "".join(parts)

    os.makedirs("images", exist_ok=True)
    with open("images/github-stats.svg", "w", encoding="utf-8") as output:
        output.write(build_desktop())
    with open("images/github-stats-mobile.svg", "w", encoding="utf-8") as output:
        output.write(build_mobile())


if __name__ == "__main__":
    generate_banner()
    generate_stats()
