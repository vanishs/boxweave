package state

import (
	"context"
	"encoding/json"
	"errors"
	"testing"
	"time"

	"github.com/vanishs/boxweave/internal/peerscope"
)

func TestPR211DescriptionOnlyScope(t *testing.T) {
	for _, tc := range []struct {
		raw string
		ok  bool
	}{
		{`{"box_id":"b","changes":{"Description":"","CPU":null,"MemoryMiB":null,"DiskGiB":null,"Nesting":null,"Internet":null,"Options":{}}}`, true},
		{`{"box_id":"b","changes":{"Description":"a","Internet":false}}`, false},
		{`{"box_id":"b","changes":{"Description":"a","CPU":1}}`, false},
		{`{"box_id":"b","changes":{"Description":"a","Options":{"boot.autostart":false}}}`, false},
		{`{"box_id":"b","changes":{"Description":null}}`, false},
		{`{"box_id":"b","changes":{"Description":"a","unknown":null}}`, false},
		{`{"box_id":"other","changes":{"Description":"a"}}`, false},
	} {
		if got := descriptionOnlyUpdate([]byte(tc.raw), "b"); got != tc.ok {
			t.Errorf("%s: %v", tc.raw, got)
		}
	}
}

func TestPR211IndependentDescriptionAndExecReadiness(t *testing.T) {
	ctx := context.Background()
	s, first, in, pin := p1CreateFixture(t, true)
	pin.ACL, _ = peerscope.ACLName(in.Project, in.Bridge, p1UUID)
	if e := s.FinalizeVerifiedScopedCreate(ctx, first.ID, in.Project, in.Name, p1UUID, pin); e != nil {
		t.Fatal(e)
	}
	_, tok, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	pending := in
	pending.Name = "beta"
	raw, _ := json.Marshal(pending)
	a := Admission{Layer: in.Project, ActorID: tok.ID, TokenID: tok.ID, Key: "pr211-independent-beta-create", RequestID: "fixture", Action: "box_create", ResourceKey: "box:beta", SafeIntent: raw}
	original, e := s.AdmitScoped(ctx, a)
	if e != nil {
		t.Fatal(e)
	}
	if e = s.Claim(ctx, original.ID); e != nil {
		t.Fatal(e)
	}
	other := VerifiedCreateBinding{in.Bridge, peerscope.QuarantineACL, "02:16:3e:11:22:44", "10.243.18.12", "fd43:18::12"}
	if ok, e := s.StageCreateBinding(ctx, original.ID, in.Project, pending.Name, other); e != nil || !ok {
		t.Fatal(ok, e)
	}
	if e = s.NativeAck(ctx, original.ID, "beta-native"); e != nil {
		t.Fatal(e)
	}
	if e = s.Unknown(ctx, original.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); e != nil {
		t.Fatal(e)
	}
	update := a
	update.Action = "box_update"
	update.Key = "pr211-alpha-description-only"
	update.BoxUUID, update.Incarnation = p1UUID, p1UUID
	update.ResourceKey = "box:" + in.Name
	update.SafeIntent = []byte(`{"box_id":"` + p1UUID + `","changes":{"Description":"new","CPU":null,"MemoryMiB":null,"DiskGiB":null,"Nesting":null,"Internet":null,"Options":{}}}`)
	bad := update
	bad.Key = "pr211-alpha-network-change"
	bad.SafeIntent = []byte(`{"box_id":"` + p1UUID + `","changes":{"Description":"new","Internet":true}}`)
	var block AdmissionBlock
	if _, e = s.AdmitScoped(ctx, bad); !errors.As(e, &block) || block.OriginalID != original.ID {
		t.Fatal("network change escaped", block, e)
	}
	m, e := s.AdmitScoped(ctx, update)
	if e != nil {
		t.Fatal("description-only blocked", e)
	}
	if e = s.CancelQueued(ctx, a.Layer, m.ID); e != nil {
		t.Fatal(e)
	}
	wait := update
	wait.Key = "pr211-alpha-exec-readiness"
	wait.Action = ReadinessAction
	intent, _ := NormalizeReadinessIntent(ReadinessIntent{BoxID: p1UUID})
	wait.SafeIntent, _ = json.Marshal(intent)
	r, e := s.AdmitScoped(ctx, wait)
	if e != nil {
		t.Fatal(e)
	}
	if e = s.ClaimReadiness(ctx, r.ID); e != nil {
		t.Fatal("independent probe blocked", e)
	}
	p1AssertOriginal(t, s, original.ID, "UNKNOWN", "beta-native")
}
