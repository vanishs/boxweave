package state

import (
	"context"
	"errors"
	"testing"
	"time"
)

func TestAttachedExecOutputPaths(t *testing.T) {
	ctx := context.Background()
	st := newStore(t)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	r, err := st.Admit(ctx, Admission{
		Layer: "project-s2", ActorID: token.ID, TokenID: token.ID,
		Key: "attached-output-original-01", RequestID: "attached-exec",
		Action: "box_exec", SafeIntent: []byte(`{"mode":"attached"}`),
	})
	if err != nil {
		t.Fatal(err)
	}
	if err = st.SaveExecOutput(ctx, r.ID, "/etc/shadow", "", nil); !errors.Is(err, ErrInvalid) {
		t.Fatalf("untrusted host output URL accepted: %v", err)
	}
	stdout, stderr := AttachedExecPath(r.ID, "stdout"), AttachedExecPath(r.ID, "stderr")
	if err = st.SaveExecOutput(ctx, r.ID, stdout, stderr, nil); err != nil {
		t.Fatal(err)
	}
	out, err := st.ExecOutput(ctx, r.ID)
	if err != nil || out.StdoutPath != stdout || out.ExitCode != nil {
		t.Fatalf("live attached output metadata: %+v %v", out, err)
	}
	if err = st.MarkExecOutputTruncated(ctx, r.ID); err != nil {
		t.Fatal(err)
	}
	out, err = st.ExecOutput(ctx, r.ID)
	if err != nil || !out.Truncated {
		t.Fatalf("truncation flag not persisted: %+v %v", out, err)
	}
	if err = st.MarkExecOutputTruncated(ctx, "0123456789abcdef0123456789abcdef"); !errors.Is(err, ErrState) {
		t.Fatalf("missing output row must not look truncated: %v", err)
	}
}

func TestAttachedExecPathFormat(t *testing.T) {
	id := "0123456789abcdef0123456789abcdef"
	if !IsAttachedExecPath(id, "stdout", AttachedExecPath(id, "stdout")) {
		t.Fatal("expected attached stdout path")
	}
	if IsAttachedExecPath(id, "stdout", "/1.0/instances/owned/logs/exec-output/exec_x.stdout") {
		t.Fatal("native path must not look attached")
	}
	if validExecOutputPaths(id, "owned", "12345678-1234-4abc-8def-123456789abc", AttachedExecPath(id, "stdout"), AttachedExecPath(id, "stderr")) != true {
		t.Fatal("attached finalize paths rejected")
	}
}
