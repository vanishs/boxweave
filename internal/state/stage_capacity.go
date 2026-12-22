package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"

	"golang.org/x/sys/unix"
)

// Keep the existing errors.Is contract for logical reservation exhaustion,
// while distinguishing it from an unresolved operation/resource claim.
var (
	ErrStageReservationCapacity = fmt.Errorf("stage reservation capacity exhausted: %w", ErrResourceLocked)
	ErrStageSpaceLow            = errors.New("stage filesystem available bytes insufficient")
	ErrStageSpaceUnverified     = errors.New("stage filesystem capacity unverified")
)

// Match the existing Exec archive and native directory storage preflights.
// This is a free-space safety margin, not a new physical or logical quota.
const stageSpaceMargin uint64 = 64 << 20

func stageAvailableBytes(blocks uint64, blockSize int64) (uint64, error) {
	if blockSize <= 0 || blocks > ^uint64(0)/uint64(blockSize) {
		return 0, ErrStageSpaceUnverified
	}
	return blocks * uint64(blockSize), nil
}

func stageSpaceFits(free uint64, requested int64) error {
	if requested < 0 {
		return ErrInvalid
	}
	if free < stageSpaceMargin || uint64(requested) > free-stageSpaceMargin {
		return ErrStageSpaceLow
	}
	return nil
}

// Observe the actual private stage directory, or its verified parent when
// absent. Never create a directory, follow a link or use the native pool's
// filesystem as a proxy. The result is not quota or allocation proof.
func stageFilesystemSpace(path string) (uint64, error) {
	if path == "" || !filepath.IsAbs(path) {
		return 0, ErrStageSpaceUnverified
	}
	before, e := os.Lstat(path)
	if errors.Is(e, os.ErrNotExist) {
		path = filepath.Dir(path)
		before, e = os.Lstat(path)
	}
	if e != nil || !validPrivateStageDirectory(before) {
		return 0, ErrStageSpaceUnverified
	}
	// Parent must be physical, just as when opening the controller DB.
	physical, e := filepath.EvalSymlinks(path)
	if e != nil || physical != path {
		return 0, ErrStageSpaceUnverified
	}
	root, e := os.OpenRoot(path)
	if e != nil {
		return 0, ErrStageSpaceUnverified
	}
	defer root.Close()
	f, e := root.Open(".")
	if e != nil {
		return 0, ErrStageSpaceUnverified
	}
	defer f.Close()
	after, e := f.Stat()
	if e != nil || !os.SameFile(before, after) || !validPrivateStageDirectory(after) {
		return 0, ErrStageSpaceUnverified
	}
	return stageFileSpace(f)
}

// Used on an already verified, pinned stage descriptor. This is an
// observation, not a reservation and not proof of physical quota.
func stageFileSpace(f *os.File) (uint64, error) {
	var fs unix.Statfs_t
	if f == nil || unix.Fstatfs(int(f.Fd()), &fs) != nil {
		return 0, ErrStageSpaceUnverified
	}
	return stageAvailableBytes(fs.Bavail, fs.Bsize)
}

// Fresh admission only, after replay and typed validation, before insertion.
// Known begin size or the next chunk is checked; no read or cleanup is gated.
// Existing logical reservations remain authoritative, including UNKNOWN.
// Compare the single new known allocation with observed free bytes; never
// subtract already-materialized bytes a second time. For unknown export size
// require the safety margin only; the existing worst-case logical reservation
// and bounded writer remain in force. Real EDQUOT/ENOSPC can still occur.
func (s *Store) checkStageAdmission(ctx context.Context, a Admission) error {
	var path string
	var requested int64
	switch a.Action {
	case "artifact_begin", "artifact_chunk":
		var in ArtifactIntent
		if json.Unmarshal(a.SafeIntent, &in) != nil || !in.valid(a.Action) {
			return ErrInvalid
		}
		path, requested = s.artifactDirectory(), in.Size
	case "backup_export", "image_export", "artifact_from_file", "volume_export", "volume_file_export":
		path = s.artifactDirectory()
	case "box_file_transfer":
		if a.Transfer == nil || (a.Transfer.Request.Mode != "begin" && a.Transfer.Request.Mode != "chunk") {
			return nil
		}
		path, requested = s.transferDirectory(), a.Transfer.Request.Size
	default:
		return nil
	}
	if e := ctx.Err(); e != nil {
		return e
	}
	if s.auditReadOnly || s.execArchiveDir == "" {
		return ErrStageSpaceUnverified
	}
	free, e := stageFilesystemSpace(path)
	if e != nil {
		return e
	}
	return stageSpaceFits(free, requested)
}

