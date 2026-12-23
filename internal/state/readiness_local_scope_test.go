package state

import (
	"context"
	"encoding/json"
	"errors"
	"testing"
	"time"
)

func TestP287ReadinessIndependentLocalOriginals(t *testing.T) {
	for _, mode := range []string{"independent", "same-target", "active", "extra-claim", "gc-name-alias", "gc-uuid-alias"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, first, token := n3ScopedOwnedFixture(t)
			second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
			mustUnknownTest(t, e)
			third, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
			mustUnknownTest(t, e)
			for i, box := range []OwnedBox{first, third} {
				a := unknownPowerAdmission(box, token, "p287-readiness-"+box.Name)
				r, e := s.AdmitScoped(ctx, a)
				mustUnknownTest(t, e)
				mustUnknownTest(t, s.Claim(ctx, r.ID))
				if i == 0 && mode == "active" {
					continue
				}
				if i == 0 {
					mustUnknownTest(t, s.Unknown(ctx, r.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
				} else {
					mustUnknownTest(t, s.NativeAck(ctx, r.ID, "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"))
					mustUnknownTest(t, s.Unknown(ctx, r.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"))
				}
				if i == 0 && (mode == "gc-name-alias" || mode == "gc-uuid-alias") {
					// A retained output-GC witness is not made independent
					// by an inconsistent historical UUID or native name.
					gcUUID, gcName := second.UUID, first.Name
					if mode == "gc-uuid-alias" {
						gcUUID, gcName = first.UUID, second.Name
					}
					_, e = s.db.Exec("INSERT INTO exec_output_gc(operation_id,stream,project,box_uuid,incarnation,name,native_operation_id,path,state,claimed_at) VALUES(?,'stdout',?,?,?,?,?,'fixture-out','REVIEW_REQUIRED',1)", r.ID, box.Project, gcUUID, gcUUID, gcName, "fixture-native")
					mustUnknownTest(t, e)
				}
				if i == 0 && mode == "extra-claim" {
					_, e = s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,?)", r.ID, first.Project, "box:foreign")
					mustUnknownTest(t, e)
				}
			}
			target := second
			if mode == "same-target" {
				target = first
			}
			for _, checks := range [][]string{{"running"}, {"exec"}} {
				in := ReadinessIntent{BoxID: target.UUID, Checks: checks, TimeoutSeconds: 60}
				raw, _ := json.Marshal(in)
				a := unknownPowerAdmission(target, token, "p287-readiness-probe-"+checks[0])
				a.Action = ReadinessAction
				a.SafeIntent = raw
				r, e := s.AdmitScoped(ctx, a)
				mustUnknownTest(t, e)
				if checks[0] == "exec" {
					e = s.ClaimReadiness(ctx, r.ID)
				} else {
					sample := NewReadinessSample(in)
					sample.Running = "ready"
					sample.CheckedAt = time.Now().UnixNano()
					e = s.SaveReadiness(ctx, r.ID, "OBSERVING", "SUCCEEDED", "", sample)
				}
				if mode == "independent" {
					mustUnknownTest(t, e)
				} else if !errors.Is(e, ErrResourceLocked) {
					t.Fatalf("unproved scope allowed: %v", e)
				}
				if checks[0] == "running" && mode != "independent" {
					mustUnknownTest(t, s.SaveReadiness(ctx, r.ID, "OBSERVING", "FAILED", "TEST_FIXTURE_COMPLETE", NewReadinessSample(in)))
				}
			}
		})
	}
}

func TestReadinessIndependentRestartedAttachedExec(t *testing.T) {
	ctx := t.Context()
	s, first, token := n3ScopedOwnedFixture(t)
	second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
	mustUnknownTest(t, e)
	raw, _ := json.Marshal(struct {
		BoxID              string `json:"box_id"`
		GuestCommandDigest string `json:"guest_command_digest"`
		TimeoutMS          int    `json:"timeout_ms"`
		Mode               string `json:"mode,omitempty"`
	}{first.UUID, "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", 0, "attached"})
	orig, e := s.AdmitScoped(ctx, Admission{Layer: first.Project, ActorID: token, TokenID: token, Key: "restart-attached-exec-original", RequestID: "attached", Action: "box_exec", ResourceKey: "box:" + first.Name, BoxUUID: first.UUID, Incarnation: first.Incarnation, SafeIntent: raw})
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, orig.ID))
	mustUnknownTest(t, s.NativeAck(ctx, orig.ID, "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"))
	mustUnknownTest(t, s.Unknown(ctx, orig.ID, "VERIFYING", "PROCESS_RESTART_OR_LOST_ACK"))
	in := ReadinessIntent{BoxID: second.UUID, Checks: []string{"running"}, TimeoutSeconds: 60}
	probeRaw, _ := json.Marshal(in)
	probe, e := s.AdmitScoped(ctx, Admission{Layer: second.Project, ActorID: token, TokenID: token, Key: "restart-attached-ready-probe", RequestID: "ready", Action: ReadinessAction, ResourceKey: "box:" + second.Name, BoxUUID: second.UUID, Incarnation: second.Incarnation, SafeIntent: probeRaw})
	mustUnknownTest(t, e)
	sample := NewReadinessSample(in)
	sample.Running = "ready"
	sample.CheckedAt = time.Now().UnixNano()
	mustUnknownTest(t, s.SaveReadiness(ctx, probe.ID, "OBSERVING", "SUCCEEDED", "", sample))
	same := ReadinessIntent{BoxID: first.UUID, Checks: []string{"running"}, TimeoutSeconds: 60}
	sameRaw, _ := json.Marshal(same)
	blocked, e := s.AdmitScoped(ctx, Admission{Layer: first.Project, ActorID: token, TokenID: token, Key: "restart-attached-same-box-probe", RequestID: "same", Action: ReadinessAction, ResourceKey: "box:" + first.Name, BoxUUID: first.UUID, Incarnation: first.Incarnation, SafeIntent: sameRaw})
	mustUnknownTest(t, e)
	if e = s.SaveReadiness(ctx, blocked.ID, "OBSERVING", "SUCCEEDED", "", sample); !errors.Is(e, ErrResourceLocked) {
		t.Fatalf("same-box wait_ready ignored attached UNKNOWN: %v", e)
	}
}

