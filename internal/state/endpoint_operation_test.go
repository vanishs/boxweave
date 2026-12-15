package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"testing"

	"github.com/vanishs/boxweave/internal/endpoint"
	"github.com/vanishs/boxweave/internal/hostlayout"
)

func typedEndpointFixture(t *testing.T, unixListener bool) (*Store, Admission, Receipt) {
	t.Helper()
	s := newStore(t)
	b4OwnedFixture(t, s, "user-1001", "a", s4b2RootSrc)
	a := a4ForwardAdmission(b5DeleteAdmission(t, s, s4b2RootSrc, "a"), 24106)
	l := endpoint.Endpoint{Type: endpoint.TCP, Address: "127.0.0.1", Port: 24106}
	if unixListener {
		l = endpoint.Endpoint{Type: endpoint.Unix}
	}
	i := EndpointForwardIntent{BoxID: a.BoxUUID, Endpoints: endpoint.Pair{Listen: l, Connect: endpoint.Endpoint{Type: endpoint.Unix, Path: "@app"}}}
	var err error
	a.ForwardCreate, a.SafeIntent, a.ResourceKeys, err = EndpointForwardAdmission(i)
	if err != nil {
		t.Fatal(err)
	}
	r := a4AdmitMode(t, s, a, true)
	return s, a, r
}

func endpointObservationFixture() (hostlayout.EndpointObservation, hostlayout.EndpointObservation) {
	before := hostlayout.EndpointObservation{Directory: hostlayout.EndpointIdentity{Device: 2, Inode: 3, ChangeSec: 5}}
	created := before
	created.Directory.ChangeSec++
	created.Present = true
	created.Socket = hostlayout.EndpointIdentity{Device: 2, Inode: 4, ChangeSec: 6}
	return before, created
}

func endpointDeleteFixture(t *testing.T, s *Store, a Admission, f ForwardClaim) Receipt {
	t.Helper()
	a.Action = "endpoint_forward_delete"
	a.Key = "typed-endpoint-delete-original-001"
	a.RequestID = a.Key
	a.ForwardCreate = nil
	a.ForwardDeleteID = f.ForwardID
	key, e := f.Endpoints.ListenerKey(f.ForwardID)
	if e != nil {
		t.Fatal(e)
	}
	a.ResourceKeys = []string{"box:" + a.BoxUUID, key}
	a.SafeIntent, _ = json.Marshal(map[string]string{"forward_id": f.ForwardID})
	return a4AdmitMode(t, s, a, true)
}

func TestEndpointTypedAdmissionStableReplay(t *testing.T) {
	ctx := context.Background()
	for _, unixListener := range []bool{false, true} {
		s, a, r := typedEndpointFixture(t, unixListener)
		f, e := s.GetForward(ctx, a.Layer, r.ID)
		if e != nil {
			t.Fatal(e)
		}
		expected, e := endpoint.ResolveRequest(r.ID, a.ForwardCreate.Endpoints)
		if e != nil || expected != f.Endpoints {
			t.Fatal(expected, f, e)
		}
		key, e := f.Endpoints.ListenerKey(f.ForwardID)
		if e != nil {
			t.Fatal(e)
		}
		var n int
		if e = s.db.QueryRow("SELECT count(*) FROM operation_resource_claims WHERE operation_id=? AND layer=? AND resource_key=?", r.ID, a.Layer, key).Scan(&n); e != nil || n != 1 {
			t.Fatal(n, e)
		}
		for _, replay := range []func(context.Context, Admission) (Receipt, error){s.Replay, s.AdmitScoped} {
			dup, e := replay(ctx, a)
			if e != nil || !dup.Duplicate || dup.ID != r.ID || dup.TrackingID != r.TrackingID {
				t.Fatal(dup, e)
			}
			changed := a
			modified := *a.ForwardCreate
			modified.Endpoints.Connect.Path = "@different"
			changed.ForwardCreate = &modified
			if _, e = replay(ctx, changed); !errors.Is(e, ErrInvalid) {
				t.Fatal("admission differs from intent", e)
			}
			intent := EndpointForwardIntent{BoxID: a.BoxUUID, Endpoints: modified.Endpoints}
			changed.ForwardCreate, changed.SafeIntent, changed.ResourceKeys, e = EndpointForwardAdmission(intent)
			if e != nil {
				t.Fatal(e)
			}
			if _, e = replay(ctx, changed); !errors.Is(e, ErrConflict) {
				t.Fatal("changed target replay accepted", e)
			}
		}
	}
}

