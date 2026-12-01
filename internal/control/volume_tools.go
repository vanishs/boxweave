package control

import (
	"context"
	"errors"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

type volumeListInput struct {
	BoxID    string `json:"box_id,omitempty" jsonschema:"List only volumes attached to this exact owned Box (mode=list)."`
	Mode     string `json:"mode"`
	VolumeID string `json:"volume_id,omitempty"`
	Cursor   string `json:"cursor,omitempty"`
	Limit    int    `json:"limit,omitempty"`
}

type volumeView struct {
	state.OwnedVolume
	native.VolumeObservation
}

type volumeListResult struct {
	TrackingID string                `json:"tracking_id"`
	Volumes    []volumeView          `json:"volumes"`
	Snapshots  *[]volumeSnapshotView `json:"snapshots,omitempty"`
	NextCursor string                `json:"next_cursor,omitempty"`
}

type volumeSnapshotView struct {
	state.OwnedVolumeSnapshot
	Available bool `json:"available"`
}

type volumeApplyInput struct {
	Description *string `json:"description,omitempty" jsonschema:"Optional description (create or copy only), up to 512 UTF-8 bytes."`
	mutationBase
	Action     string `json:"action"`
	Name       string `json:"name,omitempty"`
	VolumeID   string `json:"volume_id,omitempty"`
	BoxID      string `json:"box_id,omitempty"`
	Path       string `json:"path,omitempty"`
	SizeGiB    int64  `json:"size_gib,omitempty"`
	SnapshotID string `json:"snapshot_id,omitempty" jsonschema:"Managed snapshot ID for snapshot_restore or snapshot_delete. Requires the exact parent volume_id."`
	ReadOnly   *bool  `json:"readonly,omitempty" jsonschema:"Attach only. Mount the volume read-only; omitted or false keeps the existing writable behavior."`
}

func volumeIdentity(v state.OwnedVolume) native.VolumeIdentity {
	return native.VolumeIdentity{ID: v.ID, Pool: v.Pool, CreatedAt: v.CreatedAt}
}

func nativeVolumeAttachment(v *state.VolumeAttachment) *native.VolumeAttachment {
	if v == nil {
		return nil
	}
	return &native.VolumeAttachment{BoxID: v.BoxID, Name: v.Name, Path: v.Path, ReadOnly: v.ReadOnly}
}

func (s *Service) registerVolumeTools(server *mcp.Server) {
	addStrictTool(server, &mcp.Tool{Name: "volume_list", Description: "List independently owned custom filesystem volumes (mode=list, optional box_id attachment filter), or inspect one volume_id (detail, attachments, usage). Mode=snapshots lists managed snapshots for one volume_id with cursor/limit. Uses exact native identity and attachment observation, not host paths. Configured size is not proof of enforced quota.", Annotations: readToolAnnotations()}, s.listVolumes)
	addStrictTool(server, &mcp.Tool{Name: "volume_apply", Description: "Manage independent filesystem volumes: create(name,size_gib, default 1), copy(volume_id,name), resize(volume_id,size_gib, grow only), attach(volume_id,box_id,path,optional readonly), detach(volume_id,box_id), delete(volume_id). One attachment at a time; copy/resize/delete require detached volume. Poll operation_get; verified create/copy receipts include volume_id. Synchronous Incus responses have no native_operation_id. Box deletion retains independent volume data. Detached snapshot_create(volume_id), snapshot_restore(volume_id,snapshot_id) and snapshot_delete(volume_id,snapshot_id). No host-path mount.", Annotations: mutationAnnotations(true)}, s.applyVolume)
}

func (s *Service) listVolumes(ctx context.Context, req *mcp.CallToolRequest, in volumeListInput) (*mcp.CallToolResult, volumeListResult, error) {
	var out volumeListResult
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return nil, out, err
	}
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	var rows []state.OwnedVolume
	var filterBox state.OwnedBox
	switch in.Mode {
	case "list":
		if in.VolumeID != "" {
			return nil, out, state.ErrInvalid
		}
		if in.BoxID != "" {
			if filterBox, err = s.readOwnedFor(ctx, principal, in.BoxID); err != nil {
				return nil, out, err
			}
		}
		rows, out.NextCursor, err = s.Store.ListOwnedVolumesAttached(ctx, principal.Layer, in.Cursor, in.Limit, in.BoxID)
	case "snapshots":
		if in.VolumeID == "" || in.BoxID != "" {
			return nil, out, state.ErrInvalid
		}
		volume, e := s.Store.OwnedVolume(ctx, principal.Layer, in.VolumeID)
		if e != nil {
			return nil, out, e
		}
		if _, e = s.Native.ObserveVolume(ctx, volumeIdentity(volume), nativeVolumeAttachment(volume.Attachment), false); e != nil {
			return nil, out, e
		}
		snaps, next, e := s.Store.ListOwnedVolumeSnapshots(ctx, principal.Layer, in.VolumeID, in.Cursor, in.Limit)
		if e != nil {
			return nil, out, e
		}
		out.NextCursor = next
		out.TrackingID, e = newTrackingID()
		if e != nil {
			return nil, out, e
		}
		result := make([]volumeSnapshotView, 0, len(snaps))
		for _, snap := range snaps {
			_, e = s.Native.ObserveVolumeSnapshot(ctx, volumeIdentity(volume), native.VolumeSnapshotIdentity{ID: snap.ID, CreatedAt: snap.CreatedAt})
			if e != nil && !errors.Is(e, native.ErrNotOwned) {
				return nil, out, e
			}
			result = append(result, volumeSnapshotView{OwnedVolumeSnapshot: snap, Available: e == nil})
		}
		out.Snapshots = &result
		return privateReadReply(ctx, s, principal.TokenID, out)
	case "detail", "attachments", "usage":
		if in.VolumeID == "" || in.Cursor != "" || in.Limit != 0 || in.BoxID != "" {
			return nil, out, state.ErrInvalid
		}
		var v state.OwnedVolume
		v, err = s.Store.OwnedVolume(ctx, principal.Layer, in.VolumeID)
		rows = []state.OwnedVolume{v}
	default:
		return nil, out, state.ErrInvalid
	}
	if err != nil {
		return nil, out, err
	}
	out.TrackingID, err = newTrackingID()
	if err != nil {
		return nil, out, err
	}
	out.Volumes = make([]volumeView, 0, len(rows))
	for _, v := range rows {
		obs, err := s.Native.ObserveVolume(ctx, volumeIdentity(v), nativeVolumeAttachment(v.Attachment), in.Mode == "usage")
		if err != nil {
			if !errors.Is(err, native.ErrNotOwned) && !errors.Is(err, native.ErrNativeDependents) {
				return nil, out, err
			}
			obs.UsageStatus = "identity_or_attachment_unverified"
			// Do not expose a stale attachment as independently observed.
			v.Attachment = nil
		}
		out.Volumes = append(out.Volumes, volumeView{OwnedVolume: v, VolumeObservation: obs})
	}
	if in.BoxID != "" {
		if _, _, err = s.Native.GetExactBox(ctx, filterBox.Name, filterBox.UUID); err != nil {
			return nil, out, err
		}
		if err = s.recheckBox(ctx, principal, filterBox); err != nil {
			return nil, out, err
		}
	}
	return privateReadReply(ctx, s, principal.TokenID, out)
}

