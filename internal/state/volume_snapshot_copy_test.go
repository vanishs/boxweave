package state

import (
	"context"
	"encoding/json"
	"errors"
	"testing"
	"time"
)

func TestVolumeSnapshotCopyAndListFilters(t *testing.T) {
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
	finishCreate := func(name, key string) string {
		in := VolumeIntent{Name: name, SizeGiB: 1}
		r, err := admit("volume_create", key, volumeNameClaim(name), in)
		must(err)
		must(s.Claim(ctx, r.ID))
		must(s.RecordVolumePreparation(ctx, r.ID, "pool"))
		must(s.RecordVolumeSyncAck(ctx, r.ID))
		must(s.RecordVolumeIdentity(ctx, r.ID, "", VolumeIdentityEvidence{Pool: "pool", CreatedAt: created}))
		must(s.Verified(ctx, r.ID))
		return r.ID
	}
	src := finishCreate("data", "snapcopy-create-source")
	other := finishCreate("logs", "snapcopy-create-other")
	snap, err := admit(volumeSnapshotCreate, "snapcopy-create-snapshot", volumeClaim(src), VolumeIntent{VolumeID: src})
	must(err)
	must(s.Claim(ctx, snap.ID))
	must(s.NativeAck(ctx, snap.ID, rNative))
	must(s.RecordVolumeSnapshotIdentity(ctx, snap.ID, rNative, created))
	must(s.Verified(ctx, snap.ID))

	if _, err = admit("volume_snapshot_copy", "snapcopy-missing-snap", volumeNameClaim("fromsnap"), VolumeIntent{Name: "fromsnap", VolumeID: src}, volumeClaim(src)); !errors.Is(err, ErrInvalid) {
		t.Fatal("snapshot_copy without snapshot_id accepted", err)
	}
	if _, err = admit("volume_snapshot_copy", "snapcopy-with-size", volumeNameClaim("fromsnap"), VolumeIntent{Name: "fromsnap", VolumeID: src, SnapshotID: snap.ID, SizeGiB: 1}, volumeClaim(src)); !errors.Is(err, ErrInvalid) {
		t.Fatal("snapshot_copy with size accepted", err)
	}
	copy, err := admit("volume_snapshot_copy", "snapcopy-original", volumeNameClaim("fromsnap"), VolumeIntent{Name: "fromsnap", VolumeID: src, SnapshotID: snap.ID}, volumeClaim(src))
	must(err)
	must(s.Claim(ctx, copy.ID))
	must(s.RecordVolumePreparation(ctx, copy.ID, "pool"))
	must(s.RecordVolumeSnapshotCopySize(ctx, copy.ID, "1GiB"))
	must(s.NativeAck(ctx, copy.ID, rNative))
	must(s.RecordVolumeIdentity(ctx, copy.ID, rNative, VolumeIdentityEvidence{Pool: "pool", CreatedAt: created}))
	must(s.Verified(ctx, copy.ID))
	got, err := s.OwnedVolume(ctx, layer, copy.ID)
	must(err)
	if got.Name != "fromsnap" || got.ID == src {
		t.Fatal(got)
	}
	if _, err = s.OwnedVolumeSnapshot(ctx, layer, src, snap.ID); err != nil {
		t.Fatal("source snapshot disappeared", err)
	}

	attach, err := admit("volume_attach", "snapcopy-attach-other", volumeClaim(other), VolumeIntent{VolumeID: other, BoxID: rUUID, Path: "/mnt/logs"}, "box:owned")
	must(err)
	must(s.Claim(ctx, attach.ID))
	must(s.RecordVolumePolicy(ctx, attach.ID, "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"))
	must(s.NativeAck(ctx, attach.ID, rNative))
	must(s.Verified(ctx, attach.ID))

	named, _, err := s.ListOwnedVolumesFiltered(ctx, layer, "", 10, "", "fromsnap", "")
	must(err)
	if len(named) != 1 || named[0].ID != copy.ID {
		t.Fatal(named)
	}
	attached, _, err := s.ListOwnedVolumesFiltered(ctx, layer, "", 10, "", "", "attached")
	must(err)
	if len(attached) != 1 || attached[0].ID != other {
		t.Fatal(attached)
	}
	detached, _, err := s.ListOwnedVolumesFiltered(ctx, layer, "", 10, "", "", "detached")
	must(err)
	if len(detached) != 2 {
		t.Fatal(detached)
	}
	if _, _, err = s.ListOwnedVolumesFiltered(ctx, layer, "", 10, rUUID, "", "detached"); !errors.Is(err, ErrInvalid) {
		t.Fatal("detached combined with box_id", err)
	}
	if _, err = admit("volume_snapshot_copy", "snapcopy-attached-source", volumeNameClaim("blocked"), VolumeIntent{Name: "blocked", VolumeID: other, SnapshotID: snap.ID}, volumeClaim(other)); err == nil {
		t.Fatal("snapshot_copy of attached volume accepted")
	}
}
