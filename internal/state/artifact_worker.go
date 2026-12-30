package state

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"
	"strings"
	"sync"
	"time"
)

type artifactLockEntry struct {
	sync.Mutex
	users int // protected by Store.artifactLocksMu
}

// Serialize effects and reads on the same exact artifact. Entries exist
// only for active holders/waiters. Startup recovery remains exclusive;
// durable claims, reservations and exact inode checks are authoritative.
func (s *Store) lockArtifact(id string) func() {
	s.artifactMu.RLock()
	s.artifactLocksMu.Lock()
	if s.artifactLocks == nil {
		s.artifactLocks = make(map[string]*artifactLockEntry)
	}
	entry := s.artifactLocks[id]
	if entry == nil {
		entry = &artifactLockEntry{}
		s.artifactLocks[id] = entry
	}
	entry.users++
	s.artifactLocksMu.Unlock()
	entry.Lock()
	return func() {
		entry.Unlock()
		s.artifactLocksMu.Lock()
		entry.users--
		if entry.users == 0 {
			delete(s.artifactLocks, id)
		}
		s.artifactLocksMu.Unlock()
		s.artifactMu.RUnlock()
	}
}

func (s *Store) artifactDirectory() string {
	return strings.TrimSuffix(s.execArchiveDir, ".exec-archive") + ".artifact-stage"
}
func (s *Store) openArtifactDirectory(create bool) (*os.Root, error) {
	if s == nil || s.execArchiveDir == "" || s.auditReadOnly {
		return nil, ErrState
	}
	if create {
		s.artifactDirMu.Lock()
		defer s.artifactDirMu.Unlock()
	}
	return openPrivateStageDirectory(s.artifactDirectory(), create)
}

// One transient bounded range; restart never redispatches an uncertain original.
func (w Worker) SubmitArtifact(id string, data []byte) error {
	if w.Store == nil {
		return ErrInvalid
	}
	var action, project string
	var raw []byte
	e := w.Store.db.QueryRow("SELECT action,layer,safe_intent FROM operations WHERE id=? AND state='ADMITTED'", id).Scan(&action, &project, &raw)
	if e != nil {
		return w.settleSubmitLeftover(id, e)
	}
	var in ArtifactIntent
	if json.Unmarshal(raw, &in) != nil || !in.valid(action) {
		return w.settleSubmitLeftover(id, ErrState)
	}
	if action == "artifact_chunk" {
		if int64(len(data)) != in.Size || hashTransferBytes(data) != in.SHA256 {
			return w.settleSubmitLeftover(id, ErrInvalid)
		}
	} else if len(data) != 0 {
		return w.settleSubmitLeftover(id, ErrInvalid)
	}
	data = append([]byte(nil), data...)
	w.launchClaimSubmit(id, func() { w.executeArtifact(id, project, action, in, data) })
	return nil
}
func (w Worker) executeArtifact(id, project, action string, in ArtifactIntent, data []byte) {
	s := w.Store
	budget := w.Budget
	if budget <= 0 {
		budget = 2 * time.Minute
	}
	ctx, cancel := context.WithTimeout(context.Background(), budget)
	defer cancel()
	defer w.holdClaimWorker(id)()
	if w.claimOwned(ctx, id) != nil {
		return
	}
	artifactID := in.ArtifactID
	if action == "artifact_begin" {
		artifactID = id
	}
	defer s.lockArtifact(artifactID)()
	if action == "artifact_export_local" {
		w.executeHostArtifactDelivery(ctx, id, project, in)
		return
	}
	e := func() error {
		root, e := s.openArtifactDirectory(action == "artifact_begin")
		if e != nil {
			return e
		}
		defer root.Close()
		if action == "artifact_begin" {
			identity, e := createPrivateStage(root, id)
			if e != nil {
				return e
			}
			return retryTerminalJournal(id, "SUCCEEDED", func() error {
				return s.finishArtifact(ctx, id, action, artifactStageEvidence+identity.Device+":"+identity.Inode)
			})
		}
		obj, e := s.Artifact(ctx, project, in.ArtifactID)
		if e != nil {
			return e
		}
		switch action {
		case "artifact_chunk":
			if obj.State != "OPEN" || in.Offset != obj.VerifiedBytes || in.Size > obj.Size-in.Offset {
				return ErrState
			}
			if e = writePrivateStageRange(ctx, root, obj.ID, obj.identity, in.Offset, data, in.SHA256, obj.Size, ArtifactChunkBytes); e != nil {
				return e
			}
			return retryTerminalJournal(id, "SUCCEEDED", func() error {
				return s.finishArtifact(ctx, id, action, artifactRangeEvidence)
			})
		case "artifact_commit":
			if obj.State != "OPEN" || obj.VerifiedBytes != obj.Size {
				return ErrState
			}
			f, e := verifyPrivateStage(ctx, root, obj.ID, obj.identity, obj.Size, obj.SHA256, ArtifactMaxBytes)
			if e != nil {
				return e
			}
			if e = f.Close(); e != nil {
				return e
			}
			return retryTerminalJournal(id, "SUCCEEDED", func() error {
				return s.finishArtifact(ctx, id, action, artifactSealEvidence)
			})
		case "artifact_abort", "artifact_delete":
			if (action == "artifact_abort" && obj.State != "OPEN") || (action == "artifact_delete" && obj.State != "SEALED") {
				ok, relErr := artifactHasReleasedUnknown(ctx, s.db, project, in.ArtifactID)
				if relErr != nil {
					return relErr
				}
				if obj.State != "UNKNOWN" || !ok {
					return ErrState
				}
			}
			f, e := openTransferStage(root, obj.ID, obj.identity, os.O_RDONLY)
			if e != nil {
				return e
			}
			if e = f.Close(); e != nil {
				return e
			}
			if e = ctx.Err(); e != nil {
				return e
			}
			if e = root.Remove(obj.ID); e != nil {
				return e
			}
			if _, e = root.Lstat(obj.ID); !errors.Is(e, os.ErrNotExist) {
				return ErrState
			}
			if e = syncTransferDirectory(root); e != nil {
				return e
			}
			return retryTerminalJournal(id, "SUCCEEDED", func() error {
				return s.finishArtifact(ctx, id, action, artifactRemoveEvidence)
			})
		}
		return ErrState
	}()
	if e != nil {
		_ = retryTerminalJournal(id, "UNKNOWN", func() error {
			return s.Unknown(context.Background(), id, "DISPATCHING", artifactFailureClass(ctx, e, false))
		})
	}
}

