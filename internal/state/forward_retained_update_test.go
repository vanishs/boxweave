package state

import (
	"context"
	"encoding/json"
	"strings"
	"testing"
)

func TestForwardRetainableUpdateIntent(t *testing.T) {
	const id = "11111111-1111-4111-8111-111111111111"
	for _, c := range []struct {
		changes string
		want    bool
	}{
		{`{"GPUDevices":[{"pci":"0000:00:02.0","vendor_id":"8086","product_id":"1912"}],"CPU":null,"MemoryMiB":null,"DiskGiB":null,"Nesting":null,"Internet":null,"Options":{"boot.autostart":false}}`, true},
		{`{"Description":"owned","Options":{}}`, true},
		{`{"GPUDevices":[],"Options":{}}`, true},
		{`{"Options":{"boot.autostart":false}}`, true},
		{`{"Description":"first","Description":"second","Options":{}}`, false},
		{`{"Options":{"boot.autostart":true,"boot.autostart":false}}`, false},
		{`{"Options":{}}`, false},
		{`{"GPUDevices":null}`, false},
		{`{"GPUDevices":[{"pci":"0000:00:02.0","vendor_id":"8086","product_id":"1912","id":"1"}]}`, false},
		{`{"GPUDevices":[{"pci":"","vendor_id":"8086","product_id":"1912"}]}`, false},
		{`{"DiskGiB":10,"GPUDevices":[]}`, false},
		{`{"Internet":false,"GPUDevices":[]}`, false},
		{`{"Options":{"security.privileged":true}}`, false},
		{`{"Description":"owned","Options":{"boot.autostart":null}}`, false},
		{`{"raw.lxc":"invalid","GPUDevices":[]}`, false},
	} {
		raw, err := json.Marshal(map[string]any{"box_id": id, "changes": json.RawMessage(c.changes)})
		if err != nil {
			t.Fatal(err)
		}
		if got := forwardRetainableUpdateIntent(raw, id); got != c.want {
			t.Errorf("%s: got %v want %v", c.changes, got, c.want)
		}
		if forwardRetainableUpdateIntent(raw, "other") {
			t.Fatal("foreign intent accepted")
		}
	}
}

func TestForwardRetainedUpdateLedgerContinuity(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	raw, err := json.Marshal(map[string]any{"box_id": box.UUID, "changes": json.RawMessage(`{"GPUDevices":[{"pci":"0000:00:02.0","vendor_id":"8086","product_id":"1912"}],"CPU":null,"MemoryMiB":null,"DiskGiB":null,"Nesting":null,"Internet":null,"Options":{"boot.autostart":false}}`)})
	if err != nil {
		t.Fatal(err)
	}
	orig, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "forward-retained-update-original", RequestID: "update", Action: "box_update", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.NativeAck(ctx, orig.ID, rNative); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); err != nil {
		t.Fatal(err)
	}
	snap := &DiagnosticSnapshot{store: s}
	proof, err := snap.ReadForwardRetainedUpdate(ctx, box.Project, orig.ID)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = snap.ForwardUpgradeDigest(ctx); err == nil {
		t.Fatal("ordinary upgrade accepted UNKNOWN")
	}
	if _, err = snap.ForwardUpgradeDigestRetainingUpdate(ctx, box.Project, orig.ID, strings.Repeat("a", 64)); err == nil {
		t.Fatal("wrong review accepted")
	}
	before, err := snap.ForwardUpgradeDigestRetainingUpdate(ctx, box.Project, orig.ID, proof.Digest)
	if err != nil || len(before) != 64 {
		t.Fatal(before, err)
	}
	after, err := snap.ForwardUpgradeDigestRetainingUpdate(ctx, box.Project, orig.ID, proof.Digest)
	if err != nil || after != before {
		t.Fatal("retained ledger witness changed", after, err)
	}
	again, err := snap.ReadForwardRetainedUpdate(ctx, box.Project, orig.ID)
	if err != nil || again.Digest != proof.Digest || again.Target.State != "UNKNOWN" || len(again.Claims) != 1 || again.Claims[0] != "box:"+box.Name {
		t.Fatal("original or claim not retained", err)
	}
}
