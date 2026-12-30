package state

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"hash"
	"io"
	"os"
	"time"
)

// Export has no native Operation ID. Reserve the maximum before reading
// the native stream; only a fully synced and read-back digest seals it.
const artifactExportEvidence = "ARTIFACT_EXPORT:"

type ImageExportProvenance struct {
	Format            string `json:"format,omitempty"`
	SourceFingerprint string `json:"source_fingerprint,omitempty"`
}

func (p ImageExportProvenance) valid(digest string) bool {
	return validImageFingerprint(p.SourceFingerprint) && (((p.Format == "incus_unified_gzip" || p.Format == "incus_unified_zstd") && p.SourceFingerprint == digest) || p.Format == "incus_split_squashfs_v1")
}

type artifactExportRecord struct {
	ImageExportProvenance
	Size   int64  `json:"size"`
	SHA256 string `json:"sha256"`
	Device string `json:"device"`
	Inode  string `json:"inode"`
}

func readArtifactReservation(ctx context.Context, q artifactQuery, project string) (int64, int64, error) {
	var count, size, invalid int64
	// Preserve conservative maximum reservations for exports with missing
	// size evidence. Do not coerce malformed or absent begin sizes into zero,
	// or let one negative row offset other valid outstanding reservations.
	released, err := effectiveClaimReleasedPredicate(ctx, q)
	if err != nil {
		return 0, 0, err
	}
	e := q.QueryRowContext(ctx, `WITH reserved AS (
 SELECT b.action, CASE WHEN b.action='artifact_begin' THEN json_extract(b.safe_intent,'$.size')
 WHEN b.state='SUCCEEDED' THEN COALESCE((SELECT json_extract(substr(e.safe_detail,17),'$.size') FROM operation_events e
 WHERE e.operation_id=b.id AND e.state='SUCCEEDED' AND substr(e.safe_detail,1,16)='ARTIFACT_EXPORT:'),?)
 ELSE CASE WHEN b.action IN ('artifact_from_file','volume_file_export') THEN ? ELSE ? END END AS size
 FROM operations b WHERE b.layer=? AND b.action IN ('artifact_begin','backup_export','artifact_from_file','image_export','volume_export','volume_file_export')
 AND b.state NOT IN ('FAILED','CANCELLED') AND NOT EXISTS(
 SELECT 1 FROM operations d JOIN operation_events e ON e.operation_id=d.id
 WHERE d.layer=b.layer AND d.resource_key='artifact:'||b.id AND d.action IN ('artifact_abort','artifact_delete')
 AND d.state='SUCCEEDED' AND e.state='SUCCEEDED' AND e.safe_detail='ARTIFACT_REMOVED')
 AND NOT (`+unlockedUnknownArtifactSQL(released)+`))
 SELECT count(*),COALESCE(sum(size),0),
 COALESCE(sum(CASE WHEN typeof(size)='integer' AND size BETWEEN CASE WHEN action IN ('artifact_from_file','volume_file_export') THEN 0 ELSE 1 END AND ? THEN 0 ELSE 1 END),0)
 FROM reserved`, ArtifactMaxBytes, TransferMaxBytes, ArtifactMaxBytes, project, ArtifactMaxBytes).Scan(&count, &size, &invalid)
	if e == nil && (count < 0 || size < 0 || invalid != 0) {
		e = ErrState
	}
	if e != nil {
		return 0, 0, e
	}
	return count, size, e
}
func reserveArtifactBytes(ctx context.Context, tx *sql.Tx, project string, requested int64) error {
	count, size, e := readArtifactReservation(ctx, tx, project)
	if e != nil {
		return e
	}
	if count >= ArtifactMaxObjects || size > ArtifactMaxReservedBytes || requested <= 0 || requested > ArtifactMaxReservedBytes-size {
		return ErrStageReservationCapacity
	}
	return nil
}

const archiveSpaceCheckInterval int64 = 16 << 20

type boundedArchiveWriter struct {
	ctx            context.Context
	f              *os.File
	n              int64
	limit          int64
	h              hash.Hash
	nextSpaceCheck int64
	spaceCheck     func(*os.File) (uint64, error)
}

