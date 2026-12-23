package native

import (
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestExecAttachedEvidenceFromFinal(t *testing.T) {
	op := &api.Operation{StatusCode: api.Success, Metadata: map[string]any{"return": float64(0)}}
	got, err := ExecAttachedEvidenceFromFinal(op)
	if err != nil || got.Exit == nil || *got.Exit != 0 {
		t.Fatalf("attached success evidence: %+v %v", got, err)
	}
	killed := &api.Operation{StatusCode: api.Failure, Err: "Command failed", Metadata: map[string]any{"return": float64(137)}}
	got, err = ExecAttachedEvidenceFromFinal(killed)
	if err != nil || got.Exit == nil || *got.Exit != 137 {
		t.Fatalf("killed attached command should keep exit: %+v %v", got, err)
	}
	if _, err = ExecAttachedEvidenceFromFinal(&api.Operation{StatusCode: api.Success}); err == nil {
		t.Fatal("missing return accepted")
	}
}
