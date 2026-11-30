package state

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"strings"
	"time"
)

func (s *Store) artifactDirectory() string {
	return strings.TrimSuffix(s.execArchiveDir, ".exec-archive") + ".artifact-stage"
}

func (s *Store) openArtifactDirectory(create bool) (*os.Root, error) {
	if s == nil || s.execArchiveDir == "" || s.auditReadOnly {
		return nil, ErrState
	}
	return openPrivateStageDirectory(s.artifactDirectory(), create)
}

type ArtifactPage struct {
	ArtifactID    string `json:"artifact_id"`
	Offset        int64  `json:"offset"`
	NextOffset    int64  `json:"next_offset"`
	TotalBytes    int64  `json:"total_bytes"`
	ChunkSHA256   string `json:"chunk_sha256"`
	SHA256        string `json:"sha256"`
	ContentBase64 string `json:"content_base64"`
	Ended         bool   `json:"ended"`
}

func (s *Store) ReadArtifactRange(ctx context.Context, layer, id string, offset, limit int64) (Artifact, []byte, error) {
	a, err := s.Artifact(ctx, layer, id)
	if err != nil {
		return Artifact{}, nil, err
	}
	if a.State != "SEALED" || a.BusyOperation != "" {
		return Artifact{}, nil, ErrResourceLocked
	}
	root, err := s.openArtifactDirectory(false)
	if err != nil {
		return Artifact{}, nil, err
	}
	defer root.Close()
	data, err := readPrivateStageRange(ctx, root, a.ID, a.identity, a.Size, offset, limit, ArtifactMaxChunkBytes)
	if err != nil {
		return Artifact{}, nil, err
	}
	again, err := s.Artifact(ctx, layer, id)
	if err != nil || again != a {
		return Artifact{}, nil, ErrResourceLocked
	}
	return a, data, nil
}

// Consumers reverify the complete sealed content before a native dispatch;
// the caller must already hold the artifact claim in its durable original.
func (s *Store) OpenClaimedArtifact(ctx context.Context, layer, id, original, kind string) (*os.File, Artifact, error) {
	a, err := s.Artifact(ctx, layer, id)
	if err != nil {
		return nil, Artifact{}, err
	}
	if a.State != "SEALED" || a.Kind != kind || a.BusyOperation != original || a.BusyState != "DISPATCHING" {
		return nil, Artifact{}, ErrResourceLocked
	}
	root, err := s.openArtifactDirectory(false)
	if err != nil {
		return nil, Artifact{}, err
	}
	defer root.Close()
	file, err := verifyPrivateStage(ctx, root, a.ID, a.identity, a.Size, a.SHA256, ArtifactMaxBytes)
	if err != nil {
		return nil, Artifact{}, err
	}
	return file, a, nil
}

func (s *Store) artifactOriginalForWorker(ctx context.Context, id string) (string, string, ArtifactIntent, error) {
	var layer, action, raw string
	var in ArtifactIntent
	err := s.db.QueryRowContext(ctx, "SELECT layer,action,safe_intent FROM operations WHERE id=? AND state IN ('ADMITTED','DISPATCHING') AND native_operation_id=''", id).Scan(&layer, &action, &raw)
	if err != nil {
		return "", "", in, err
	}
	if !IsArtifactAction(action) || json.Unmarshal([]byte(raw), &in) != nil || !in.valid(action) {
		return "", "", ArtifactIntent{}, ErrState
	}
	return layer, action, in, nil
}

func (w Worker) SubmitArtifact(id string, data []byte) error {
	if w.Store == nil {
		return ErrInvalid
	}
	_, action, in, err := w.Store.artifactOriginalForWorker(context.Background(), id)
	if err != nil {
		return err
	}
	if (action == "artifact_chunk" && (int64(len(data)) != in.Size || hashTransferBytes(data) != in.SHA256)) ||
		(action != "artifact_chunk" && len(data) != 0) {
		return ErrInvalid
	}
	data = append([]byte(nil), data...)
	go w.executeArtifact(id, data)
	return nil
}

func (w Worker) executeArtifact(id string, data []byte) {
	s := w.Store
	budget := w.Budget
	if budget < 10*time.Minute {
		budget = 10 * time.Minute
	}
	ctx, cancel := context.WithTimeout(context.Background(), budget)
	defer cancel()
	if s.Claim(ctx, id) != nil {
		return
	}
	layer, action, in, err := s.artifactOriginalForWorker(ctx, id)
	if err != nil {
		_ = s.FailPreDispatch(context.Background(), id, "ARTIFACT_ORIGINAL_UNVERIFIED")
		return
	}
	fail := func(class string, pre bool) {
		if pre {
			_ = s.FailPreDispatch(context.Background(), id, class)
		} else {
			_ = s.Unknown(context.Background(), id, "DISPATCHING", class)
		}
	}
	if action == "artifact_chunk" && (int64(len(data)) != in.Size || hashTransferBytes(data) != in.SHA256) {
		fail("ARTIFACT_CHUNK_INVALID", true)
		return
	}
	root, err := s.openArtifactDirectory(action == "artifact_begin")
	if err != nil {
		fail("ARTIFACT_DIRECTORY_UNVERIFIED", true)
		return
	}
	defer root.Close()
	var identity transferStageIdentity
	if action == "artifact_begin" {
		identity, err = createPrivateStage(root, id)
		if err != nil {
			fail("ARTIFACT_CREATE_UNVERIFIED", false)
			return
		}
	} else {
		a, e := s.Artifact(ctx, layer, in.ArtifactID)
		if e != nil || a.BusyOperation != id || a.BusyState != "DISPATCHING" {
			fail("ARTIFACT_CLAIM_UNVERIFIED", true)
			return
		}
		identity = a.identity
		switch action {
		case "artifact_chunk":
			err = writePrivateStageRange(ctx, root, a.ID, identity, in.Offset, data, in.SHA256, a.Size, a.ChunkBytes)
		case "artifact_commit":
			var f *os.File
			f, err = verifyPrivateStage(ctx, root, a.ID, identity, a.Size, a.SHA256, ArtifactMaxBytes)
			if err == nil {
				err = f.Close()
			}
			if err != nil {
				// No file mutation occurs during verification.
				fail("ARTIFACT_SEAL_HASH_OR_SIZE_UNVERIFIED", true)
				return
			}
		case "artifact_abort", "artifact_delete":
			var f *os.File
			f, err = openTransferStage(root, a.ID, identity, os.O_RDONLY)
			if err == nil {
				err = f.Close()
			}
			if err != nil {
				fail("ARTIFACT_DELETE_IDENTITY_UNVERIFIED", true)
				return
			}
			// The original dispatch and exact inode are durable before unlink.
			if err = root.Remove(a.ID); err == nil {
				if _, e = root.Lstat(a.ID); !errors.Is(e, os.ErrNotExist) {
					err = ErrState
				} else {
					err = syncTransferDirectory(root)
				}
			}
		}
		if err != nil {
			fail("ARTIFACT_EFFECT_UNVERIFIED", false)
			return
		}
	}
	if err = s.finishArtifact(context.Background(), id, layer, action, in, identity); err != nil {
		fail("ARTIFACT_FINAL_RECEIPT_UNVERIFIED", false)
	}
}