func (w *boundedArchiveWriter) Write(b []byte) (int, error) {
	if e := w.ctx.Err(); e != nil {
		return 0, e
	}
	limit := w.limit
	if limit == 0 {
		limit = ArtifactMaxBytes
	}
	if w.n < 0 || w.n > limit || int64(len(b)) > limit-w.n {
		return 0, ErrInvalid
	}
	// Unknown-size exports may have waited after admission. Recheck the
	// exact stage filesystem on first write and at bounded byte intervals.
	// A refusal is not a successful seal or evidence of removal.
	if len(b) > 0 && w.n+int64(len(b)) >= w.nextSpaceCheck {
		check := w.spaceCheck
		if check == nil {
			check = stageFileSpace
		}
		free, e := check(w.f)
		if e != nil {
			return 0, e
		}
		if e = stageSpaceFits(free, int64(len(b))); e != nil {
			return 0, e
		}
		w.nextSpaceCheck = w.n + int64(len(b)) + archiveSpaceCheckInterval
	}
	n, e := w.f.Write(b)
	w.n += int64(n)
	if w.h != nil {
		_, _ = w.h.Write(b[:n])
	}
	if e == nil && n != len(b) {
		e = io.ErrShortWrite
	}
	return n, e
}

// The Incus SDK export is sequential. Allow only no-op position queries.
func (w *boundedArchiveWriter) Seek(offset int64, whence int) (int64, error) {
	if (whence == io.SeekCurrent && offset == 0) || (whence == io.SeekStart && offset == w.n) || (whence == io.SeekEnd && offset == 0) {
		return w.n, nil
	}
	return 0, ErrInvalid
}

type BackupExportEffect func(context.Context, io.WriteSeeker) (int64, error)

// Image export seals only after validation of the actual portable archive.
func (w Worker) SubmitImageExport(id string, effect BackupExportEffect, validate func(context.Context, io.ReadSeeker) (ImageExportProvenance, error)) error {
	if validate == nil {
		return w.settleSubmitLeftover(id, ErrInvalid)
	}
	return w.submitArtifactExportValidated(id, "image_export", ArtifactMaxBytes, effect, validate)
}

func (w Worker) SubmitVolumeExport(id string, effect BackupExportEffect, validate func(context.Context, io.ReadSeeker) error) error {
	if validate == nil {
		return w.settleSubmitLeftover(id, ErrInvalid)
	}
	return w.submitArtifactExportValidated(id, "volume_export", ArtifactMaxBytes, effect, func(ctx context.Context, f io.ReadSeeker) (ImageExportProvenance, error) {
		return ImageExportProvenance{}, validate(ctx, f)
	})
}

func (w Worker) SubmitBackupExport(id string, effect BackupExportEffect) error {
	return w.submitArtifactExport(id, "backup_export", ArtifactMaxBytes, effect)
}

func (w Worker) SubmitVolumeFileExport(id string, effect BackupExportEffect) error {
	return w.submitArtifactExport(id, "volume_file_export", TransferMaxBytes, effect)
}