func TestP287AutomaticRecoveryIndependentLocalOriginals(t *testing.T) {
	ctx := t.Context()
	s, first, token := n3ScopedOwnedFixture(t)
	second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
	mustUnknownTest(t, e)
	var targets []RecoveryTarget
	for i, box := range []OwnedBox{first, second} {
		a := unknownPowerAdmission(box, token, "p287-independent-auto-"+box.Name)
		r, e := s.AdmitScoped(ctx, a)
		mustUnknownTest(t, e)
		mustUnknownTest(t, s.Claim(ctx, r.ID))
		mustUnknownTest(t, s.NativeAck(ctx, r.ID, []string{"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "aaaaaaaa-bbbb-4ccc-8ddd-ffffffffffff"}[i]))
		mustUnknownTest(t, s.Unknown(ctx, r.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"))
		o, e := s.ReadRecoveryTarget(ctx, box.Project, r.ID)
		mustUnknownTest(t, e)
		targets = append(targets, o)
	}
	ids, e := s.AutomaticRecoveryCandidates(ctx, first.Project, "", time.Now().Add(time.Minute), 8)
	mustUnknownTest(t, e)
	if len(ids) != 2 {
		t.Fatal(ids)
	}
	firstResult, e := s.CommitAutomaticRecovery(ctx, targets[0], recoverProofWithPin(targets[0]))
	mustUnknownTest(t, e)
	other, e := s.Get(ctx, targets[1].ID)
	mustUnknownTest(t, e)
	if other.State != "UNKNOWN" {
		t.Fatal(other)
	}
	_, e = s.CommitAutomaticRecovery(ctx, targets[1], recoverProofWithPin(targets[1]))
	mustUnknownTest(t, e)
	replay, e := s.CommitAutomaticRecovery(ctx, targets[0], recoverProofWithPin(targets[0]))
	mustUnknownTest(t, e)
	if !replay.Receipt.Duplicate || replay.Receipt.ID != firstResult.Receipt.ID {
		t.Fatal(replay)
	}
}

func TestReadinessIndependentUnknownCopyTree(t *testing.T) {
	ctx := context.Background()
	s, source, token := n3ScopedOwnedFixture(t)
	dest, e := s.OwnedBox(ctx, source.Project, "11111111-1111-4111-8111-000000000002")
	mustUnknownTest(t, e)
	other, e := s.OwnedBox(ctx, source.Project, "11111111-1111-4111-8111-000000000003")
	mustUnknownTest(t, e)
	req := TransferRequest{
		Mode:        "copy_tree",
		Source:      TransferRef{BoxID: source.UUID, Path: "/root/tree-src"},
		Destination: TransferRef{BoxID: dest.UUID, Path: "/root/tree-dst"},
	}
	orig, e := s.AdmitFileTransfer(ctx, Admission{
		Layer: source.Project, ActorID: token, TokenID: token,
		Key: "restart-copy-tree-original", RequestID: "copy-tree",
	}, req, source, dest)
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, orig.ID))
	mustUnknownTest(t, s.Unknown(ctx, orig.ID, "DISPATCHING", "PROCESS_RESTART_OR_LOST_ACK"))

	in := ReadinessIntent{BoxID: other.UUID, Checks: []string{"exec"}, TimeoutSeconds: 60}
	raw, _ := json.Marshal(in)
	probe, e := s.AdmitScoped(ctx, Admission{
		Layer: other.Project, ActorID: token, TokenID: token, Key: "restart-copy-tree-ready-probe",
		RequestID: "ready", Action: ReadinessAction, ResourceKey: "box:" + other.Name,
		BoxUUID: other.UUID, Incarnation: other.Incarnation, SafeIntent: raw,
	})
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.ClaimReadiness(ctx, probe.ID))

	same := ReadinessIntent{BoxID: dest.UUID, Checks: []string{"exec"}, TimeoutSeconds: 60}
	sameRaw, _ := json.Marshal(same)
	blocked, e := s.AdmitScoped(ctx, Admission{
		Layer: dest.Project, ActorID: token, TokenID: token, Key: "restart-copy-tree-same-box-probe",
		RequestID: "same", Action: ReadinessAction, ResourceKey: "box:" + dest.Name,
		BoxUUID: dest.UUID, Incarnation: dest.Incarnation, SafeIntent: sameRaw,
	})
	mustUnknownTest(t, e)
	if e = s.ClaimReadiness(ctx, blocked.ID); !errors.Is(e, ErrResourceLocked) {
		t.Fatalf("same-box wait_ready ignored copy_tree UNKNOWN: %v", e)
	}
}

func probeReadiness(t *testing.T, s *Store, box OwnedBox, token, key string) error {
	t.Helper()
	in := ReadinessIntent{BoxID: box.UUID, Checks: []string{"exec"}, TimeoutSeconds: 60}
	raw, _ := json.Marshal(in)
	probe, err := s.AdmitScoped(context.Background(), Admission{
		Layer: box.Project, ActorID: token, TokenID: token, Key: key,
		RequestID: "ready", Action: ReadinessAction, ResourceKey: "box:" + box.Name,
		BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw,
	})
	if err != nil {
		return err
	}
	return s.ClaimReadiness(context.Background(), probe.ID)
}

func TestReadinessIndependentUnknownRename(t *testing.T) {
	ctx := context.Background()
	s, first, token := n3ScopedOwnedFixture(t)
	second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
	mustUnknownTest(t, e)
	third, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
	mustUnknownTest(t, e)
	renameIntent, _ := json.Marshal(map[string]string{"box_id": first.UUID, "name": "n3-history-renamed"})
	rename, e := s.AdmitScoped(ctx, Admission{
		Layer: first.Project, ActorID: token, TokenID: token, Key: "restart-rename-original",
		RequestID: "rename", Action: "box_rename", ResourceKey: "box:" + first.Name,
		ResourceKeys: []string{"box:n3-history-renamed"}, BoxUUID: first.UUID, Incarnation: first.Incarnation,
		SafeIntent: renameIntent,
	})
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, rename.ID))
	mustUnknownTest(t, s.Unknown(ctx, rename.ID, "DISPATCHING", "PROCESS_RESTART_OR_LOST_ACK"))
	if e = probeReadiness(t, s, third, token, "restart-rename-ready-probe"); e != nil {
		t.Fatalf("unrelated wait_ready blocked by rename UNKNOWN: %v", e)
	}
	if e = probeReadiness(t, s, first, token, "restart-rename-same-box-probe"); !errors.Is(e, ErrResourceLocked) {
		t.Fatalf("same-box wait_ready ignored rename UNKNOWN: %v", e)
	}
	if _, e = s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,?)", rename.ID, first.Project, "box:foreign"); e != nil {
		t.Fatal(e)
	}
	if e = probeReadiness(t, s, second, token, "restart-rename-extra-claim-probe"); !errors.Is(e, ErrResourceLocked) {
		t.Fatalf("extra rename claim was treated as independent: %v", e)
	}
}

