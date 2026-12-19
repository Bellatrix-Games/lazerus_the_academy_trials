import copy
import datetime
import unittest
from unittest.mock import patch

import scheduled_releases as scheduler


class FakeGitHub:
    def __init__(self):
        self.calls = []
        self.prs = {}
        self.releases = [{"id": 489401361, "tag_name": "2026-12-21", "draft": True}]
        self.tags = {}
        self.bad_checks = False
        for config in scheduler.RELEASES.values():
            self.prs[config["pr"]] = {
                "number": config["pr"], "head": {
                    "sha": config["head"], "repo": {"full_name": scheduler.REPOSITORY}},
                "base": {"ref": config["original_base"]}, "auto_merge": None,
                "draft": False, "state": "open", "merged": False,
                "mergeable_state": "clean", "merge_commit_sha": None,
            }

    def merge(self, number):
        pr = self.prs[number]
        pr.update(state="closed", merged=True, merge_commit_sha=str(number).zfill(40))
        pr["base"]["ref"] = "main"

    def __call__(self, path, method="GET", data=None, missing_ok=False):
        self.calls.append((path, method, data))
        if path == "":
            return {"full_name": scheduler.REPOSITORY}
        if path.startswith("/pulls/"):
            number = int(path.split("/")[2])
            if path.endswith("/merge"):
                self.merge(number)
                return {"merged": True}
            if method == "PATCH":
                self.prs[number]["base"]["ref"] = data["base"]
            return copy.deepcopy(self.prs[number])
        if path.endswith("/status?per_page=100"):
            return {"total_count": 0, "statuses": []}
        if path.endswith("/check-runs?per_page=100"):
            checks = ([{"status": "completed", "conclusion": "failure"}] if self.bad_checks else [])
            return {"total_count": len(checks), "check_runs": checks}
        if path.startswith("/git/ref/tags/"):
            sha = self.tags.get(path.rsplit("/", 1)[-1])
            return {"object": {"type": "commit", "sha": sha}} if sha else None
        if path.startswith("/releases/489401361"):
            release = self.releases[0]
            if method == "PATCH":
                release["draft"] = False
                self.tags[release["tag_name"]] = data["target_commitish"]
            return copy.deepcopy(release)
        if path.startswith("/releases?"):
            return copy.deepcopy(self.releases)
        if path == "/releases" and method == "POST":
            release = {"id": 2, **data}
            self.releases.append(release)
            self.tags[release["tag_name"]] = data["target_commitish"]
            return copy.deepcopy(release)
        if path.startswith("/commits/"):
            number = int(path.rsplit("/", 1)[-1])
            return {"parents": [{"sha": "base"}, {"sha": self.prs[number]["head"]["sha"]}]}
        if path.startswith("/compare/"):
            return {"status": "ahead"}
        raise AssertionError((path, method, data))


class ScheduledReleaseTests(unittest.TestCase):
    def setUp(self):
        self.github = FakeGitHub()
        self.api_patch = patch.object(scheduler, "api", side_effect=self.github)
        self.api_patch.start()
        self.addCleanup(self.api_patch.stop)
        self.configs = copy.deepcopy(scheduler.RELEASES)
        for config in self.configs.values():
            config["scheduled"] = datetime.datetime(2000, 1, 1, tzinfo=datetime.timezone.utc)
        self.config_patch = patch.object(scheduler, "RELEASES", self.configs)
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)

    def test_december_merges_then_publishes_and_retry_is_idempotent(self):
        scheduler.run("december")
        self.assertTrue(self.github.prs[7]["merged"])
        self.assertFalse(self.github.releases[0]["draft"])
        self.assertEqual(self.github.tags["2026-12-21"], str(7).zfill(40))
        scheduler.run("december")
        merges = [call for call in self.github.calls if call[0] == "/pulls/7/merge"]
        self.assertEqual(len(merges), 1)

    def test_changed_pr_or_failed_check_cannot_merge(self):
        self.github.prs[7]["head"]["sha"] = "changed"
        with self.assertRaisesRegex(RuntimeError, "head has changed"):
            scheduler.run("december")
        self.github.prs[7]["head"]["sha"] = scheduler.DECEMBER_SHA
        self.github.bad_checks = True
        with self.assertRaisesRegex(RuntimeError, "check"):
            scheduler.run("december")
        self.assertFalse(self.github.prs[7]["merged"])

    def test_existing_tag_blocks_merge(self):
        self.github.tags["2026-12-21"] = "another commit"
        with self.assertRaisesRegex(RuntimeError, "tag already exists"):
            scheduler.run("december")
        self.assertFalse(self.github.prs[7]["merged"])

    def test_retry_after_merge_publishes_without_merging_again(self):
        self.github.merge(7)
        scheduler.run("december")
        self.assertFalse(self.github.releases[0]["draft"])
        self.assertFalse(any(path == "/pulls/7/merge" for path, _, _ in self.github.calls))

    def test_tournament_waits_for_published_december_then_retargets(self):
        self.github.merge(7)
        with self.assertRaisesRegex(RuntimeError, "December release"):
            scheduler.run("tournament")
        self.assertEqual(self.github.prs[18]["base"]["ref"], "sprint-1-core-infrastructure")
        december_merge = str(7).zfill(40)
        self.github.releases[0]["draft"] = False
        self.github.tags["2026-12-21"] = december_merge
        scheduler.run("tournament")
        self.assertEqual(self.github.prs[18]["base"]["ref"], "main")
        self.assertTrue(self.github.prs[18]["merged"])
        self.assertEqual(self.github.tags["2027-01-18"], str(18).zfill(40))
        scheduler.run("tournament")

    def test_manual_retry_cannot_release_early(self):
        self.configs["december"]["scheduled"] = datetime.datetime(9999, 1, 1, tzinfo=datetime.timezone.utc)
        with self.assertRaisesRegex(RuntimeError, "not arrived"):
            scheduler.run("december")
        self.assertEqual(self.github.calls, [])

    def test_verification_does_not_change_any_resources(self):
        scheduler.verify()
        self.assertTrue(all(method == "GET" for _, method, _ in self.github.calls))


if __name__ == "__main__":
    unittest.main()