func (s *Service) applyVolume(ctx context.Context, req *mcp.CallToolRequest, in volumeApplyInput) (*mcp.CallToolResult, state.Receipt, error) {
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if !state.IsVolumeAction("volume_"+in.Action) || in.Description != nil && (len(*in.Description) > 512 || in.Action != "create" && in.Action != "copy") {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	if in.Action == "create" && in.SizeGiB == 0 {
		in.SizeGiB = 1
	}
	if in.ReadOnly != nil && in.Action != "attach" || in.Action == "attach" && !native.SafeVolumeMountPath(in.Path) {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	intent := state.VolumeIntent{Description: in.Description, Name: in.Name, VolumeID: in.VolumeID, BoxID: in.BoxID, Path: in.Path, SizeGiB: in.SizeGiB, SnapshotID: in.SnapshotID, ReadOnly: in.ReadOnly != nil && *in.ReadOnly}
	resource := "volume:" + in.VolumeID
	var claims []string
	var box state.OwnedBox
	if in.Action == "create" || in.Action == "copy" {
		if !state.ValidVolumeName(in.Name) {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		resource = "volume-name:" + in.Name
		if in.Action == "copy" {
			claims = append(claims, "volume:"+in.VolumeID)
		}
	}
	if in.Action == "attach" || in.Action == "detach" {
		box, err = s.Store.EnvironmentBoxHistory(ctx, principal.Layer, in.BoxID)
		if err != nil {
			return nil, state.Receipt{}, err
		}
		claims = append(claims, "box:"+box.Name)
	}
	r, err := s.admitEnvironment(ctx, req, "volume_"+in.Action, in.IdempotencyKey, in.BoxID, resource, in.WorkRef, in.AgentRef, intent, claims)
	if err != nil {
		return nil, r, err
	}
	var target, source native.VolumeIdentity
	var prior *native.VolumeAttachment
	var attachedBox native.VolumeAttachment
	var nativeID, policy string
	var copiedSize string
	var snapshot native.VolumeSnapshotIdentity
	syncResult := func(err error) (string, error) {
		if err != nil {
			return "", preflightNative(err)
		}
		return "", state.ErrVolumeSyncAck
	}
	effect := func(ctx context.Context) (string, error) {
		if in.Action != "create" {
			v, e := s.Store.OwnedVolume(ctx, principal.Layer, in.VolumeID)
			if e != nil {
				return "", state.PreDispatchError{Class: "OWNED_VOLUME_UNVERIFIED"}
			}
			source, prior = volumeIdentity(v), nativeVolumeAttachment(v.Attachment)
		}
		switch in.Action {
		case "create", "copy":
			pool := source.Pool
			if in.Action == "create" {
				var e error
				pool, e = s.Native.VolumePool(ctx)
				if e != nil {
					return "", preflightNative(e)
				}
			} else {
				obs, e := s.Native.ObserveVolume(ctx, source, nil, false)
				if e != nil {
					return "", preflightNative(e)
				}
				copiedSize = obs.Size
				if e := s.Store.RecordVolumeCopySize(ctx, r.ID, copiedSize); e != nil {
					return "", state.PreDispatchError{Class: "VOLUME_PREPARATION_UNVERIFIED"}
				}
			}
			target = native.VolumeIdentity{ID: r.ID, Pool: pool}
			if e := s.Store.RecordVolumePreparation(ctx, r.ID, pool); e != nil {
				return "", state.PreDispatchError{Class: "VOLUME_PREPARATION_UNVERIFIED"}
			}
			if in.Action == "create" {
				return syncResult(s.Native.CreateVolumeWithDescription(ctx, target, in.SizeGiB, in.Description))
			}
			id, e := s.Native.CopyVolumeWithDescription(ctx, source, target, in.Description)
			nativeID = id
			return id, preflightNative(e)
		case "snapshot_create", "snapshot_restore", "snapshot_delete":
			action := strings.TrimPrefix(in.Action, "snapshot_")
			snapshot.ID = r.ID
			if action != "create" {
				owned, e := s.Store.OwnedVolumeSnapshot(ctx, principal.Layer, in.VolumeID, in.SnapshotID)
				if e != nil {
					return "", state.PreDispatchError{Class: "OWNED_VOLUME_SNAPSHOT_UNVERIFIED"}
				}
				snapshot = native.VolumeSnapshotIdentity{ID: owned.ID, CreatedAt: owned.CreatedAt}
			}
			id, e := s.Native.ChangeVolumeSnapshot(ctx, source, snapshot, action)
			nativeID = id
			if action == "restore" {
				return syncResult(e)
			}
			return id, preflightNative(e)
		case "resize":
			return syncResult(s.Native.ResizeVolume(ctx, source, in.SizeGiB))
		case "delete":
			return syncResult(s.Native.DeleteVolume(ctx, source))
		case "attach", "detach":
			if e := s.verifyLifecyclePin(ctx, r.ID, box); e != nil {
				return "", state.PreDispatchError{Class: "LIFECYCLE_PIN_UNVERIFIED"}
			}
			attachedBox = native.VolumeAttachment{BoxID: box.UUID, Name: box.Name, Path: in.Path, ReadOnly: intent.ReadOnly}
			if in.Action == "detach" {
				if prior == nil || prior.BoxID != box.UUID {
					return "", state.PreDispatchError{Class: "VOLUME_ATTACHMENT_UNVERIFIED"}
				}
				attachedBox.Path, attachedBox.ReadOnly = prior.Path, prior.ReadOnly
			}
			var e error
			policy, e = s.Native.PrepareVolumeAttachment(ctx, source, attachedBox, prior)
			if e != nil {
				return "", preflightNative(e)
			}
			if e = s.Store.RecordVolumePolicy(ctx, r.ID, policy); e != nil {
				return "", state.PreDispatchError{Class: "VOLUME_PREPARATION_UNVERIFIED"}
			}
			id, e := s.Native.ChangeVolumeAttachment(ctx, source, attachedBox, prior, policy)
			nativeID = id
			return id, preflightNative(e)
		}
		return "", state.PreDispatchError{Class: "VOLUME_ACTION_UNSUPPORTED"}
	}
	verify := func(ctx context.Context) error {
		switch in.Action {
		case "create", "copy":
			var created string
			var e error
			if in.Action == "copy" {
				created, e = s.Native.FinalizeCopiedVolumeDescription(ctx, target, nativeID, in.Description)
			} else {
				created, e = s.Native.VerifyNewVolumeWithDescription(ctx, target, nativeID, in.SizeGiB, in.Description)
			}
			if e != nil {
				return e
			}
			if in.Action == "copy" {
				obs, e := s.Native.ObserveVolume(ctx, target, nil, false)
				if e != nil || obs.Size != copiedSize {
					return native.ErrUnverified
				}
			}
			return s.Store.RecordVolumeIdentity(ctx, r.ID, nativeID, state.VolumeIdentityEvidence{Pool: target.Pool, CreatedAt: created})
		case "snapshot_create", "snapshot_restore", "snapshot_delete":
			created, e := s.Native.VerifyVolumeSnapshot(ctx, source, snapshot, strings.TrimPrefix(in.Action, "snapshot_"), nativeID)
			if e == nil && in.Action == "snapshot_create" {
				return s.Store.RecordVolumeSnapshotIdentity(ctx, r.ID, nativeID, created)
			}
			return e
		case "resize":
			return s.Native.VerifyVolumeSize(ctx, source, in.SizeGiB)
		case "delete":
			return s.Native.VerifyVolumeAbsent(ctx, source)
		case "attach", "detach":
			if e := s.Native.VerifyVolumeAttachment(ctx, source, attachedBox, in.Action == "attach", policy, nativeID); e != nil {
				return e
			}
			return s.verifyLifecyclePin(ctx, r.ID, box)
		}
		return state.ErrInvalid
	}
	r, err = s.submitNative(r, effect, verify)
	return &mcp.CallToolResult{}, r, err
}