func TestReadinessIndependentUnknownVolumeTree(t *testing.T) {
	ctx := context.Background()
	s, first, token := n3ScopedOwnedFixture(t)
	second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
	mustUnknownTest(t, e)
	third, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
	mustUnknownTest(t, e)
	volRaw, _ := json.Marshal(VolumeIntent{Name: "treevol", SizeGiB: 1})
	created, e := s.AdmitScoped(ctx, Admission{
		Layer: first.Project, ActorID: token, TokenID: token, Key: "restart-tree-volume-create",
		RequestID: "vol", Action: "volume_create", ResourceKey: volumeNameClaim("treevol"), SafeIntent: volRaw,
	})
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, created.ID))
	mustUnknownTest(t, s.RecordVolumePreparation(ctx, created.ID, "pool"))
	mustUnknownTest(t, s.RecordVolumeSyncAck(ctx, created.ID))
	mustUnknownTest(t, s.RecordVolumeIdentity(ctx, created.ID, "", VolumeIdentityEvidence{Pool: "pool", CreatedAt: "2026-11-30T00:00:00Z"}))
	mustUnknownTest(t, s.Verified(ctx, created.ID))
	treeRaw, _ := json.Marshal(VolumeIntent{VolumeID: created.ID, BoxID: second.UUID, Path: "/root/tree-src", FilePath: "/data/tree-dst"})
	tree, e := s.AdmitScoped(ctx, Admission{
		Layer: first.Project, ActorID: token, TokenID: token, Key: "restart-volume-tree-original",
		RequestID: "tree", Action: "volume_file_tree_import", ResourceKey: volumeClaim(created.ID),
		ResourceKeys: []string{"box:" + second.Name}, SafeIntent: treeRaw,
	})
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, tree.ID))
	mustUnknownTest(t, s.Unknown(ctx, tree.ID, "DISPATCHING", "PROCESS_RESTART_OR_LOST_ACK"))
	if e = probeReadiness(t, s, third, token, "restart-volume-tree-ready-probe"); e != nil {
		t.Fatalf("unrelated wait_ready blocked by volume tree UNKNOWN: %v", e)
	}
	if e = probeReadiness(t, s, second, token, "restart-volume-tree-same-box-probe"); !errors.Is(e, ErrResourceLocked) {
		t.Fatalf("same-box wait_ready ignored volume tree UNKNOWN: %v", e)
	}
}