func TestEndpointMixedNetworkUnknownRecovery(t *testing.T) {
	ctx := context.Background()
	s, a, r := typedEndpointFixture(t, false)
	a4Unknown(t, s, r.ID, true)
	req, target := a4Request(t, s, r.ID)
	if !target.ForwardReady || target.Forward.Endpoints.Connect.Path != "@app" {
		t.Fatal(target)
	}
	a4SettleMode(t, s, req, target, a4ForwardProof(target), true)
	f, e := s.GetForward(ctx, a.Layer, r.ID)
	if e != nil || f.State != "CONFIRMED" {
		t.Fatal(f, e)
	}
	d := endpointDeleteFixture(t, s, a, f)
	a4Unknown(t, s, d.ID, true)
	req, target = a4Request(t, s, d.ID)
	if !target.ForwardReady {
		t.Fatal(target)
	}
	a4SettleMode(t, s, req, target, a4ForwardProof(target), true)
}

func TestEndpointUnixTerminalEvidenceAtomicAndRecovery(t *testing.T) {
	ctx := context.Background()
	s, a, r := typedEndpointFixture(t, true)
	before, created := endpointObservationFixture()
	if e := s.RecordEndpointDispatchEvidence(ctx, r.ID, before); !errors.Is(e, ErrState) {
		t.Fatal("evidence before claim", e)
	}
	mustUnknownTest(t, s.Claim(ctx, r.ID))
	mustUnknownTest(t, s.RecordEndpointDispatchEvidence(ctx, r.ID, before))
	if e := s.RecordEndpointDispatchEvidence(ctx, r.ID, before); e == nil {
		t.Fatal("repeated dispatch observation accepted")
	}
	mustUnknownTest(t, s.NativeAck(ctx, r.ID, rNative))
	if e := s.FinalizeVerifiedForward(ctx, r.ID, true); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("Unix finalized without proof", e)
	}
	proof := EndpointTerminalProof{NativeID: rNative, Socket: created}
	bad := proof
	bad.NativeID = "foreign-native"
	if e := s.FinalizeVerifiedEndpointForward(ctx, r.ID, true, bad); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("wrong receipt accepted", e)
	}
	bad = proof
	bad.Socket.Directory.Inode++
	if e := s.FinalizeVerifiedEndpointForward(ctx, r.ID, true, bad); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("wrong directory accepted", e)
	}
	_, e := s.db.Exec("CREATE TRIGGER endpoint_cut BEFORE UPDATE ON operations WHEN NEW.state='SUCCEEDED' BEGIN SELECT RAISE(ABORT,'fixture cut'); END")
	mustUnknownTest(t, e)
	if e = s.FinalizeVerifiedEndpointForward(ctx, r.ID, true, proof); e == nil {
		t.Fatal("partial commit")
	}
	f, e := s.GetForward(ctx, a.Layer, r.ID)
	if e != nil || f.State != "PENDING" || f.SocketEvidence.Created.Present || f.SocketEvidence.Before != before {
		t.Fatal(f, e)
	}
	_, e = s.db.Exec("DROP TRIGGER endpoint_cut")
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Unknown(ctx, r.ID, "VERIFYING", "A4_TEST_ACK_LOST"))
	req, target := a4Request(t, s, r.ID)
	if !target.ForwardReady {
		t.Fatal(target)
	}
	p := a4ForwardProof(target)
	if _, e = s.CommitScopedRecovery(ctx, req, target, p); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("recovery without inode accepted", e)
	}
	p.EndpointTerminal = proof
	a4SettleMode(t, s, req, target, p, true)
	f, e = s.GetForward(ctx, a.Layer, r.ID)
	if e != nil || f.State != "CONFIRMED" || f.SocketEvidence.Created != created {
		t.Fatal(f, e)
	}
	// Delete needs original inode, and a remaining socket after native
	// success cannot be declared removed. No automatic unlink or retry.
	d := endpointDeleteFixture(t, s, a, f)
	mustUnknownTest(t, s.Claim(ctx, d.ID))
	replaced := created
	replaced.Socket.Inode++
	if e = s.RecordEndpointDispatchEvidence(ctx, d.ID, replaced); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("replaced socket accepted", e)
	}
	mustUnknownTest(t, s.RecordEndpointDispatchEvidence(ctx, d.ID, created))
	mustUnknownTest(t, s.NativeAck(ctx, d.ID, rNative))
	if e = s.FinalizeVerifiedEndpointForward(ctx, d.ID, false, proof); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("remaining socket accepted", e)
	}
	mustUnknownTest(t, s.Unknown(ctx, d.ID, "VERIFYING", "A4_TEST_ACK_LOST"))
	req, target = a4Request(t, s, d.ID)
	p = a4ForwardProof(target)
	p.EndpointTerminal = proof
	if _, e = s.CommitScopedRecovery(ctx, req, target, p); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("recovery with remaining socket accepted", e)
	}
	absent := before
	absent.Directory.ChangeSec += 3
	p.EndpointTerminal = EndpointTerminalProof{NativeID: rNative, Socket: absent}
	a4SettleMode(t, s, req, target, p, true)
	f, e = s.GetForward(ctx, a.Layer, r.ID)
	if e != nil || f.State != "REVOKED" || f.SocketEvidence.Deleted != absent {
		t.Fatal(f, e)
	}
	// The offline history oracle agrees with the original canonical proof.
	audit := func() error {
		tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
		if e != nil {
			return e
		}
		defer tx.Rollback()
		return checkScopedOfflineForwardHistory(ctx, tx, a.Layer)
	}
	if e = audit(); e != nil {
		t.Fatal("verified history rejected", e)
	}
	_, e = s.db.Exec("UPDATE forward_claims SET socket_before='',socket_created='',socket_delete_before='',socket_deleted='' WHERE forward_id=?", r.ID)
	mustUnknownTest(t, e)
	if e = audit(); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("missing historical socket proof accepted", e)
	}
}

