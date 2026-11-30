package state

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"testing"
	"time"
)

func TestP4ArtifactLifecycle(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const layer = "user-1001"
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	admit := func(action, key string, in ArtifactIntent) (Receipt, error) {
		t.Helper()
		raw, err := json.Marshal(in)
		must(err)
		resource := ArtifactResource(in.ArtifactID)
		if action == "artifact_begin" {
			resource = ArtifactNewResource(layer)
		}
		return s.AdmitScoped(ctx, Admission{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, Key: key, Action: action, RequestID: key, ResourceKey: resource, SafeIntent: raw})
	}
	worker := Worker{Store: s}
	run := func(action, key string, in ArtifactIntent, data []byte) Receipt {
		t.Helper()
		r, err := admit(action, key, in)
		must(err)
		worker.executeArtifact(r.ID, data)
		r, err = s.Get(ctx, r.ID)
		must(err)
		if r.State != "SUCCEEDED" || r.NativeOperationID != "" {
			t.Fatal(r)
		}
		replay, err := admit(action, key, in)
		must(err)
		if !replay.Duplicate || replay.ID != r.ID {
			t.Fatal(replay)
		}
		return r
	}
	first := bytes.Repeat([]byte("a"), int(ArtifactMaxChunkBytes))
	last := []byte("artifact tail")
	all := append(first, last...)
	begin := ArtifactIntent{Kind: "instance_backup", Size: int64(len(all)), SHA256: hashTransferBytes(all), ChunkBytes: ArtifactMaxChunkBytes}
	id := run("artifact_begin", "p4-artifact-begin-original", begin, nil).ID
	a, err := s.Artifact(ctx, layer, id)
	must(err)
	if a.State != "OPEN" || a.VerifiedBytes != 0 {
		t.Fatal(a)
	}
	if _, err = s.Artifact(ctx, "foreign", id); !errors.Is(err, ErrNotFound) {
		t.Fatal("foreign artifact visible", err)
	}
	if _, err = admit("artifact_commit", "p4-artifact-premature-commit", ArtifactIntent{ArtifactID: id}); err == nil {
		t.Fatal("premature seal admitted")
	}
	c1 := ArtifactIntent{ArtifactID: id, Size: int64(len(first)), SHA256: hashTransferBytes(first)}
	if _, err = admit("artifact_chunk", "p4-artifact-gap-original", ArtifactIntent{ArtifactID: id, Offset: 1, Size: int64(len(first)), SHA256: c1.SHA256}); err == nil {
		t.Fatal("gap admitted")
	}
	run("artifact_chunk", "p4-artifact-first-original", c1, first)
	if _, err = admit("artifact_chunk", "p4-artifact-overlap-original", c1); err == nil {
		t.Fatal("overlap admitted")
	}
	run("artifact_chunk", "p4-artifact-last-original", ArtifactIntent{ArtifactID: id, Offset: int64(len(first)), Size: int64(len(last)), SHA256: hashTransferBytes(last)}, last)
	run("artifact_commit", "p4-artifact-seal-original", ArtifactIntent{ArtifactID: id}, nil)
	a, err = s.Artifact(ctx, layer, id)
	must(err)
	if a.State != "SEALED" || a.VerifiedBytes != int64(len(all)) {
		t.Fatal(a)
	}
	_, got, err := s.ReadArtifactRange(ctx, layer, id, int64(len(first)), ArtifactMaxChunkBytes)
	must(err)
	if !bytes.Equal(got, last) {
		t.Fatal("incorrect sealed page")
	}
	rows, next, err := s.ListArtifacts(ctx, layer, "", 1)
	must(err)
	if len(rows) != 1 || next != "" || rows[0].ID != id {
		t.Fatal(rows, next)
	}
	run("artifact_delete", "p4-artifact-delete-original", ArtifactIntent{ArtifactID: id}, nil)
	if _, err = s.Artifact(ctx, layer, id); !errors.Is(err, ErrNotFound) {
		t.Fatal("deleted artifact visible", err)
	}
	if _, err = os.Lstat(s.artifactDirectory() + "/" + id); !errors.Is(err, os.ErrNotExist) {
		t.Fatal("deleted stage present", err)
	}
	id2 := run("artifact_begin", "p4-artifact-abort-begin", begin, nil).ID
	run("artifact_abort", "p4-artifact-abort-original", ArtifactIntent{ArtifactID: id2}, nil)
	if _, err = s.Artifact(ctx, layer, id2); !errors.Is(err, ErrNotFound) {
		t.Fatal("aborted artifact visible", err)
	}
}