func (w Worker) SubmitFileArtifact(id string, effect BackupExportEffect) error {
	return w.submitArtifactExport(id, "artifact_from_file", TransferMaxBytes, effect)
}
func (w Worker) submitArtifactExport(id, action string, limit int64, effect BackupExportEffect) error {
	return w.submitArtifactExportValidated(id, action, limit, effect, nil)
}
func (w Worker) submitArtifactExportValidated(id, action string, limit int64, effect BackupExportEffect, validate func(context.Context, io.ReadSeeker) (ImageExportProvenance, error)) error {
	if w.Store == nil || effect == nil {
		return w.settleSubmitLeftover(id, ErrInvalid)
	}
	r, e := w.Store.Get(context.Background(), id)
	if e != nil {
		return w.settleSubmitLeftover(id, e)
	}
	if r.Action != action || r.State != "ADMITTED" {
		return w.settleSubmitLeftover(id, ErrState)
	}
	w.launchClaimSubmit(id, func() { w.executeArtifactExport(id, action, limit, effect, validate) })
	return nil
}
func (w Worker) executeArtifactExport(id, action string, limit int64, effect BackupExportEffect, validate func(context.Context, io.ReadSeeker) (ImageExportProvenance, error)) {
	s := w.Store
	budget := w.Budget
	if budget <= 0 {
		budget = 15 * time.Minute
	}
	ctx, cancel := context.WithTimeout(context.Background(), budget)
	defer cancel()
	defer w.holdClaimWorker(id)()
	if w.claimOwned(ctx, id) != nil {
		return
	}
	defer s.lockArtifact(id)()
	e := func() (result error) {
		root, e := s.openArtifactDirectory(true)
		if e != nil {
			return e
		}
		defer root.Close()
		identity, e := createPrivateStage(root, id)
		if e != nil {
			return e
		}
		// These read-only exports have no persistent native mutation. If validation
		// fails before settlement, remove only our exact private stage.
		// A failed or uncertain database commit is not a cleanup warrant.
		settling := false
		if action == "image_export" || action == "volume_export" || action == "volume_file_export" {
			defer func() {
				if result == nil || settling {
					return
				}
				cleanup, err := openTransferStage(root, id, identity, os.O_RDONLY)
				if err != nil {
					return
				}
				if err = cleanup.Close(); err != nil {
					return
				}
				if err = root.Remove(id); err != nil {
					return
				}
				if _, err = root.Lstat(id); !errors.Is(err, os.ErrNotExist) {
					return
				}
				if err = syncTransferDirectory(root); err != nil {
					return
				}
				class := "IMAGE_EXPORT_STAGE_DISCARDED"
				if action == "volume_export" {
					class = "VOLUME_EXPORT_STAGE_DISCARDED"
				} else if action == "volume_file_export" {
					class = "VOLUME_FILE_EXPORT_STAGE_DISCARDED"
				}
				if err = s.transition(context.Background(), id, "DISPATCHING", "FAILED", "", class); err == nil {
					result = nil
				}
			}()
		}
		f, e := openTransferStage(root, id, identity, os.O_RDWR)
		if e != nil {
			return e
		}
		defer f.Close()
		writer := &boundedArchiveWriter{ctx: ctx, f: f, limit: limit, h: sha256.New()}
		reported, e := effect(ctx, writer)
		if e != nil {
			return e
		}
		if reported < 0 || (reported == 0 && action != "artifact_from_file" && action != "volume_file_export") || reported != writer.n || reported > limit {
			return ErrState
		}
		if e = f.Sync(); e != nil {
			return e
		}
		// The streaming writer already hashes every accepted byte. Reopen
		// the exact stage and independently verify its size and complete digest
		// once, rather than hashing the same staged bytes twice.
		digest := hex.EncodeToString(writer.h.Sum(nil))
		if e = f.Close(); e != nil {
			return e
		}
		verified, e := verifyPrivateStage(ctx, root, id, identity, reported, digest, limit)
		if e != nil {
			return e
		}
		defer verified.Close()
		var provenance ImageExportProvenance
		if validate != nil {
			provenance, e = validate(ctx, verified)
			if e != nil {
				return e
			}
			if action == "image_export" && !provenance.valid(digest) {
				return ErrState
			}
		}
		if e = verified.Close(); e != nil {
			return e
		}
		raw, e := json.Marshal(artifactExportRecord{ImageExportProvenance: provenance, Size: reported, SHA256: digest, Device: identity.Device, Inode: identity.Inode})
		if e != nil {
			return e
		}
		settling = true
		e = retryTerminalJournal(id, "SUCCEEDED", func() error {
			return s.finishArtifact(ctx, id, action, artifactExportEvidence+string(raw))
		})
		// An explicit credential refusal precedes any settlement write.
		// Permit exact stage discard for the existing read-only Volume
		// cleanup paths, but keep ambiguous commit errors fail-closed.
		if errors.Is(e, ErrRevoked) {
			settling = false
		}
		return e
	}()
	if e != nil {
		_ = retryTerminalJournal(id, "UNKNOWN", func() error {
			return s.Unknown(context.Background(), id, "DISPATCHING", artifactFailureClass(ctx, e, true))
		})
	}
}
