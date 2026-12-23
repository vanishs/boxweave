package control

import "testing"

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