// Report quotas and statfs separately; never add the two available-space
// values (the stage directories may share a filesystem). Counts for file
// stages are controller-wide, not a per-Project storage entitlement.
type StageCapacity struct {
	Scope            string  `json:"scope"`
	MaxBytes         int64   `json:"max_reserved_bytes"`
	MaxObjects       int64   `json:"max_objects"`
	ReservedBytes    int64   `json:"reserved_bytes"`
	ReservedObjects  int64   `json:"reserved_objects"`
	FilesystemStatus string  `json:"filesystem_status"`
	AvailableBytes   *uint64 `json:"filesystem_available_bytes,omitempty"`
}
type StageCapacityReport struct {
	Artifacts         StageCapacity `json:"artifacts"`
	FileTransfers     StageCapacity `json:"file_transfers"`
	SafetyMarginBytes uint64        `json:"filesystem_safety_margin_bytes"`
}

func observeStageFilesystem(path string, c *StageCapacity) {
	c.FilesystemStatus = "UNVERIFIED"
	if free, e := stageFilesystemSpace(path); e == nil {
		c.AvailableBytes = &free
		c.FilesystemStatus = "OBSERVED"
		if free < stageSpaceMargin {
			c.FilesystemStatus = "LOW"
		}
	}
}
func readTransferReservation(ctx context.Context, q credentialRowQuery) (int64, int64, error) {
	var n, reserved int64
	released, err := effectiveClaimReleasedPredicate(ctx, q)
	if err != nil {
		return 0, 0, err
	}
	e := q.QueryRowContext(ctx, "SELECT count(*),coalesce(sum(total_bytes),0) FROM file_transfers t WHERE t.stage_released=0 AND NOT ("+unlockedUnknownTransferSQL(released)+")").Scan(&n, &reserved)
	if e == nil && (n < 0 || reserved < 0) {
		e = ErrState
	}
	return n, reserved, e
}
func (s *Store) ReadStageCapacity(ctx context.Context, project string) (StageCapacityReport, error) {
	var out StageCapacityReport
	if s == nil || s.auditReadOnly || s.execArchiveDir == "" || project == "" {
		return out, ErrInvalid
	}
	tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return out, e
	}
	defer tx.Rollback()
	n, bytes, e := readArtifactReservation(ctx, tx, project)
	if e != nil {
		return out, e
	}
	out.Artifacts = StageCapacity{Scope: "PROJECT", MaxBytes: ArtifactMaxReservedBytes, MaxObjects: ArtifactMaxObjects, ReservedBytes: bytes, ReservedObjects: n}
	n, bytes, e = readTransferReservation(ctx, tx)
	if e != nil {
		return StageCapacityReport{}, e
	}
	out.FileTransfers = StageCapacity{Scope: "CONTROLLER", MaxBytes: TransferMaxReservedBytes, MaxObjects: TransferMaxStages, ReservedBytes: bytes, ReservedObjects: n}
	if e = tx.Commit(); e != nil {
		return StageCapacityReport{}, e
	}
	out.SafetyMarginBytes = stageSpaceMargin
	observeStageFilesystem(s.artifactDirectory(), &out.Artifacts)
	observeStageFilesystem(s.transferDirectory(), &out.FileTransfers)
	return out, ctx.Err()
}
