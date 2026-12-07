package install

import "testing"

func TestP3PendingFreshActivation(t *testing.T) {
	fresh := Manifest{ScopedPeerMode: nativePeerFreshMode, RestartRequired: true}
	if !fresh.PendingFreshActivation() {
		t.Fatal("fresh stage not recognized")
	}
	for _, m := range []Manifest{
		{},
		{ScopedPeerMode: nativePeerFreshMode},
		{ScopedPeerMode: nativePeerFreshMode, RestartRequired: true, ServiceActive: true},
		{ScopedPeerMode: "unknown", RestartRequired: true},
		{ScopedPeerMode: nativePeerFreshMode, RestartRequired: true, RetirementBridge: "old"},
	} {
		if m.PendingFreshActivation() {
			t.Fatal("non-fresh manifest accepted")
		}
	}
}
