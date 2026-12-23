package native

import "testing"

func TestValidPowerRequestForceStop(t *testing.T) {
	if !validPowerRequest("stop", 0, true) || !validPowerRequest("stop", 30, false) {
		t.Fatal("valid stop requests refused")
	}
	for _, tc := range []struct {
		action  string
		timeout int
		force   bool
	}{
		{"stop", 30, true},
		{"stop", 0, false},
		{"start", 0, true},
		{"restart", 0, true},
		{"stop", 601, false},
	} {
		if validPowerRequest(tc.action, tc.timeout, tc.force) {
			t.Fatalf("accepted invalid power request: %+v", tc)
		}
	}
}
