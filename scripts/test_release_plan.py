import copy
import urllib.error
from pathlib import Path
import unittest
from unittest.mock import MagicMock, Mock, patch

import release_plan as p
from test_release_version_plan import A, B, C, snapshot, release


def raw_release(tag="v1.0.0", identity=1, draft=False):
    return {"tag_name": tag, "id": identity, "draft": draft,
            "prerelease": "-rc." in tag,
            "assets": [{"name": "release.json", "state": "uploaded",
                        "digest": "sha256:" + "1"*64}]}


class InventoryTests(unittest.TestCase):
    def test_draft_visibility_guard(self):
        client = p.Github("fixture-only")
        with patch.object(client, "request", return_value={"full_name": p.REPO, "permissions": {"push": False}}):
            with self.assertRaisesRegex(ValueError, "draft-list visibility"):
                client.require_draft_access()
        with patch.object(client, "request", return_value={"full_name": p.REPO, "permissions": {"push": True}}):
            client.require_draft_access()

    def test_protected_head_guard(self):
        client = p.Github("fixture-only")
        with patch.object(client, "request", return_value={"name": "v1", "protected": True, "commit": {"sha": A}}):
            client.require_protected_head(A)
            with self.assertRaisesRegex(ValueError, "current protected"):
                client.require_protected_head(B)

    def test_read_rate_limit_and_safe_diagnostics(self):
        def failure(status, headers):
            return urllib.error.HTTPError("https://example.invalid/secret", status,
                                          "private error", headers, None)
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"{}"
        with patch.object(p.time, "sleep") as sleep:
            opener = Mock(side_effect=[failure(403, {"Retry-After": "1"}), response])
            self.assertEqual(p.read_response(opener, 100, "release inventory"), b"{}")
            sleep.assert_called_once_with(1)
            opener = Mock(side_effect=failure(403, {}))
            with self.assertRaisesRegex(p.PlannerReadFailure, "release inventory GET HTTP 403"):
                p.read_response(opener, 100, "release inventory")
            opener.assert_called_once()
            opener = Mock(side_effect=failure(404, {}))
            with self.assertRaisesRegex(p.PlannerReadFailure, "public manifest GET HTTP 404"):
                p.read_response(opener, 100, "public manifest")
            opener.assert_called_once()

    def test_read_token_is_api_only(self):
        client = p.Github("fixture-only")
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"{}"
        with patch.object(client.opener, "open", return_value=response) as api:
            client.request("releases?per_page=100&page=1")
            self.assertEqual(api.call_args.args[0].get_header("Authorization"), "Bearer fixture-only")
        with patch.object(client.opener, "open", return_value=response) as public:
            client.manifest("v1.0.0")
            self.assertEqual(public.call_args.args[0].full_url,
                             "https://github.com/vanishs/boxweave/releases/download/v1.0.0/release.json")
            self.assertIsNone(public.call_args.args[0].get_header("Authorization"))

    def test_paginated_and_bounded(self):
        client = p.Github()
        rows = [{"id": i} for i in range(1, 102)]
        with patch.object(client, "request", side_effect=[rows[:100], rows[100:]] * 2) as request:
            self.assertEqual(client.pages("releases"), rows)
            self.assertEqual(request.call_count, 4)
        with patch.object(client, "request", return_value=rows[:100]):
            with self.assertRaisesRegex(ValueError, "duplicate inventory"):
                client.pages("releases")
        with patch.object(client, "request", side_effect=[rows[:100], rows[100:], rows[:100], [{"id": 102}]]):
            with self.assertRaisesRegex(ValueError, "changed during pagination"):
                client.pages("releases")
        with self.assertRaisesRegex(ValueError, "duplicate inventory"):
            p.matching_refs([{"ref": "refs/tags/v1"}, {"ref": "refs/tags/v1"}])

    def test_drafts_tag_only_and_legacy_reservation(self):
        api = Mock()
        api.pages.return_value = [raw_release(), raw_release("v1.0.1-rc.1", 2, True)]
        refs = {"refs/tags/v1.0.0": A, "refs/tags/v1.0.1": B,
                "refs/heads/release/v1.1.0-rc.1": C}
        releases, tags = p.inventory(api, refs, ["v1.0.2"])
        self.assertEqual(releases, [release()])
        self.assertEqual(set(tags), {"v1.0.0", "v1.0.1-rc.1", "v1.0.1", "v1.1.0-rc.1", "v1.0.2"})

    def test_invalid_inventory(self):
        api = Mock()
        refs = {"refs/tags/v1.0.0": A}
        wrong = raw_release()
        wrong["assets"] = []
        for rows in ([raw_release(), raw_release()], [wrong], [raw_release("v1.0.1")]):
            api.pages.return_value = rows
            with self.assertRaises(ValueError):
                p.inventory(api, refs, [])

    def test_json_duplicate_and_invalid_constant(self):
        for raw in (b'{"a":1,"a":2}', b'{"a":NaN}'):
            with self.assertRaises(ValueError):
                p.load_json(raw)


