#!/usr/bin/env python3
"""Detect changes to the metrics rendered in images/userstats.svg.

This performs a read-only snapshot check. It dispatches the renderer only when
the current public GitHub metrics differ from the fingerprint embedded in SVG.
"""
import hashlib
import json
import os
import re
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

USERNAME = "s-inbarasan"
API = "https://api.github.com"
TOKEN = os.environ["GITHUB_TOKEN"]
SVG_URL = (
    "https://raw.githubusercontent.com/"
    "s-inbarasan/s-inbarasan/main/images/userstats.svg"
)


def request_json(url, payload=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Authorization": f"Bearer {TOKEN}",
        "User-Agent": "profile-stats-change-detector",
    }
    data = None
    method = "GET"
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
        method = "POST"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def current_fingerprint():
    user = request_json(f"{API}/users/{USERNAME}")
    repos = []
    page = 1
    while True:
        batch = request_json(
            f"{API}/users/{USERNAME}/repos?type=owner&per_page=100&page={page}"
        )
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
            languages.update(request_json(repo["languages_url"]))

    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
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
    result = request_json(
        "https://api.github.com/graphql",
        {"query": query, "variables": {"login": USERNAME, "from": from_date, "to": to_date}},
    )
    if result.get("errors") or not result.get("data", {}).get("user"):
        raise RuntimeError(f"GitHub GraphQL query failed: {result.get('errors', result)}")
    collection = result["data"]["user"]["contributionsCollection"]
    contributions = sum((
        collection["totalCommitContributions"],
        collection["totalIssueContributions"],
        collection["totalPullRequestContributions"],
        collection["totalPullRequestReviewContributions"],
    ))

    metrics = [
        ("PUBLIC REPOSITORIES", user.get("public_repos", len(public_repos))),
        ("FOLLOWERS", user.get("followers", 0)),
        ("FOLLOWING", user.get("following", 0)),
        ("STARS ON OWN REPOS", stars),
        ("PUBLIC CONTRIBUTIONS · 365D", contributions),
        ("REPOS WITH CONTRIBUTIONS", collection["totalRepositoriesWithContributedCommits"]),
        ("FORKS OF OWN REPOS", forks),
        ("ORIGINAL PUBLIC REPOS", len(original_repos)),
    ]
    payload = {"metrics": metrics, "languages": sorted(languages.items())}
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def main():
    current = current_fingerprint()
    request = urllib.request.Request(SVG_URL, headers={"User-Agent": "profile-stats-change-detector"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            svg = response.read().decode("utf-8")
        match = re.search(
            r'<metadata id="profile-stats-fingerprint">([0-9a-f]{64})</metadata>',
            svg,
        )
        previous = match.group(1) if match else None
    except Exception:
        previous = None

    changed = current != previous
    print(f"Current stats fingerprint: {current}")
    print(f"Stored stats fingerprint:  {previous or 'missing'}")
    print("Relevant profile statistics changed." if changed else "No relevant statistics changed.")

    if changed:
        request_json(
            f"{API}/repos/{USERNAME}/{USERNAME}/dispatches",
            {"event_type": "profile-stats-changed", "client_payload": {"fingerprint": current}},
        )
        print("Dispatched profile-stats-changed event.")


if __name__ == "__main__":
    main()
