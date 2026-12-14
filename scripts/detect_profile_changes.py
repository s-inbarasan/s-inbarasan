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
        body = response.read()
        if not body:
            return None
        return json.loads(body)


def current_fingerprint():
    # Match the renderer's GraphQL query and canonical data structure exactly.
    query = """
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
        result = request_json(
            "https://api.github.com/graphql",
            {
                "query": query,
                "variables": {
                    "login": USERNAME,
                    "from": from_date,
                    "to": to_date,
                    "after": after,
                },
            },
        )
        if result.get("errors") or not result.get("data", {}).get("user"):
            raise RuntimeError(f"GitHub GraphQL query failed: {result.get('errors', result)}")

        user_data = result["data"]["user"]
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

    contributions = sum((
        collection["totalCommitContributions"],
        collection["totalIssueContributions"],
        collection["totalPullRequestContributions"],
        collection["totalPullRequestReviewContributions"],
    ))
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
