"""Merge and publish the specifically approved game releases."""

import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request


REPOSITORY = "Bellatrix-Games/lazerus_the_academy_trials"
API = f"https://api.github.com/repos/{REPOSITORY}"
DECEMBER_SHA = "34dfc4b4ca2b76458b9507d8d5e019c75d163a09"
TOURNAMENT_SHA = "0fe3695d986e69fd2ba5004ccdc255666a721c56"
RELEASES = {
    "december": {
        "pr": 7,
        "head": DECEMBER_SHA,
        "original_base": "main",
        "tag": "2026-12-21",
        "release_id": 489401361,
        "scheduled": datetime.datetime(2026, 12, 22, 3, tzinfo=datetime.timezone.utc),
        "cron": "0 3 22 12 *",
    },
    "tournament": {
        "pr": 18,
        "head": TOURNAMENT_SHA,
        "original_base": "sprint-1-core-infrastructure",
        "tag": "2027-01-18",
        "scheduled": datetime.datetime(2027, 1, 19, 3, tzinfo=datetime.timezone.utc),
        "cron": "0 3 19 1 *",
    },
}


def api(path, method="GET", data=None, missing_ok=False):
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    body = json.dumps(data).encode() if data is not None else None
    request = urllib.request.Request(API + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        raise RuntimeError(f"GitHub API {method} {path} failed: HTTP {error.code}") from error


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def approved_pr(config):
    pr = api(f"/pulls/{config['pr']}")
    require(pr["head"]["sha"] == config["head"], "The approved PR head has changed.")
    require(pr["head"]["repo"]["full_name"] == REPOSITORY, "The PR head repository has changed.")
    require(pr["auto_merge"] is None, "The PR has an auto-merge request.")
    require(not pr["draft"], "The PR is a draft.")
    require(pr["state"] == "open" or pr["merged"], "The PR was closed without merging.")
    return pr


def check_statuses(head):
    status = api(f"/commits/{head}/status?per_page=100")
    require(status["total_count"] <= len(status["statuses"]), "Too many commit statuses to inspect.")
    require(all(item["state"] == "success" for item in status["statuses"]),
            "A commit status is pending or unsuccessful.")
    checks = api(f"/commits/{head}/check-runs?per_page=100")
    require(checks["total_count"] <= len(checks["check_runs"]), "Too many check runs to inspect.")
    require(all(item["status"] == "completed" and item["conclusion"] in ("success", "neutral", "skipped")
                for item in checks["check_runs"]), "A check is pending or unsuccessful.")


def tag_target(tag):
    ref = api(f"/git/ref/tags/{tag}", missing_ok=True)
    if ref is None:
        return None
    require(ref["object"]["type"] == "commit", "The release tag is not a lightweight commit tag.")
    return ref["object"]["sha"]


def release_record(config):
    if "release_id" in config:
        release = api(f"/releases/{config['release_id']}")
        require(release["tag_name"] == config["tag"], "The December draft tag has changed.")
        return release
    page = 1
    while True:
        releases = api(f"/releases?per_page=100&page={page}")
        matches = [release for release in releases if release["tag_name"] == config["tag"]]
        require(len(matches) <= 1, "Multiple releases use the tournament tag.")
        if matches:
            return matches[0]
        if len(releases) < 100:
            return None
        page += 1


def verified_merge(pr, config):
    require(pr["merged"] and pr["base"]["ref"] == "main", "The approved PR was not merged into main.")
    merge_sha = pr["merge_commit_sha"]
    require(isinstance(merge_sha, str) and len(merge_sha) == 40, "Missing merge commit SHA.")
    commit = api(f"/commits/{merge_sha}")
    require(len(commit["parents"]) == 2 and commit["parents"][1]["sha"] == config["head"],
            "The PR was not merged with its approved head as a merge-commit parent.")
    comparison = api(f"/compare/{merge_sha}...main")
    require(comparison["status"] in ("ahead", "identical"), "The merge is not present on main.")
    return merge_sha


def publish(config, merge_sha, release):
    tag_sha = tag_target(config["tag"])
    require(tag_sha is None or tag_sha == merge_sha, "The release tag points to another commit.")
    if release is not None and not release["draft"]:
        require(tag_sha == merge_sha, "The published release does not point to the approved merge.")
        print(f"Release {config['tag']} is already published at the approved merge.")
        return
    if release is not None:
        require(config["pr"] == 7, "An unexpected draft already uses the tournament tag.")
        api(f"/releases/{release['id']}", "PATCH",
            {"draft": False, "target_commitish": merge_sha})
    else:
        require(config["pr"] == 18, "The December draft is missing.")
        api("/releases", "POST", {
            "tag_name": config["tag"],
            "target_commitish": merge_sha,
            "name": "Lazerus: The Academy Trials - Tournament Update",
            "body": (
                "Enter the post-campaign tournament for escalating fights, rewards, and "
                "milestone Discord roles. Completed runs save to their own slot; "
                "interrupted runs cannot be resumed."
            ),
            "draft": False,
            "prerelease": False,
        })
    published = release_record(config)
    require(published is not None and not published["draft"] and tag_target(config["tag"]) == merge_sha,
            "Could not verify the published release and its tag.")
    print(f"Published {config['tag']} at {merge_sha}.")


def run(name):
    config = RELEASES[name]
    now = datetime.datetime.now(datetime.timezone.utc)
    require(now >= config["scheduled"], "The approved release time has not arrived.")
    pr = approved_pr(config)
    release = release_record(config)
    existing_tag = tag_target(config["tag"])
    if not pr["merged"]:
        require(release is None or release["draft"], "A release is already published for this tag.")
        require(existing_tag is None, "The release tag already exists.")
        if name == "december":
            require(release is not None, "The December draft is missing.")
        else:
            require(release is None, "A release already exists for the tournament tag.")
            december = approved_pr(RELEASES["december"])
            december_merge = verified_merge(december, RELEASES["december"])
            december_release = release_record(RELEASES["december"])
            require(not december_release["draft"]
                    and tag_target(RELEASES["december"]["tag"]) == december_merge,
                    "The December release has not been published at its approved merge.")
            require(pr["base"]["ref"] in (config["original_base"], "main"), "The tournament base changed.")
            if pr["base"]["ref"] != "main":
                api(f"/pulls/{config['pr']}", "PATCH", {"base": "main"})
                pr = approved_pr(config)
        for _ in range(10):
            if pr["mergeable_state"] != "unknown":
                break
            time.sleep(2)
            pr = approved_pr(config)
        require(pr["base"]["ref"] == "main", "The PR does not target main.")
        require(pr["mergeable_state"] == "clean", "The PR is not clean and ready to merge.")
        check_statuses(config["head"])
        api(f"/pulls/{config['pr']}/merge", "PUT",
            {"sha": config["head"], "merge_method": "merge"})
        pr = approved_pr(config)
    merge_sha = verified_merge(pr, config)
    publish(config, merge_sha, release)


def verify():
    repository = api("")
    require(repository.get("permissions", {}).get("push"), "The workflow token cannot write repository contents.")
    for name, config in RELEASES.items():
        pr = approved_pr(config)
        require(pr["state"] == "open" and pr["base"]["ref"] == config["original_base"],
                f"The {name} PR is not open against its expected base.")
        check_statuses(config["head"])
        release = release_record(config)
        require((name == "december" and release is not None and release["draft"])
                or (name == "tournament" and release is None), f"The {name} release state has changed.")
        require(tag_target(config["tag"]) is None, f"The {name} tag already exists.")
        print(f"{name}: approved PR, checks, release state, and tag verified.")


def main():
    event = os.environ["EVENT_NAME"]
    if event == "schedule":
        name = next((name for name, config in RELEASES.items()
                     if config["cron"] == os.environ.get("EVENT_SCHEDULE")), None)
        require(name is not None, "Unknown schedule.")
        if datetime.datetime.now(datetime.timezone.utc).date() != RELEASES[name]["scheduled"].date():
            print("This annual cron occurrence is outside the approved release date; skipping.")
            return
    else:
        require(event == "workflow_dispatch", "Unexpected workflow event.")
        name = os.environ.get("RELEASE")
        if name == "verify":
            verify()
            return
        require(name in RELEASES, "Unknown release.")
    run(name)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, urllib.error.URLError, KeyError, ValueError) as error:
        print(f"Release stopped: {error}", file=sys.stderr)
        sys.exit(1)