class PlanningTests(unittest.TestCase):
    def fixture(self, refs=None, rows=None, paths=None, before=None, after=None):
        api = Mock()
        api.pages.return_value = rows if rows is not None else [raw_release()]
        refmap = refs if refs is not None else {"refs/tags/v1.0.0": A}
        before = before or snapshot(A)
        after = after or snapshot(B)
        changed=paths if paths is not None else ["README.md"]
        raw=[{"path":x,"old_mode":"100644","new_mode":"100644","old_blob":"1"*40,
              "new_blob":"2"*40,"status":"M"} for x in changed]
        patches = [patch("release_auto_review.raw_delta",return_value=raw),
                   patch.object(p, "remote_refs", return_value=refmap),
                   patch.object(p, "verify_baseline"),
                   patch.object(p, "run_git", side_effect=lambda root, *args: B if args[0]=="rev-parse" else "1.0.0"),
                   patch.object(p, "capture", side_effect=lambda root, sha: before if sha==A else after),
                   patch.object(p.policy, "changed_paths", return_value=paths if paths is not None else ["README.md"])]
        for pt in patches:
            pt.start()
            self.addCleanup(pt.stop)
        return api

    def test_readonly_docs_and_public_audit(self):
        api = self.fixture()
        result = p.plan(Path("."), B, api, [])
        self.assertEqual(result["status"], "no_release")
        audit = p.plan(Path("."), B, api, [], public_audit=True)
        self.assertEqual(audit["status"], "audit_only")
        self.assertEqual(audit["advisory_status"], "no_release")
        self.assertNotIn("version_pr", audit)

    def test_product_patch_and_bound_proposal(self):
        paths = ["internal/a.go"]
        api = self.fixture(paths=paths)
        automatic=p.plan(Path("."), B, api, [])
        self.assertEqual(automatic["status"],"proposed")
        self.assertEqual(automatic["tag"],"v1.0.1")
        self.assertEqual(automatic["classification"],"patch")
        cmp = p.policy.compare_catalogs(snapshot(A), snapshot(B))
        review = {k: cmp[k] for k in ("baseline_source", "candidate_source", "baseline_fingerprint", "candidate_fingerprint")}
        review.update(paths_sha256=p.policy.fingerprint(paths), reason="reviewed", evidence=["receipt"],
                      product="changed", semantics="unchanged")
        result = p.plan(Path("."), B, api, [], reviews={A: review})
        self.assertEqual(result["tag"], "v1.0.1")
        self.assertEqual(result["version_pr"]["expected_base_sha"], B)
        self.assertEqual(result["version_pr"]["files"], {"VERSION": "1.0.1\n"})
        self.assertNotIn("version_pr", p.plan(Path("."), B, api, [], reviews={A: review}, public_audit=True))
        self.assertEqual(p.plan(Path("."), B, api, ["v1.0.1"], reviews={A: review})["status"], "review")

    def test_verified_selector_and_docs_only_no_release(self):
        api = self.fixture(paths=["V1_PUBLISHED_RELEASE","CURRENT_STABLE_RELEASE.md"])
        with patch.object(p.policy,"git",return_value=b"v1.0.0\n"):
            result=p.plan(Path("."),B,api,[])
            self.assertEqual(result["status"],"no_release")
            self.assertIn("V1_PUBLISHED_RELEASE",result["paths"])
        for raw in (b"v1.0.0-rc.1\n",b"v1.1.0\n",b"UNPUBLISHED\n"):
            with patch.object(p.policy,"git",return_value=raw):
                self.assertEqual(p.plan(Path("."),B,api,[])["status"],"review")

    def test_invalid_review_map_and_unresolved_decision(self):
        api=self.fixture(paths=["internal/a.go"])
        for reviews in ([],{"a"*40:None},{"c"*40:{}}):
            with self.assertRaises(ValueError):
                p.plan(Path("."),B,api,[],reviews=reviews)
        cmp=p.policy.compare_catalogs(snapshot(A),snapshot(B))
        review={k:cmp[k] for k in ("baseline_source","candidate_source","baseline_fingerprint","candidate_fingerprint")}
        review.update(paths_sha256=p.policy.fingerprint(["internal/a.go"]),reason="Major compatibility unknown",
                      evidence=["fixture"],product="unknown",semantics="major")
        result=p.plan(Path("."),B,api,[],reviews={A:review})
        self.assertEqual(result["status"],"review")
        self.assertNotIn("version_pr",result)
        self.assertIn("delta_sha256",result["decision_evidence"])

    def test_same_source_stable_and_rc_capture_once_per_invocation(self):
        api = self.fixture(refs={"refs/tags/v1.0.0": A, "refs/tags/v1.0.1-rc.1": A},
                           rows=[raw_release(), raw_release("v1.0.1-rc.1", 2)],
                           paths=["internal/a.go"])
        captures = {}
        probe = Mock(side_effect=lambda root, sha: snapshot(sha))
        p.plan(Path("."), B, api, [], capture_source=probe, capture_record=captures)
        self.assertEqual([call.args[1] for call in probe.call_args_list], [B, A])
        self.assertEqual(set(captures), {A, B})
        p.plan(Path("."), B, api, [], capture_source=probe)
        self.assertEqual([call.args[1] for call in probe.call_args_list], [B, A, B, A])

    def test_inventory_drift(self):
        api = self.fixture()
        p.remote_refs.side_effect = [{"refs/tags/v1.0.0": A},
                                     {"refs/tags/v1.0.0": A, "refs/tags/v1.0.1": C}]
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            p.plan(Path("."), B, api, [])


if __name__ == "__main__":
    unittest.main()
