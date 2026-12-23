package install

import (
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func TestMergeUnlockedPublishedPeerPolicyFollowsRootGrant(t *testing.T) {
	grant := state.PeerGrantBinding{
		SourceUUID: "11111111-1111-4111-8111-000000000001", SourceIncarnation: "11111111-1111-4111-8111-000000000001",
		TargetUUID: "11111111-1111-4111-8111-000000000002", TargetIncarnation: "11111111-1111-4111-8111-000000000002",
		SourceIPv4: "10.43.18.11", TargetIPv4: "10.43.18.12", SourceIPv6: "fd43:18::11", TargetIPv6: "fd43:18::12",
	}
	got, err := mergeUnlockedPublishedPeerPolicy(state.ScopedTerminalPeerPolicy{
		Historical:        []state.ScopedHistoricalPeerGrant{{PeerGrantBinding: grant, Desired: true, OriginalID: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}},
		ReleasedOriginals: []string{"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
	}, []state.PeerGrantBinding{grant})
	if err != nil || len(got.Active) != 1 || got.Active[0] != grant {
		t.Fatalf("published leftover grant: %+v %v", got, err)
	}
	if _, err = mergeUnlockedPublishedPeerPolicy(state.ScopedTerminalPeerPolicy{}, []state.PeerGrantBinding{grant}); err == nil {
		t.Fatal("unexplained published grant accepted")
	}
	revoked, err := mergeUnlockedPublishedPeerPolicy(state.ScopedTerminalPeerPolicy{
		Historical: []state.ScopedHistoricalPeerGrant{{PeerGrantBinding: grant, Desired: false, OriginalID: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}},
	}, nil)
	if err != nil || len(revoked.Active) != 0 || len(revoked.Revoked) != 1 || revoked.Revoked[0] != grant {
		t.Fatalf("published leftover revoke: %+v %v", revoked, err)
	}
}

func TestRetirementTreatsUnlockedPublishedPeerLeftoverAsHistory(t *testing.T) {
	grant := state.PeerGrantBinding{
		SourceUUID: "11111111-1111-4111-8111-000000000001", SourceIncarnation: "11111111-1111-4111-8111-000000000001",
		TargetUUID: "11111111-1111-4111-8111-000000000002", TargetIncarnation: "11111111-1111-4111-8111-000000000002",
		SourceIPv4: "10.43.18.11", TargetIPv4: "10.43.18.12", SourceIPv6: "fd43:18::11", TargetIPv6: "fd43:18::12",
	}
	if err := scopedRetirementHistoricalPublishedPeerPolicy(state.ScopedTerminalPeerPolicy{}, nil); err != nil {
		t.Fatal("empty published policy refused", err)
	}
	leftover := state.ScopedTerminalPeerPolicy{
		Historical:        []state.ScopedHistoricalPeerGrant{{PeerGrantBinding: grant, Desired: true, OriginalID: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}},
		ReleasedOriginals: []string{"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
	}
	if err := scopedRetirementHistoricalPublishedPeerPolicy(leftover, []state.PeerGrantBinding{grant}); err != nil {
		t.Fatal("unlocked published leftover still blocked retirement", err)
	}
	if err := scopedRetirementHistoricalPublishedPeerPolicy(leftover, nil); err != nil {
		t.Fatal("unlocked unpublished leftover still blocked retirement", err)
	}
	if err := scopedRetirementHistoricalPublishedPeerPolicy(state.ScopedTerminalPeerPolicy{}, []state.PeerGrantBinding{grant}); err == nil {
		t.Fatal("unexplained published grant accepted")
	}
	if err := scopedRetirementHistoricalPublishedPeerPolicy(state.ScopedTerminalPeerPolicy{Active: []state.PeerGrantBinding{grant}}, []state.PeerGrantBinding{grant}); err == nil {
		t.Fatal("live confirmed grant accepted")
	}
}