func TestReadinessIndependentUnknownSnapshotCopy(t *testing.T) {
	ctx := context.Background()
	s, first, token := n3ScopedOwnedFixture(t)
	third, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
	mustUnknownTest(t, e)
	volRaw, _ := json.Marshal(VolumeIntent{Name: "snapvol", SizeGiB: 1})
	created, e := s.AdmitScoped(ctx, Admission{
		Layer: first.Project, ActorID: token, TokenID: token, Key: "restart-snap-volume-create",
		RequestID: "vol", Action: "volume_create", ResourceKey: volumeNameClaim("snapvol"), SafeIntent: volRaw,
	})
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, created.ID))
	mustUnknownTest(t, s.RecordVolumePreparation(ctx, created.ID, "pool"))
	mustUnknownTest(t, s.RecordVolumeSyncAck(ctx, created.ID))
	mustUnknownTest(t, s.RecordVolumeIdentity(ctx, created.ID, "", VolumeIdentityEvidence{Pool: "pool", CreatedAt: "2026-11-30T00:00:00Z"}))
	mustUnknownTest(t, s.Verified(ctx, created.ID))
	snapRaw, _ := json.Marshal(VolumeIntent{VolumeID: created.ID})
	snap, e := s.AdmitScoped(ctx, Admission{
		Layer: first.Project, ActorID: token, TokenID: token, Key: "restart-snap-create",
		RequestID: "snap", Action: volumeSnapshotCreate, ResourceKey: volumeClaim(created.ID), SafeIntent: snapRaw,
	})
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, snap.ID))
	mustUnknownTest(t, s.NativeAck(ctx, snap.ID, "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"))
	mustUnknownTest(t, s.RecordVolumeSnapshotIdentity(ctx, snap.ID, "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "2026-11-30T00:00:00Z"))
	mustUnknownTest(t, s.Verified(ctx, snap.ID))
	copyRaw, _ := json.Marshal(VolumeIntent{Name: "fromsnap", VolumeID: created.ID, SnapshotID: snap.ID})
	copied, e := s.AdmitScoped(ctx, Admission{
		Layer: first.Project, ActorID: token, TokenID: token, Key: "restart-snapshot-copy-original",
		RequestID: "copy", Action: "volume_snapshot_copy", ResourceKey: volumeNameClaim("fromsnap"),
		ResourceKeys: []string{volumeClaim(created.ID)}, SafeIntent: copyRaw,
	})
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, copied.ID))
	mustUnknownTest(t, s.Unknown(ctx, copied.ID, "DISPATCHING", "PROCESS_RESTART_OR_LOST_ACK"))
	if e = probeReadiness(t, s, third, token, "restart-snapshot-copy-ready-probe"); e != nil {
		t.Fatalf("unrelated wait_ready blocked by snapshot_copy UNKNOWN: %v", e)
	}
}

