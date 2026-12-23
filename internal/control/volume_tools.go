package control

import (
	"context"
	"errors"
	"io"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/resourcepolicy"
	"github.com/vanishs/boxweave/internal/state"
)

type volumeListInput struct {
	File       *volumeFileQuery `json:"file,omitempty" jsonschema:"Required only for mode=files: bounded detached Volume file observation."`
	BackupID   string           `json:"backup_id,omitempty" jsonschema:"Exact managed backup ID; only with mode=backups and volume_id."`
	BoxID      string           `json:"box_id,omitempty" jsonschema:"List only volumes attached to this exact owned Box (mode=list)."`
	Name       string           `json:"name,omitempty" jsonschema:"Exact owned Volume name (mode=list); filtered before pagination."`
	Attachment string           `json:"attachment,omitempty" jsonschema:"List filter attached or detached. Detached cannot combine with box_id."`
	Mode       string           `json:"mode"`
	VolumeID   string           `json:"volume_id,omitempty"`
	Cursor     string           `json:"cursor,omitempty"`
	Limit      int              `json:"limit,omitempty"`
}

type volumeView struct {
	state.OwnedVolume
	native.VolumeObservation
}

type volumeListResult struct {
	File       workflowMap           `json:"file,omitempty"`
	TrackingID string                `json:"tracking_id"`
	Volumes    []volumeView          `json:"volumes"`
	Snapshots  *[]volumeSnapshotView `json:"snapshots,omitempty"`
	Backups    *[]volumeBackupView   `json:"backups,omitempty"`
	NextCursor string                `json:"next_cursor,omitempty"`
}

type volumeBackupView struct {
	state.OwnedVolumeBackup
	Observation *native.VolumeBackupObservation `json:"observation,omitempty"`
	Available   bool                            `json:"available"`
}

type volumeSnapshotView struct {
	state.OwnedVolumeSnapshot
	native.VolumeSnapshotObservation
	Available bool `json:"available"`
}

type volumeApplyInput struct {
	File           *volumeFileMutation `json:"file,omitempty" jsonschema:"Detached Volume file_create, file_mkdir, file_export, file_import or exclusive directory-tree copy; path and optional inline create content/permissions."`
	SourceVolumeID string              `json:"source_volume_id,omitempty" jsonschema:"file_tree_copy: exact detached source Volume ID."`
	Description    *string             `json:"description,omitempty" jsonschema:"Optional description (create, copy, snapshot_copy, update or snapshot_update), up to 512 UTF-8 bytes."`
	mutationBase
	Action     string `json:"action"`
	ExpiresAt  string `json:"expires_at,omitempty" jsonschema:"Future RFC3339 expiry for snapshot_create, snapshot_update or backup_create; omitted retains native default/current value."`
	Name       string `json:"name,omitempty"`
	VolumeID   string `json:"volume_id,omitempty"`
	BoxID      string `json:"box_id,omitempty" jsonschema:"attach/detach: exact target Box UUID. file_tree_import/export: exact owned Box UUID."`
	Path       string `json:"path,omitempty" jsonschema:"attach: absolute guest mount path. file_tree_import: source Box directory. file_tree_export: destination Box directory. file_tree_copy: source Volume directory."`
	SizeGiB    int64  `json:"size_gib,omitempty"`
	ArtifactID string `json:"artifact_id,omitempty" jsonschema:"Import: sealed volume_backup Artifact ID; file_import: sealed file Artifact ID."`
	BackupID   string `json:"backup_id,omitempty" jsonschema:"Managed backup ID for backup_delete or optional named export; requires exact parent volume_id."`
	SnapshotID string `json:"snapshot_id,omitempty" jsonschema:"Managed snapshot ID for snapshot_restore, snapshot_delete, snapshot_update or snapshot_copy. Requires the exact parent volume_id."`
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
	addStrictTool(server, &mcp.Tool{Name: "volume_list", Description: "List owned filesystem Volumes (optional Box, name or attachment filter), or inspect detail/attachments/usage. snapshots/backups lists paged children; backups accepts backup_id for exact detail. files browses, reads or searches a detached Volume without a Box. Usage counters and selected shared pool space/Project allocations are bounded observations: missing is unknown, free pool space is not writable headroom, configured size is not quota proof.", Annotations: readToolAnnotations()}, s.listVolumes)
	addStrictTool(server, &mcp.Tool{Name: "volume_apply", Description: "Manage independent filesystem Volumes: create/copy/snapshot_copy, grow-only resize, update, attach/detach, delete; one attachment at a time. Copy/snapshot_copy/resize/update/delete, snapshots, backups, export and file actions require detached Volume. Box deletion retains Volume data; remove native backups before deleting Volume. snapshot_create/restore/delete/update manage snapshots and expiry; snapshot_copy creates a new independent Volume from a snapshot without changing the original. backup_create/delete manage portable Volume-only backups. export seals a volume_backup Artifact (optional backup_id; otherwise streams directly); import creates a fresh Volume from sealed archive. file_create (up to 64 KiB), file_mkdir, file_export to opaque Artifact and exclusive file_import from sealed file (up to 128 MiB); no overwrite or Host mount. file_tree_import/export/copy exclusively copy a directory tree among a detached Volume and a Box or another detached Volume, with the same byte/entry/depth caps as box_file_transfer copy_tree. Verified create/copy/snapshot_copy/import returns volume_id; child creates identify resources. Synchronous Incus effects may have no native_operation_id.", Annotations: mutationAnnotations(true)}, s.applyVolume)
}

