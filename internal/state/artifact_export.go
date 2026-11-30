package state

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"io"
	"os"
	"time"
)

// Export has no native Operation ID. Reserve the maximum before reading
// the native stream; only a fully synced and read-back digest seals it.
const artifactExportEvidence = "ARTIFACT_EXPORT:"

type artifactExportRecord struct {
	Size   int64  `json:"size"`
	SHA256 string `json:"sha256"`
	Device string `json:"device"`
	Inode  string `json:"inode"`
}

func reserveArtifactBytes(ctx context.Context, tx *sql.Tx, project string, requested int64) error {
	var count int
	var size int64
	e := tx.QueryRowContext(ctx, `SELECT count(*),COALESCE(sum(CASE WHEN b.action='artifact_begin' THEN CAST(json_extract(b.safe_intent,'$.size') AS INTEGER)
 WHEN b.state='SUCCEEDED' THEN COALESCE((SELECT CAST(json_extract(substr(e.safe_detail,17),'$.size') AS INTEGER) FROM operation_events e
 WHERE e.operation_id=b.id AND e.state='SUCCEEDED' AND substr(e.safe_detail,1,16)='ARTIFACT_EXPORT:'),?)
 ELSE ? END),0)
 FROM operations b WHERE b.layer=? AND b.action IN ('artifact_begin','backup_export')
 AND b.state NOT IN ('FAILED','CANCELLED') AND NOT EXISTS(
 SELECT 1 FROM operations d JOIN operation_events e ON e.operation_id=d.id
 WHERE d.layer=b.layer AND d.resource_key='artifact:'||b.id AND d.action IN ('artifact_abort','artifact_delete')
 AND d.state='SUCCEEDED' AND e.state='SUCCEEDED' AND e.safe_detail='ARTIFACT_REMOVED')`, ArtifactMaxBytes, ArtifactMaxBytes, project).Scan(&count, &size)
	if e != nil {
		return e
	}
	if count >= ArtifactMaxObjects || size < 0 || size > ArtifactMaxReservedBytes || requested <= 0 || requested > ArtifactMaxReservedBytes-size {
		return ErrResourceLocked
	}
	return nil
}

type boundedArchiveWriter struct {
	ctx context.Context
	f   *os.File
	n   int64
}

func (w *boundedArchiveWriter) Write(b []byte) (int, error) {
	if e := w.ctx.Err(); e != nil {
		return 0, e
	}
	if int64(len(b)) > ArtifactMaxBytes-w.n {
		return 0, ErrInvalid
	}
	n, e := w.f.Write(b)
	w.n += int64(n)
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

func (w Worker) SubmitBackupExport(id string, effect BackupExportEffect) error {
	if w.Store == nil || effect == nil {
		return ErrInvalid
	}
	r, e := w.Store.Get(context.Background(), id)
	if e != nil {
		return e
	}
	if r.Action != "backup_export" || r.State != "ADMITTED" {
		return ErrState
	}
	go w.executeBackupExport(id, effect)
	return nil
}
func (w Worker) executeBackupExport(id string, effect BackupExportEffect) {
	s := w.Store
	budget := w.Budget
	if budget <= 0 {
		budget = 15 * time.Minute
	}
	ctx, cancel := context.WithTimeout(context.Background(), budget)
	defer cancel()
	if s.Claim(ctx, id) != nil {
		return
	}
	s.artifactMu.Lock()
	defer s.artifactMu.Unlock()
	e := func() error {
		root, e := s.openArtifactDirectory(true)
		if e != nil {
			return e
		}
		defer root.Close()
		identity, e := createPrivateStage(root, id)
		if e != nil {
			return e
		}
		f, e := openTransferStage(root, id, identity, os.O_RDWR)
		if e != nil {
			return e
		}
		defer f.Close()
		writer := &boundedArchiveWriter{ctx: ctx, f: f}
		reported, e := effect(ctx, writer)
		if e != nil {
			return e
		}
		if reported <= 0 || reported != writer.n || reported > ArtifactMaxBytes {
			return ErrState
		}
		if e = f.Sync(); e != nil {
			return e
		}
		if _, e = f.Seek(0, io.SeekStart); e != nil {
			return e
		}
		h := sha256.New()
		n, e := io.CopyBuffer(h, io.LimitReader(f, reported+1), make([]byte, 128<<10))
		if e != nil || n != reported {
			return ErrState
		}
		digest := hex.EncodeToString(h.Sum(nil))
		verified, e := verifyPrivateStage(ctx, root, id, identity, reported, digest, ArtifactMaxBytes)
		if e != nil {
			return e
		}
		if e = verified.Close(); e != nil {
			return e
		}
		if e = f.Close(); e != nil {
			return e
		}
		raw, e := json.Marshal(artifactExportRecord{Size: reported, SHA256: digest, Device: identity.Device, Inode: identity.Inode})
		if e != nil {
			return e
		}
		return s.finishArtifact(ctx, id, "backup_export", artifactExportEvidence+string(raw))
	}()
	if e != nil {
		_ = s.Unknown(context.Background(), id, "DISPATCHING", "BACKUP_EXPORT_EFFECT_UNVERIFIED")
	}
}
