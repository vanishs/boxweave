package control

import (
	"testing"
	"time"
)

func TestExecModeNormalize(t *testing.T) {
	if mode, err := execMode(""); err != nil || mode != "" {
		t.Fatalf("omitted mode: %q %v", mode, err)
	}
	if mode, err := execMode("recorded"); err != nil || mode != "" {
		t.Fatalf("recorded mode should omit from intent: %q %v", mode, err)
	}
	if mode, err := execMode("attached"); err != nil || mode != "attached" {
		t.Fatalf("attached mode: %q %v", mode, err)
	}
	if _, err := execMode("interactive"); err == nil {
		t.Fatal("unknown mode accepted")
	}
	if !attachedExecIntent([]byte(`{"mode":"attached"}`)) || attachedExecIntent([]byte(`{}`)) {
		t.Fatal("attached intent detection")
	}
}

func TestAttachedExecBudget(t *testing.T) {
	if attachedExecBudget(0) != -1 {
		t.Fatal("omitted timeout must keep the unbounded attached wait")
	}
	if got := attachedExecBudget(5000); got != 5*time.Second+2*time.Minute {
		t.Fatalf("timeout budget: %s", got)
	}
}

func TestAbandonAttachedSessionNil(t *testing.T) {
	abandonAttachedSession(nil)
}