func (s *Service) listVolumes(ctx context.Context, req *mcp.CallToolRequest, in volumeListInput) (*mcp.CallToolResult, volumeListResult, error) {
	var out volumeListResult
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return nil, out, err
	}
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	if in.BackupID != "" && in.Mode != "backups" {
		return nil, out, state.ErrInvalid
	}
	if in.Name != "" && (in.Mode != "list" || !state.ValidVolumeName(in.Name)) || in.Attachment != "" && (in.Mode != "list" || in.Attachment != "attached" && in.Attachment != "detached") || in.Attachment == "detached" && in.BoxID != "" {
		return nil, out, state.ErrInvalid
	}
	if in.Mode == "files" {
		if in.File == nil || in.BoxID != "" || in.BackupID != "" || in.Cursor != "" || in.Limit != 0 || in.VolumeID == "" || in.Name != "" || in.Attachment != "" {
			return nil, out, state.ErrInvalid
		}
		out.File, err = s.observeVolumeFiles(ctx, principal, in.VolumeID, *in.File)
		if err != nil {
			return nil, out, err
		}
		out.TrackingID, err = newTrackingID()
		if err != nil {
			return nil, out, err
		}
		return privateReadReply(ctx, s, principal.TokenID, out)
	}
	if in.File != nil {
		return nil, out, state.ErrInvalid
	}
	var rows []state.OwnedVolume
	var filterBox state.OwnedBox
	var session *native.BoxObservationSession
	switch in.Mode {
	case "list":
		if in.VolumeID != "" {
			return nil, out, state.ErrInvalid
		}
		if in.BoxID != "" {
			if filterBox, err = s.readOwnedLedgerFor(ctx, principal, in.BoxID); err != nil {
				return nil, out, err
			}
			session, err = s.Native.NewBoxObservationSession(ctx)
			if err != nil {
				return nil, out, err
			}
			if _, err = session.Basic(filterBox.Name, filterBox.UUID); err != nil {
				return nil, out, err
			}
		}
		rows, out.NextCursor, err = s.Store.ListOwnedVolumesFiltered(ctx, principal.Layer, in.Cursor, in.Limit, in.BoxID, in.Name, in.Attachment)
	case "backups":
		if in.VolumeID == "" || in.BoxID != "" || in.Name != "" || in.Attachment != "" || in.BackupID != "" && (in.Cursor != "" || in.Limit != 0) {
			return nil, out, state.ErrInvalid
		}
		volume, e := s.Store.OwnedVolume(ctx, principal.Layer, in.VolumeID)
		if e != nil {
			return nil, out, e
		}
		var backups []state.OwnedVolumeBackup
		if in.BackupID != "" {
			item, e := s.Store.OwnedVolumeBackup(ctx, principal.Layer, volume.ID, in.BackupID)
			if e != nil {
				return nil, out, e
			}
			backups = []state.OwnedVolumeBackup{item}
		} else {
			backups, out.NextCursor, e = s.Store.ListOwnedVolumeBackups(ctx, principal.Layer, volume.ID, in.Cursor, in.Limit)
			if e != nil {
				return nil, out, e
			}
		}
		out.TrackingID, e = newTrackingID()
		if e != nil {
			return nil, out, e
		}
		session, e := s.Native.NewBoxObservationSession(ctx)
		if e != nil {
			return nil, out, e
		}
		identities := make([]native.VolumeBackupIdentity, 0, len(backups))
		for _, item := range backups {
			identities = append(identities, native.VolumeBackupIdentity{ID: item.ID, CreatedAt: item.CreatedAt})
		}
		samples, e := session.VolumeBackupSamples(volumeIdentity(volume), nativeVolumeAttachment(volume.Attachment), identities)
		if e != nil {
			return nil, out, e
		}
		result := make([]volumeBackupView, 0, len(backups))
		for i, item := range backups {
			obs, e := samples[i].Observation, samples[i].Err
			if e != nil && !errors.Is(e, native.ErrNotOwned) {
				return nil, out, e
			}
			view := volumeBackupView{OwnedVolumeBackup: item, Available: e == nil}
			if e == nil {
				view.Observation = &obs
			}
			result = append(result, view)
		}
		out.Backups = &result
		return privateReadReply(ctx, s, principal.TokenID, out)
	case "snapshots":
		if in.VolumeID == "" || in.BoxID != "" || in.Name != "" || in.Attachment != "" {
			return nil, out, state.ErrInvalid
		}
		volume, e := s.Store.OwnedVolume(ctx, principal.Layer, in.VolumeID)
		if e != nil {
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
		session, e := s.Native.NewBoxObservationSession(ctx)
		if e != nil {
			return nil, out, e
		}
		identities := make([]native.VolumeSnapshotIdentity, 0, len(snaps))
		for _, snap := range snaps {
			identities = append(identities, native.VolumeSnapshotIdentity{ID: snap.ID, CreatedAt: snap.CreatedAt})
		}
		samples, e := session.VolumeSnapshotSamples(volumeIdentity(volume), nativeVolumeAttachment(volume.Attachment), identities)
		if e != nil {
			return nil, out, e
		}
		result := make([]volumeSnapshotView, 0, len(snaps))
		for i, snap := range snaps {
			obs, e := samples[i].Observation, samples[i].Err
			if e != nil && !errors.Is(e, native.ErrNotOwned) {
				return nil, out, e
			}
			result = append(result, volumeSnapshotView{OwnedVolumeSnapshot: snap, VolumeSnapshotObservation: obs, Available: e == nil})
		}

		out.Snapshots = &result
		return privateReadReply(ctx, s, principal.TokenID, out)
	case "detail", "attachments", "usage":
		if in.VolumeID == "" || in.Cursor != "" || in.Limit != 0 || in.BoxID != "" || in.Name != "" || in.Attachment != "" {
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
	if len(rows) == 0 && in.BoxID == "" {
		return privateReadReply(ctx, s, principal.TokenID, out)
	}
	if session == nil {
		session, err = s.Native.NewBoxObservationSession(ctx)
		if err != nil {
			return nil, out, err
		}
	}
	for _, v := range rows {
		obs, err := session.Volume(volumeIdentity(v), nativeVolumeAttachment(v.Attachment), in.Mode == "usage")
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
		if _, err = session.Basic(filterBox.Name, filterBox.UUID); err != nil {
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
	if !state.IsVolumeAction("volume_"+in.Action) || in.Description != nil && (len(*in.Description) > 512 || in.Action != "create" && in.Action != "copy" && in.Action != "snapshot_copy" && in.Action != "import" && in.Action != "update" && in.Action != "snapshot_update") {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	if in.Action == "create" && in.SizeGiB == 0 {
		in.SizeGiB = resourcepolicy.DefaultVolumeGiB
	}
	if in.ReadOnly != nil && in.Action != "attach" || in.Action == "attach" && !native.SafeVolumeMountPath(in.Path) {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	var expiry *time.Time
	if in.ExpiresAt != "" {
		t, e := time.Parse(time.RFC3339, in.ExpiresAt)
		if e != nil || t.IsZero() || t.Nanosecond() != 0 || (in.Action != "snapshot_create" && in.Action != "snapshot_update" && in.Action != "backup_create") {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		t = t.UTC()
		in.ExpiresAt = t.Format(time.RFC3339)
		expiry = &t
	}
	intent := state.VolumeIntent{Description: in.Description, ExpiresAt: in.ExpiresAt, Name: in.Name, VolumeID: in.VolumeID, BoxID: in.BoxID, Path: in.Path, SizeGiB: in.SizeGiB, SnapshotID: in.SnapshotID, BackupID: in.BackupID, ImportArtifactID: in.ArtifactID, SourceVolumeID: in.SourceVolumeID, ReadOnly: in.ReadOnly != nil && *in.ReadOnly}
	payload, err := prepareVolumeFileMutation(in, &intent)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	resource := "volume:" + in.VolumeID
	var claims []string
	var box state.OwnedBox
	if in.Action == "create" || in.Action == "copy" || in.Action == "snapshot_copy" || in.Action == "import" {
		if !state.ValidVolumeName(in.Name) {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		resource = "volume-name:" + in.Name
		if in.Action == "copy" || in.Action == "snapshot_copy" {
			claims = append(claims, "volume:"+in.VolumeID)
		}
		if in.Action == "import" {
			claims = append(claims, "artifact:"+in.ArtifactID)
		}
	}
	if in.Action == "file_import" {
		claims = append(claims, "artifact:"+in.ArtifactID)
	}
	admitBox := in.BoxID
	if in.Action == "attach" || in.Action == "detach" || in.Action == "file_tree_import" || in.Action == "file_tree_export" {
		box, err = s.Store.EnvironmentBoxHistory(ctx, principal.Layer, in.BoxID)
		if err != nil {
			return nil, state.Receipt{}, err
		}
		claims = append(claims, "box:"+box.Name)
		if in.Action == "file_tree_import" || in.Action == "file_tree_export" {
			admitBox = ""
		}
		original, already, replayErr := s.replayEnvironment(ctx, req, "volume_"+in.Action, in.IdempotencyKey, admitBox, resource, in.WorkRef, in.AgentRef, intent, claims)
		if replayErr != nil {
			return nil, state.Receipt{}, replayErr
		}
		if already {
			return &mcp.CallToolResult{}, original, nil
		}
		if box.State == "OWNED" {
			if err = s.refusePausedBox(ctx, box); err != nil {
				return nil, state.Receipt{}, err
			}
		}
	}
	if in.Action == "file_tree_copy" {
		if in.SourceVolumeID == "" {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		if in.SourceVolumeID != in.VolumeID {
			claims = append(claims, "volume:"+in.SourceVolumeID)
		}
		admitBox = ""
	}
	r, err := s.admitEnvironment(ctx, req, "volume_"+in.Action, in.IdempotencyKey, admitBox, resource, in.WorkRef, in.AgentRef, intent, claims)
	if err != nil {
		return nil, r, err
	}
	if in.Action == "file_export" {
		if !r.Duplicate {
			err = s.worker().SubmitVolumeFileExport(r.ID, func(ctx context.Context, writer io.WriteSeeker) (int64, error) {
				if err := s.Store.RequireActiveTokenID(ctx, principal.TokenID); err != nil {
					return 0, err
				}
				v, err := s.Store.OwnedVolume(ctx, principal.Layer, in.VolumeID)
				if err != nil || v.Attachment != nil {
					return 0, state.ErrResourceLocked
				}
				obs, err := s.Native.VolumeFiles(volumeIdentity(v)).Export(ctx, intent.FilePath, writer)
				return obs.Bytes, err
			})
		}
		return &mcp.CallToolResult{}, r, err
	}
	if in.Action == "export" {
		if !r.Duplicate {
			err = s.worker().SubmitVolumeExport(r.ID, func(ctx context.Context, writer io.WriteSeeker) (int64, error) {
				if err := s.Store.RequireActiveTokenID(ctx, principal.TokenID); err != nil {
					return 0, err
				}
				v, err := s.Store.OwnedVolume(ctx, principal.Layer, in.VolumeID)
				if err != nil {
					return 0, err
				}
				var b *native.VolumeBackupIdentity
				if in.BackupID != "" {
					owned, err := s.Store.OwnedVolumeBackup(ctx, principal.Layer, v.ID, in.BackupID)
					if err != nil {
						return 0, err
					}
					b = &native.VolumeBackupIdentity{ID: owned.ID, CreatedAt: owned.CreatedAt}
				}
				return s.Native.ExportVolumeBackup(ctx, volumeIdentity(v), b, writer)
			}, func(ctx context.Context, f io.ReadSeeker) error {
				return native.ValidateVolumeBackup(ctx, f, "bw-vol-"+in.VolumeID)
			})
		}
		return &mcp.CallToolResult{}, r, err
	}
	var target, source native.VolumeIdentity
	var prior *native.VolumeAttachment
	var attachedBox native.VolumeAttachment
	var nativeID, policy string
	var copiedSize string
	var snapshot native.VolumeSnapshotIdentity
	var backup native.VolumeBackupIdentity
	var fileArtifact state.Artifact
	syncResult := func(err error) (string, error) {
		if err != nil {
			return "", preflightNative(err)
		}
		return "", state.ErrVolumeSyncAck
	}
	effect := func(ctx context.Context) (string, error) {
		if in.Action != "create" && in.Action != "import" {
			v, e := s.Store.OwnedVolume(ctx, principal.Layer, in.VolumeID)
			if e != nil {
				return "", state.PreDispatchError{Class: "OWNED_VOLUME_UNVERIFIED"}
			}
			source, prior = volumeIdentity(v), nativeVolumeAttachment(v.Attachment)
		}
		switch in.Action {
		case "file_tree_import", "file_tree_export", "file_tree_copy":
			if err := s.Store.RequireActiveTokenID(ctx, principal.TokenID); err != nil {
				return "", state.PreDispatchError{Class: "VOLUME_FILE_AUTHORIZATION_UNVERIFIED"}
			}
			auth := func() error { return s.Store.RequireActiveTokenID(ctx, principal.TokenID) }
			var e error
			switch in.Action {
			case "file_tree_import":
				_, e = s.Native.CopyBoxTreeToVolume(ctx, box.Name, box.UUID, intent.Path, source, intent.FilePath, auth)
			case "file_tree_export":
				_, e = s.Native.CopyVolumeTreeToBox(ctx, source, intent.FilePath, box.Name, box.UUID, intent.Path, auth)
			default:
				srcVol, err := s.Store.OwnedVolume(ctx, principal.Layer, intent.SourceVolumeID)
				if err != nil || srcVol.Attachment != nil {
					return "", state.PreDispatchError{Class: "OWNED_VOLUME_UNVERIFIED"}
				}
				_, e = s.Native.CopyVolumeTree(ctx, volumeIdentity(srcVol), source, intent.Path, intent.FilePath, auth)
			}
			if errors.Is(e, native.ErrGuestFileExists) {
				return "", state.PreDispatchError{Class: "SFTP_EXCLUSIVE_TARGET_EXISTS"}
			}
			if errors.Is(e, native.ErrGuestTreeTooLarge) {
				return "", state.PreDispatchError{Class: "SFTP_TRANSFER_SIZE_LIMIT"}
			}
			if errors.Is(e, native.ErrGuestFilePreDispatchDenied) {
				return "", state.PreDispatchError{Class: "SFTP_VOLUME_FILE_PREFLIGHT_DENIED"}
			}
			if e != nil {
				return "", e
			}
			return "", state.ErrVolumeSyncAck
		case "file_create", "file_mkdir", "file_import":
			if err := s.Store.RequireActiveTokenID(ctx, principal.TokenID); err != nil {
				return "", state.PreDispatchError{Class: "VOLUME_FILE_AUTHORIZATION_UNVERIFIED"}
			}
			engine := s.Native.VolumeFiles(source)
			var e error
			if in.Action == "file_mkdir" {
				e = engine.Mkdir(ctx, intent.FilePath)
			} else if in.Action == "file_import" {
				f, a, err := s.Store.OpenVolumeFileArtifact(ctx, principal.Layer, in.ArtifactID, r.ID)
				if err != nil {
					return "", state.PreDispatchError{Class: "IMPORT_ARTIFACT_UNVERIFIED"}
				}
				defer f.Close()
				fileArtifact = a
				e = engine.Publish(ctx, intent.FilePath, f, a.Size, a.SHA256, func() error {
					return s.Store.RequireActiveTokenID(ctx, principal.TokenID)
				})
			} else {
				e = engine.Create(ctx, intent.FilePath, payload, in.File.Permissions)
			}
			if errors.Is(e, native.ErrGuestFileExists) {
				return "", state.PreDispatchError{Class: "SFTP_EXCLUSIVE_TARGET_EXISTS"}
			}
			if errors.Is(e, native.ErrGuestFilePreDispatchDenied) {
				return "", state.PreDispatchError{Class: "SFTP_VOLUME_FILE_PREFLIGHT_DENIED"}
			}
			if e != nil {
				return "", e
			}
			return "", state.ErrVolumeSyncAck
		case "import":
			pool, e := s.Native.VolumePool(ctx)
			if e != nil {
				return "", preflightNative(e)
			}
			target = native.VolumeIdentity{ID: r.ID, Pool: pool}
			f, e := s.Store.OpenVolumeArtifactForImport(ctx, principal.Layer, in.ArtifactID, r.ID)
			if e != nil {
				return "", state.PreDispatchError{Class: "IMPORT_ARTIFACT_UNVERIFIED"}
			}
			defer f.Close()
			if e = s.Store.RecordVolumePreparation(ctx, r.ID, pool); e != nil {
				return "", state.PreDispatchError{Class: "VOLUME_PREPARATION_UNVERIFIED"}
			}
			id, e := s.Native.ImportVolumeBackup(ctx, target, f, in.SizeGiB, in.Description, state.ArtifactMaxBytes)
			nativeID = id
			return id, preflightNative(e)
		case "create", "copy", "snapshot_copy":
			pool := source.Pool
			if in.Action == "create" {
				var e error
				pool, e = s.Native.VolumePool(ctx)
				if e != nil {
					return "", preflightNative(e)
				}
			} else if in.Action == "copy" {
				obs, e := s.Native.ObserveVolume(ctx, source, nil, false)
				if e != nil {
					return "", preflightNative(e)
				}
				copiedSize = obs.Size
				if e := s.Store.RecordVolumeCopySize(ctx, r.ID, copiedSize); e != nil {
					return "", state.PreDispatchError{Class: "VOLUME_PREPARATION_UNVERIFIED"}
				}
			} else {
				owned, e := s.Store.OwnedVolumeSnapshot(ctx, principal.Layer, in.VolumeID, in.SnapshotID)
				if e != nil {
					return "", state.PreDispatchError{Class: "OWNED_VOLUME_SNAPSHOT_UNVERIFIED"}
				}
				snapshot = native.VolumeSnapshotIdentity{ID: owned.ID, CreatedAt: owned.CreatedAt}
				obs, e := s.Native.ObserveVolumeSnapshotMetadata(ctx, source, snapshot)
				if e != nil {
					return "", preflightNative(e)
				}
				copiedSize = obs.ConfiguredSize
				if copiedSize == "" {
					return "", state.PreDispatchError{Class: "VOLUME_PREPARATION_UNVERIFIED"}
				}
				if e := s.Store.RecordVolumeSnapshotCopySize(ctx, r.ID, copiedSize); e != nil {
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
			if in.Action == "snapshot_copy" {
				id, size, e := s.Native.CopyVolumeSnapshotWithDescription(ctx, source, snapshot, target, in.Description)
				nativeID = id
				if e == nil && size != "" && size != copiedSize {
					return id, native.ErrUnverified
				}
				return id, preflightNative(e)
			}
			id, e := s.Native.CopyVolumeWithDescription(ctx, source, target, in.Description)
			nativeID = id
			return id, preflightNative(e)
		case "backup_create", "backup_delete":
			action := strings.TrimPrefix(in.Action, "backup_")
			backup.ID = r.ID
			if action == "delete" {
				owned, e := s.Store.OwnedVolumeBackup(ctx, principal.Layer, in.VolumeID, in.BackupID)
				if e != nil {
					return "", state.PreDispatchError{Class: "OWNED_VOLUME_BACKUP_UNVERIFIED"}
				}
				backup = native.VolumeBackupIdentity{ID: owned.ID, CreatedAt: owned.CreatedAt}
			}
			id, e := s.Native.ChangeVolumeBackup(ctx, source, backup, action, expiry)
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
			id, e := s.Native.ChangeVolumeSnapshotWithExpiry(ctx, source, snapshot, action, expiry)
			nativeID = id
			if action == "restore" {
				return syncResult(e)
			}
			return id, preflightNative(e)
		case "update", "snapshot_update":
			var snap *native.VolumeSnapshotIdentity
			if in.Action == "snapshot_update" {
				owned, e := s.Store.OwnedVolumeSnapshot(ctx, principal.Layer, in.VolumeID, in.SnapshotID)
				if e != nil {
					return "", state.PreDispatchError{Class: "OWNED_VOLUME_SNAPSHOT_UNVERIFIED"}
				}
				snapshot = native.VolumeSnapshotIdentity{ID: owned.ID, CreatedAt: owned.CreatedAt}
				snap = &snapshot
			}
			return syncResult(s.Native.ChangeVolumeMetadata(ctx, source, snap, in.Description, expiry, func(expected string) error {
				if e := s.Store.RecordVolumePolicy(ctx, r.ID, expected); e != nil {
					return state.PreDispatchError{Class: "VOLUME_PREPARATION_UNVERIFIED"}
				}
				policy = expected
				return nil
			}))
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
		case "file_import":
			return s.Native.VerifyVolumeFile(ctx, source, intent.FilePath, fileArtifact.Size, fileArtifact.SHA256, 0)
		case "file_tree_import", "file_tree_copy":
			return s.Native.VolumeFiles(source).DirectoryExists(ctx, intent.FilePath)
		case "file_tree_export":
			return s.Native.BoxFiles(box.Name, box.UUID).DirectoryExists(ctx, intent.Path)
		case "file_create", "file_mkdir":
			return s.Native.VerifyVolumeFile(ctx, source, intent.FilePath, intent.FileBytes, intent.FileSHA256, intent.FilePermissions)
		case "import":
			created, e := s.Native.VerifyImportedVolume(ctx, target, nativeID, in.SizeGiB, in.Description)
			if e != nil {
				return e
			}
			return s.Store.RecordVolumeIdentity(ctx, r.ID, nativeID, state.VolumeIdentityEvidence{Pool: target.Pool, CreatedAt: created})
		case "create", "copy", "snapshot_copy":
			var created string
			var e error
			if in.Action == "copy" || in.Action == "snapshot_copy" {
				created, e = s.Native.FinalizeCopiedVolume(ctx, target, nativeID, in.Description, copiedSize)
			} else {
				created, e = s.Native.VerifyNewVolumeWithDescription(ctx, target, nativeID, in.SizeGiB, in.Description)
			}
			if e != nil {
				return e
			}

			return s.Store.RecordVolumeIdentity(ctx, r.ID, nativeID, state.VolumeIdentityEvidence{Pool: target.Pool, CreatedAt: created})
		case "backup_create", "backup_delete":
			created, e := s.Native.VerifyVolumeBackup(ctx, source, backup, strings.TrimPrefix(in.Action, "backup_"), nativeID, expiry)
			if e == nil && in.Action == "backup_create" {
				return s.Store.RecordVolumeBackupIdentity(ctx, r.ID, nativeID, created)
			}
			return e
		case "snapshot_create", "snapshot_restore", "snapshot_delete":
			created, e := s.Native.VerifyVolumeSnapshotWithExpiry(ctx, source, snapshot, strings.TrimPrefix(in.Action, "snapshot_"), nativeID, expiry)
			if e == nil && in.Action == "snapshot_create" {

				return s.Store.RecordVolumeSnapshotIdentity(ctx, r.ID, nativeID, created)
			}
			return e
		case "update", "snapshot_update":
			var snap *native.VolumeSnapshotIdentity
			if in.Action == "snapshot_update" {
				snap = &snapshot
			}
			return s.Native.VerifyVolumeMetadata(ctx, source, snap, policy)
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