// An interruption is diagnostic evidence, not proof that the local/native
// effect did not happen. Preserve the original UNKNOWN and its reservation.
func artifactFailureClass(ctx context.Context, e error, export bool) string {
	interrupted := ctx.Err() != nil || errors.Is(e, context.Canceled) || errors.Is(e, context.DeadlineExceeded)
	if export {
		if errors.Is(e, ErrStageSpaceLow) {
			return "ARTIFACT_EXPORT_STAGE_SPACE_LOW_EFFECT_UNVERIFIED"
		}
		if errors.Is(e, ErrStageSpaceUnverified) {
			return "ARTIFACT_EXPORT_STAGE_SPACE_UNVERIFIED"
		}
		if interrupted {
			return "ARTIFACT_EXPORT_INTERRUPTED_EFFECT_UNVERIFIED"
		}
		return "ARTIFACT_EXPORT_EFFECT_UNVERIFIED"
	}
	if interrupted {
		return "ARTIFACT_INTERRUPTED_EFFECT_UNVERIFIED"
	}
	return "ARTIFACT_EFFECT_UNVERIFIED"
}
func (s *Store) finishArtifact(ctx context.Context, id, action, evidence string) error {
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		return e
	}
	defer tx.Rollback()
	// File and Volume exports publish private data into the Project's
	// Artifact namespace. Recheck the original actor/credential in the
	// same transaction as sealing, including after archive validation.
	// Do not change the settlement contract of already dispatched native
	// mutations or unrelated archive types.
	if action == "artifact_from_file" || action == "volume_file_export" || action == "volume_export" {
		var actor, token string
		if e = tx.QueryRowContext(ctx, "SELECT actor_id,token_id FROM operations WHERE id=? AND action=? AND state='DISPATCHING'", id, action).Scan(&actor, &token); e != nil {
			return e
		}
		active, err := activeCredentialForActor(ctx, tx, actor, token)
		if err != nil {
			return err
		}
		if !active {
			// No settlement write has occurred.
			return ErrRevoked
		}
	}
	now := time.Now().UnixNano()
	r, e := tx.ExecContext(ctx, "UPDATE operations SET state='SUCCEEDED',error_class='',updated_at=? WHERE id=? AND action=? AND state='DISPATCHING' AND native_operation_id=''", now, id, action)
	if e != nil {
		return e
	}
	n, e := r.RowsAffected()
	if e != nil || n != 1 {
		return ErrState
	}
	if _, e = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'SUCCEEDED',?)", id, now, evidence); e != nil {
		return e
	}
	return tx.Commit()
}

type ArtifactRange struct {
	ArtifactID string `json:"artifact_id"`
	Offset     int64  `json:"offset"`
	NextOffset int64  `json:"next_offset"`
	SHA256     string `json:"sha256"`
	EOF        bool   `json:"eof"`
	Data       []byte `json:"content_base64"`
}