func TestEndpointUnknownWithoutDispatchEvidenceIsRetained(t *testing.T) {
	ctx := context.Background()
	for _, withAck := range []bool{false, true} {
		s, a, r := typedEndpointFixture(t, true)
		a4Unknown(t, s, r.ID, withAck)
		req, target := a4Request(t, s, r.ID)
		_, created := endpointObservationFixture()
		p := a4ForwardProof(target)
		p.EndpointTerminal = EndpointTerminalProof{NativeID: rNative, Socket: created}
		if _, e := s.CommitScopedRecovery(ctx, req, target, p); e == nil {
			t.Fatal("missing dispatch evidence accepted")
		}
		f, e := s.GetForward(ctx, a.Layer, r.ID)
		if e != nil || f.State != "PENDING" {
			t.Fatal(f, e)
		}
	}
}

func TestEndpointDeleteCleanupRequiresVerifyingOriginal(t *testing.T) {
	ctx := context.Background()
	s, a, r := typedEndpointFixture(t, true)
	before, created := endpointObservationFixture()
	mustUnknownTest(t, s.Claim(ctx, r.ID))
	mustUnknownTest(t, s.RecordEndpointDispatchEvidence(ctx, r.ID, before))
	mustUnknownTest(t, s.NativeAck(ctx, r.ID, rNative))
	mustUnknownTest(t, s.FinalizeVerifiedEndpointForward(ctx, r.ID, true, EndpointTerminalProof{NativeID: rNative, Socket: created}))
	f, e := s.GetForward(ctx, a.Layer, r.ID)
	if e != nil {
		t.Fatal(e)
	}
	d := endpointDeleteFixture(t, s, a, f)
	if _, e = s.EndpointDeleteCleanupEvidence(ctx, a.Layer, d.ID, rNative); e == nil {
		t.Fatal("admitted delete authorized cleanup")
	}
	mustUnknownTest(t, s.Claim(ctx, d.ID))
	mustUnknownTest(t, s.RecordEndpointDispatchEvidence(ctx, d.ID, created))
	if _, e = s.EndpointDeleteCleanupEvidence(ctx, a.Layer, d.ID, rNative); e == nil {
		t.Fatal("no ack authorized cleanup")
	}
	mustUnknownTest(t, s.NativeAck(ctx, d.ID, rNative))
	if _, e = s.EndpointDeleteCleanupEvidence(ctx, a.Layer, d.ID, "different"); e == nil {
		t.Fatal("foreign ack authorized cleanup")
	}
	proof, e := s.EndpointDeleteCleanupEvidence(ctx, a.Layer, d.ID, rNative)
	if e != nil || proof.SocketEvidence.DeleteBefore != created || proof.OperationID != d.ID {
		t.Fatal(proof, e)
	}
	mustUnknownTest(t, s.Unknown(ctx, d.ID, "VERIFYING", "A4_TEST_ACK_LOST"))
	if _, e = s.EndpointDeleteCleanupEvidence(ctx, a.Layer, d.ID, rNative); e == nil {
		t.Fatal("read-only UNKNOWN authorized mutation")
	}
}

func TestEndpointConfirmedUnixBlocksRecyclingLifecycle(t *testing.T) {
	ctx := context.Background()
	s, a, r := typedEndpointFixture(t, true)
	before, created := endpointObservationFixture()
	mustUnknownTest(t, s.Claim(ctx, r.ID))
	mustUnknownTest(t, s.RecordEndpointDispatchEvidence(ctx, r.ID, before))
	mustUnknownTest(t, s.NativeAck(ctx, r.ID, rNative))
	mustUnknownTest(t, s.FinalizeVerifiedEndpointForward(ctx, r.ID, true, EndpointTerminalProof{NativeID: rNative, Socket: created}))
	for _, action := range []string{"box_stop", "box_start", "box_restart", "box_update", "box_rebuild", "snapshot_restore"} {
		next := a
		next.Action = action
		next.Key = "typed-endpoint-lifecycle-" + action
		next.RequestID = next.Key
		next.ForwardCreate = nil
		next.ResourceKeys = nil
		next.SafeIntent = []byte("{}")
		if _, e := s.AdmitScoped(ctx, next); e == nil {
			t.Fatal("recycling admitted", action)
		}
	}
}
