package state

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"
)

func TestP3VolumeLedgerLifecycleAndRecovery(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const layer = "user-1001"
	const created = "2026-11-30T00:00:00Z"
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	must(s.RegisterOwnedBox(ctx, rUUID, layer, "owned", rUUID))
	admit := func(action, key, resource string, in VolumeIntent, extra ...string) (Receipt, error) {
		raw, err := json.Marshal(in)
		must(err)
		return s.AdmitScoped(ctx, Admission{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, Key: key, Action: action, RequestID: key, ResourceKey: resource, ResourceKeys: extra, BoxUUID: in.BoxID, Incarnation: in.BoxID, SafeIntent: raw})
	}
	in := VolumeIntent{Name: "data", SizeGiB: 1}
	r, err := admit("volume_create", "p3-create-original", volumeNameClaim(in.Name), in)
	must(err)
	must(s.Claim(ctx, r.ID))
	must(s.RecordVolumePreparation(ctx, r.ID, "pool"))
	must(s.RecordVolumeSyncAck(ctx, r.ID))
	if _, err := s.OwnedVolume(ctx, layer, r.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("unverified create visible", err)
	}
	must(s.Unknown(ctx, r.ID, "VERIFYING", "TEST_LOST_ACK"))
	target, err := s.ReadRecoveryTarget(ctx, layer, r.ID)
	must(err)
	if !target.Volume.SyncAck || target.NativeID != "" {
		t.Fatal(target)
	}
	req := RecoveryRequest{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, OriginalID: r.ID, Key: "p3-recover-create-original"}
	proof := RecoveryProof{Kind: RecoverySettle, Reason: "VOLUME_TERMINAL_NO_REPLAY", Fingerprint: strings.Repeat("a", 64), Volume: target.Volume, VolumeCreatedAt: created}
	wrong := proof
	wrong.Volume.SyncAck = false
	if _, err := s.CommitScopedRecovery(ctx, req, target, wrong); !errors.Is(err, ErrResourceLocked) {
		t.Fatal("wrong evidence accepted", err)
	}
	res, err := s.CommitScopedRecovery(ctx, req, target, proof)
	must(err)
	if res.Disposition != "SETTLED" || res.Receipt.NativeOperationID != "" {
		t.Fatal(res)
	}
	again, err := admit("volume_create", "p3-create-original", volumeNameClaim(in.Name), in)
	must(err)
	if !again.Duplicate || again.ID != r.ID {
		t.Fatal(again)
	}
	v, err := s.OwnedVolume(ctx, layer, r.ID)
	must(err)
	if v.Name != "data" || v.Pool != "pool" || v.CreatedAt != created || v.Attachment != nil {
		t.Fatal(v)
	}
	if _, err := s.OwnedVolume(ctx, "foreign", r.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("foreign volume visible", err)
	}
	if _, err := admit("volume_create", "p3-duplicate-name", volumeNameClaim(in.Name), in); !errors.Is(err, ErrConflict) {
		t.Fatal("duplicate name accepted", err)
	}
	attach, err := admit("volume_attach", "p3-attach-original", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID, BoxID: rUUID, Path: "/mnt/data"}, "box:owned")
	must(err)
	must(s.Claim(ctx, attach.ID))
	must(s.RecordVolumePolicy(ctx, attach.ID, strings.Repeat("b", 64)))
	must(s.NativeAck(ctx, attach.ID, rNative))
	must(s.Verified(ctx, attach.ID))
	v, err = s.OwnedVolume(ctx, layer, r.ID)
	must(err)
	if v.Attachment == nil || v.Attachment.BoxID != rUUID || v.Attachment.Path != "/mnt/data" {
		t.Fatal(v)
	}
	filtered, next, err := s.ListOwnedVolumesAttached(ctx, layer, "", 1, rUUID)
	must(err)
	if len(filtered) != 1 || filtered[0].ID != r.ID || next != "" {
		t.Fatal(filtered, next)
	}
	filtered, next, err = s.ListOwnedVolumesAttached(ctx, "foreign", "", 1, rUUID)
	must(err)
	if len(filtered) != 0 || next != "" {
		t.Fatal("foreign attachment exposed", filtered, next)
	}
	if _, err := admit("volume_delete", "p3-delete-attached", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID}); !errors.Is(err, ErrDependencyReview) {
		t.Fatal("attached volume deletion accepted", err)
	}
	detach, err := admit("volume_detach", "p3-detach-original", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID, BoxID: rUUID}, "box:owned")
	must(err)
	must(s.Claim(ctx, detach.ID))
	must(s.RecordVolumePolicy(ctx, detach.ID, strings.Repeat("b", 64)))
	must(s.NativeAck(ctx, detach.ID, rNative))
	must(s.Verified(ctx, detach.ID))
	filtered, next, err = s.ListOwnedVolumesAttached(ctx, layer, "", 1, rUUID)
	must(err)
	if len(filtered) != 0 || next != "" {
		t.Fatal("detached volume exposed", filtered, next)
	}

	copy, err := admit("volume_copy", "p3-copy-original", volumeNameClaim("copy"), VolumeIntent{Name: "copy", VolumeID: r.ID}, volumeClaim(r.ID))
	must(err)
	must(s.Claim(ctx, copy.ID))
	must(s.RecordVolumePreparation(ctx, copy.ID, "pool"))
	must(s.RecordVolumeCopySize(ctx, copy.ID, "1GiB"))
	must(s.NativeAck(ctx, copy.ID, rNative))
	must(s.RecordVolumeIdentity(ctx, copy.ID, rNative, VolumeIdentityEvidence{Pool: "pool", CreatedAt: created}))
	must(s.Verified(ctx, copy.ID))
	list, next, err := s.ListOwnedVolumes(ctx, layer, "", 1)
	must(err)
	if len(list) != 1 || next == "" {
		t.Fatal(list, next)
	}
	list, next, err = s.ListOwnedVolumes(ctx, layer, next, 1)
	must(err)
	if len(list) != 1 || next != "" {
		t.Fatal(list, next)
	}
	del, err := admit("volume_delete", "p3-delete-original", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID})
	must(err)
	must(s.Claim(ctx, del.ID))
	must(s.RecordVolumeSyncAck(ctx, del.ID))
	must(s.Verified(ctx, del.ID))
	if _, err := s.OwnedVolume(ctx, layer, r.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("deleted volume still visible", err)
	}
	_, err = s.OwnedVolume(ctx, layer, copy.ID)
	must(err)
}
