package install

import (
	"strings"
	"testing"
)

func forwardTestIdentity(v, hash string) ForwardUpgradeIdentity {
	return ForwardUpgradeIdentity{Build: BuildIdentity{Version: v, Commit: strings.Repeat("a", 40),
		ForwardBaseline: ForwardBaseline, StateSchema: ForwardStateSchema}, SHA256: strings.Repeat(hash, 64)}
}

func TestForwardUpgradeTransition(t *testing.T) {
	for _, c := range []struct{ old, next, result string }{
		{"1.0.0-rc.9", "1.0.0-rc.10", "FORWARD"},
		{"1.0.0-rc.10", "1.0.0", "FORWARD"},
		{"1.0.0", "1.0.1", "FORWARD"},
		{"1.0.0", "1.0.0-rc.10", "UPGRADE_DOWNGRADE_UNSUPPORTED"},
		{"1.0.0-rc.10", "1.0.0-rc.9", "UPGRADE_DOWNGRADE_UNSUPPORTED"},
		{"1.0.0+one", "1.0.0+two", "UPGRADE_EQUAL_VERSION_DIFFERENT_BUILD"},
		{"1.0.0", "1.0.0", "UPGRADE_EQUAL_VERSION_DIFFERENT_BUILD"},
		{"01.0.0", "1.0.1", "UPGRADE_INVALID_SOURCE_VERSION"},
		{"1.0.0", "latest", "UPGRADE_INVALID_TARGET_VERSION"},
	} {
		t.Run(c.old+"_"+c.next, func(t *testing.T) {
			got, err := forwardUpgradeTransition(forwardTestIdentity(c.old, "a"), forwardTestIdentity(c.next, "b"))
			if err != nil {
				got = err.Error()
			}
			if got != c.result {
				t.Fatal(got, c.result)
			}
		})
	}
	a := forwardTestIdentity("1.0.0", "a")
	if got, err := forwardUpgradeTransition(a, a); err != nil || got != "EXACT_NOOP" {
		t.Fatal(got, err)
	}
	b := forwardTestIdentity("1.0.1", "b")
	for _, mutate := range []func(*ForwardUpgradeIdentity){
		func(v *ForwardUpgradeIdentity) { v.Build.ForwardBaseline = "" },
		func(v *ForwardUpgradeIdentity) { v.Build.StateSchema = 7 },
		func(v *ForwardUpgradeIdentity) { v.Build.Commit = "unverified" },
		func(v *ForwardUpgradeIdentity) { v.SHA256 = "wrong" },
	} {
		x := b
		mutate(&x)
		if _, err := forwardUpgradeTransition(a, x); err == nil || !strings.Contains(err.Error(), "UPGRADE_UNSUPPORTED_BASELINE") {
			t.Fatal(x, err)
		}
	}
}

func TestForwardReviewDigestBindsExactIdentity(t *testing.T) {
	r := ForwardUpgradeReview{Schema: 1, Baseline: ForwardBaseline, Project: "user-1002",
		HostSHA256: strings.Repeat("a", 64), Source: forwardTestIdentity("1.0.0", "a"),
		Target: forwardTestIdentity("1.0.1", "b"), UnitSHA256: strings.Repeat("c", 64),
		ManifestSHA: strings.Repeat("d", 64), Transition: "FORWARD"}
	before := forwardReviewDigest(r)
	r.Pending, r.OwnedBoxes = 1, 2
	r.Blockers = []string{"busy"}
	if forwardReviewDigest(r) != before {
		t.Fatal("dynamic evidence must be independently rechecked")
	}
	for _, mutate := range []func(*ForwardUpgradeReview){
		func(v *ForwardUpgradeReview) { v.Project = "user-1003" },
		func(v *ForwardUpgradeReview) { v.HostSHA256 = "other" },
		func(v *ForwardUpgradeReview) { v.ManifestSHA = "other" },
		func(v *ForwardUpgradeReview) { v.Target.SHA256 = "other" },
		func(v *ForwardUpgradeReview) { v.UnitSHA256 = "other" },
	} {
		x := r
		mutate(&x)
		if forwardReviewDigest(x) == before {
			t.Fatal("review failed to bind immutable identity")
		}
	}
}