func TestReadinessIndependentUnknownBoxSnapshot(t *testing.T) {
	ctx := context.Background()
	s, first, token := n3ScopedOwnedFixture(t)
	third, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
	mustUnknownTest(t, e)
	raw, _ := json.Marshal(map[string]string{"box_id": first.UUID})
	snap, e := s.AdmitScoped(ctx, Admission{
		Layer: first.Project, ActorID: token, TokenID: token, Key: "restart-box-snapshot-original",
		RequestID: "snap", Action: "snapshot_create", ResourceKey: "box:" + first.Name,
		BoxUUID: first.UUID, Incarnation: first.Incarnation, SafeIntent: raw,
	})
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, snap.ID))
	mustUnknownTest(t, s.Unknown(ctx, snap.ID, "DISPATCHING", "PROCESS_RESTART_OR_LOST_ACK"))
	if e = probeReadiness(t, s, third, token, "restart-box-snapshot-ready-probe"); e != nil {
		t.Fatalf("unrelated wait_ready blocked by snapshot_create UNKNOWN: %v", e)
	}
	if e = probeReadiness(t, s, first, token, "restart-box-snapshot-same-box-probe"); !errors.Is(e, ErrResourceLocked) {
		t.Fatalf("same-box wait_ready ignored snapshot_create UNKNOWN: %v", e)
	}
}