func (s *Store) ReadArtifactRange(ctx context.Context, project, id string, offset, limit int64) (ArtifactRange, error) {
	var out ArtifactRange
	if offset < 0 || limit < 0 || limit > ArtifactChunkBytes {
		return out, ErrInvalid
	}
	if limit == 0 {
		limit = ArtifactChunkBytes
	}
	defer s.lockArtifact(id)()
	a, e := s.Artifact(ctx, project, id)
	if e != nil {
		return out, e
	}
	if a.State != "SEALED" || offset > a.Size {
		return out, ErrState
	}
	root, e := s.openArtifactDirectory(false)
	if e != nil {
		return out, e
	}
	defer root.Close()
	f, e := openTransferStage(root, id, a.identity, os.O_RDONLY)
	if e != nil {
		return out, e
	}
	defer f.Close()
	st, e := f.Stat()
	if e != nil || st.Size() != a.Size {
		return out, ErrState
	}
	n := min(limit, a.Size-offset)
	data := make([]byte, n)
	if n > 0 {
		got, e := f.ReadAt(data, offset)
		if e != nil && e != io.EOF {
			return out, e
		}
		if int64(got) != n {
			return out, ErrState
		}
	}
	if e = ctx.Err(); e != nil {
		return out, e
	}
	out = ArtifactRange{ArtifactID: id, Offset: offset, NextOffset: offset + n, SHA256: hashTransferBytes(data), EOF: offset+n == a.Size, Data: data}
	return out, nil
}

// OpenArtifactForImport pins the fully verified sealed inode for the
// original consumer. Its durable claim excludes deletion until settlement.
func (s *Store) OpenArtifactForImport(ctx context.Context, project, id, original string) (*os.File, error) {
	return s.openArtifactForImport(ctx, project, id, original, false)
}

func (s *Store) OpenVolumeArtifactForImport(ctx context.Context, project, id, original string) (*os.File, error) {
	return s.openArtifactForImport(ctx, project, id, original, true)
}

func (s *Store) openArtifactForImport(ctx context.Context, project, id, original string, volume bool) (*os.File, error) {
	if !validHexID(id) || !validHexID(original) {
		return nil, ErrInvalid
	}
	defer s.lockArtifact(id)()
	var count int
	e := s.db.QueryRowContext(ctx, `SELECT count(*) FROM operations o JOIN operation_resource_claims c ON c.operation_id=o.id
 WHERE o.id=? AND o.layer=? AND ((?=0 AND o.action IN ('box_create','image_import')) OR (?=1 AND o.action='volume_import')) AND o.state='DISPATCHING' AND o.native_operation_id=''
 AND c.layer=o.layer AND c.resource_key=? AND json_extract(o.safe_intent,'$.import_artifact_id')=?`, original, project, volume, volume, artifactClaim(id), id).Scan(&count)
	if e != nil || count != 1 {
		return nil, ErrResourceLocked
	}
	a, e := s.Artifact(ctx, project, id)
	if e != nil {
		return nil, e
	}
	if a.State != "SEALED" || volume && a.Kind != "volume_backup" || !volume && a.Kind != "instance_backup" && a.Kind != "image" {
		return nil, ErrState
	}
	root, e := s.openArtifactDirectory(false)
	if e != nil {
		return nil, e
	}
	defer root.Close()
	return verifyPrivateStage(ctx, root, id, a.identity, a.Size, a.SHA256, ArtifactMaxBytes)
}

// Pin a sealed opaque file under the original's artifact and Box claims.
// Neither an archive type nor a guessed stage path authorizes publication.
func (s *Store) openArtifactForFileTransfer(ctx context.Context, project, id, original string) (*os.File, Artifact, error) {
	return s.openPinnedFileArtifact(ctx, project, id, original, false)
}

func (s *Store) OpenVolumeFileArtifact(ctx context.Context, project, id, original string) (*os.File, Artifact, error) {
	return s.openPinnedFileArtifact(ctx, project, id, original, true)
}

func (s *Store) openPinnedFileArtifact(ctx context.Context, project, id, original string, volume bool) (*os.File, Artifact, error) {
	var zero Artifact
	if !validHexID(id) || !validHexID(original) {
		return nil, zero, ErrInvalid
	}
	defer s.lockArtifact(id)()
	var count int
	e := s.db.QueryRowContext(ctx, `SELECT count(*) FROM operations o JOIN operation_resource_claims c ON c.operation_id=o.id
 WHERE o.id=? AND o.layer=? AND o.state='DISPATCHING' AND o.native_operation_id=''
 AND c.layer=o.layer AND c.resource_key=? AND ((?=0 AND o.action='box_file_transfer' AND json_extract(o.safe_intent,'$.request.mode')='from_artifact' AND json_extract(o.safe_intent,'$.request.artifact_id')=?) OR
 (?=1 AND o.action='volume_file_import' AND json_extract(o.safe_intent,'$.import_artifact_id')=?))`, original, project, artifactClaim(id), volume, id, volume, id).Scan(&count)
	if e != nil || count != 1 {
		return nil, zero, ErrResourceLocked
	}
	a, e := s.Artifact(ctx, project, id)
	if e != nil {
		return nil, zero, e
	}
	if a.State != "SEALED" || a.Kind != "file" || a.Size > TransferMaxBytes {
		return nil, zero, ErrState
	}
	root, e := s.openArtifactDirectory(false)
	if e != nil {
		return nil, zero, e
	}
	defer root.Close()
	f, e := verifyPrivateStage(ctx, root, id, a.identity, a.Size, a.SHA256, TransferMaxBytes)
	return f, a, e
}
