package native

import "testing"

func TestNativePowerPauseResume(t *testing.T) {
	if !validPowerRequest("freeze", 30, false) || !validPowerRequest("unfreeze", 30, false) {
		t.Fatal("freeze/unfreeze requests refused")
	}
	if validPowerRequest("freeze", 0, true) || validPowerRequest("unfreeze", 30, true) {
		t.Fatal("force is stop-only")
	}
	if !nativePowerAllows("freeze", "Running") || !nativePowerAllows("freeze", "Ready") || nativePowerAllows("freeze", "Frozen") || nativePowerAllows("freeze", "Stopped") {
		t.Fatal("freeze source states")
	}
	if !nativePowerAllows("unfreeze", "Frozen") || nativePowerAllows("unfreeze", "Running") {
		t.Fatal("unfreeze source states")
	}
	if !nativePowerAllows("stop", "Frozen") || nativePowerAllows("start", "Frozen") || nativePowerAllows("restart", "Frozen") {
		t.Fatal("paused box power matrix")
	}
	if !validPowerRequest("stop", 0, true) || validPowerRequest("stop", 30, true) {
		t.Fatal("forced stop must use timeout 0")
	}
	if guestFilePowerAllowed("Frozen", true) {
		t.Fatal("Frozen file sessions must stay refused")
	}
	if !peerACLPowerObserved("Frozen") || !peerACLPowerObserved("Running") || peerACLPowerObserved("Error") {
		t.Fatal("Frozen must remain an observable pinned NIC power state")
	}
}
