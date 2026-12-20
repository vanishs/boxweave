package install

import (
	"strings"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestLAN171ExactPair(t *testing.T) {
	old := BuildIdentity{Version: "1.7.1", Commit: release171, StateSchema: 10}
	current := BuildIdentity{Version: "1.8.0", LANProtocol: LANProtocol, StateSchema: 10}
	if !lanPairAllowed(old, current) || !lanPairAllowed(current, old) || lanPairAllowed(old, old) {
		t.Fatal("incorrect release route")
	}
	for _, change := range []func(*BuildIdentity){
		func(b *BuildIdentity) { b.Commit = strings.Repeat("b", 40) },
		func(b *BuildIdentity) { b.Version = "1.7.0" },
		func(b *BuildIdentity) { b.LANProtocol = "future" },
		func(b *BuildIdentity) { b.StateSchema = 9 },
	} {
		b := old
		change(&b)
		if lanPairAllowed(b, current) || lanPairAllowed(current, b) {
			t.Fatal("unreviewed release accepted")
		}
	}
	r := testForwardReceipt().Review
	r.LANMigration = &nativeLANRecord{UplinkMAC: "02:00:00:00:00:01"}
	before := forwardReviewDigest(r)
	r.LANMigration.UplinkMAC = "02:00:00:00:00:02"
	if before == forwardReviewDigest(r) {
		t.Fatal("migration detached from approval")
	}
}

func TestLAN171ACLPhaseAndContinuity(t *testing.T) {
	a := lanACLChange{old: api.NetworkACLPut{Description: "old"}, current: api.NetworkACLPut{Description: "new"}}
	for _, down := range []bool{false, true} {
		m := lanMigrationState{down: down}
		for _, phase := range []string{"DRAINING", "SEALED", "ACTIVATING", "STARTING", "COMPLETE"} {
			m.phase = phase
			for _, policy := range []string{"old", "new", "foreign"} {
				a.seen.Description = policy
				target := policy == m.target(a).Description
				want := policy != "foreign" && (phase == "ACTIVATING" || target == (phase == "STARTING" || phase == "COMPLETE"))
				if m.accepts(a) != want {
					t.Fatal(down, phase, policy)
				}
			}
		}
	}
	a.seen.NetworkACLPut = a.current
	a.seen.UsedBy = []string{"box"}
	m := lanMigrationState{acls: map[string]lanACLChange{"acl": a}}
	actual := map[string]api.NetworkACL{"acl": a.seen}
	if m.normalize(actual) != nil || actual["acl"].Description != "old" || actual["acl"].UsedBy[0] != "box" {
		t.Fatal("incorrect projection")
	}
	other := a.seen
	other.UsedBy = []string{"foreign"}
	actual["acl"] = other
	if m.normalize(actual) == nil {
		t.Fatal("consumer drift hidden")
	}
}
