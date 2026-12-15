package install

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/peerscope"
	"github.com/vanishs/boxweave/internal/state"
)

func baselineRecordGolden(t *testing.T, name string, raw []byte) []byte {
	t.Helper()
	// Digest inputs without a final LF are raw wire fixtures, not repository
	// JSON documents; never trim, append or normalize bytes here.
	if filepath.Ext(name) == "" {
		name += ".json"
	}
	path := filepath.Join("testdata", "evolution_baseline_records", name)

	want, err := os.ReadFile(path)
	if err != nil || !bytes.Equal(raw, want) {
		t.Fatalf("baseline record %s changed: %v (got SHA %s)", name, err, diagnosticHash(raw))
	}
	return want
}

func recordBytes(t *testing.T, path string) []byte {
	t.Helper()
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return raw
}

func TestEvolutionBaselineRootRecordWires(t *testing.T) {
	uid := uint32(os.Geteuid())
	dir := filepath.Join(t.TempDir(), "journal")
	d, err := nativePeerFreshJournalCreateAt(dir, uid)
	if err != nil {
		t.Fatal(err)
	}
	defer d.Close()
	pre := historicalSharesPolicyFixture(t)
	pre.Schema = 2
	pre.AfterProject = freshSharesProject(pre.BeforeProject)
	r := pre.Origin
	r.Status = "DISPATCH_UNKNOWN"
	if err = nativePeerFreshJournalWrite(d, r); err != nil {
		t.Fatal(err)
	}
	p := filepath.Join(dir, "intent.json")
	a := baselineRecordGolden(t, "fresh-intent-v1", recordBytes(t, p))
	if err = nativePeerFreshJournalWrite(d, r); err == nil {
		t.Fatal("immutable fresh intent overwritten")
	}
	// B appends the matching receipt, and the baseline reader accepts
	// the exact A intent plus B receipt without interpreting new fields.
	want := r
	want.Status = "INITIAL_GUARD_VERIFIED"
	if err = nativePeerFreshJournalWrite(d, want); err != nil {
		t.Fatal(err)
	}
	baselineRecordGolden(t, "fresh-verified-v1", recordBytes(t, filepath.Join(dir, "guard-verified.json")))
	if err = nativePeerFreshJournalVerifiedAt(dir, uid, want); err != nil || !bytes.Equal(a, recordBytes(t, p)) {
		t.Fatalf("fresh chain: %v", err)
	}
	for _, bad := range [][]byte{bytes.Replace(a, []byte(`"Schema":1`), []byte(`"Schema":2`), 1), bytes.Replace(a, []byte(`"Schema":1`), []byte(`"Schema":1,"Future":true`), 1), bytes.Replace(a, []byte(`"Schema":1`), []byte(`"Schema":1,"Schema":1`), 1)} {
		if err = os.WriteFile(p, bad, 0600); err != nil {
			t.Fatal(err)
		}
		if _, err = nativePeerFreshJournalRead(d, "DISPATCH_UNKNOWN"); err == nil {
			t.Fatal("future/ambiguous fresh intent accepted")
		}
	}
	if err = os.WriteFile(p, a, 0600); err != nil {
		t.Fatal(err)
	}
	if err = scopedRetirementPreimageWrite(d, pre); err != nil {
		t.Fatal(err)
	}
	prePath := filepath.Join(dir, scopedRetirementPreimageName)
	baselineRecordGolden(t, "retirement-preimage-v2", recordBytes(t, prePath))
	if uid != 0 {
		t.Log("root-only preimage/lifecycle reader tested in owned source lab")
		return
	}
	actual, err := scopedPreimageReadValidatedAt(dir, pre.Origin, scopedRetirementPreimageValid)
	if err != nil || !reflect.DeepEqual(actual, pre) {
		t.Fatalf("preimage read: %v", err)
	}
	original := recordBytes(t, prePath)
	if err = os.WriteFile(prePath, bytes.Replace(original, []byte(`"Schema":2`), []byte(`"Schema":3`), 1), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err = scopedPreimageReadValidatedAt(dir, pre.Origin, scopedRetirementPreimageValid); err == nil {
		t.Fatal("unrecognized preimage schema accepted")
	}
	if err = os.WriteFile(prePath, original, 0600); err != nil {
		t.Fatal(err)
	}
	opDir := filepath.Join(dir, "op-fixture")
	op, err := nativePeerFreshJournalCreateAt(opDir, uid)
	if err != nil {
		t.Fatal(err)
	}
	defer op.Close()
	acl, err := peerscope.ACLName(r.Project, r.Bridge, pr178A)
	if err != nil {
		t.Fatal(err)
	}
	l := scopedLifecycleRecord{Schema: 2, Kind: "CREATE", Status: "DISPATCH_UNKNOWN", OriginalID: strings.Repeat("a", 32), NativeID: "fixture-native", Project: r.Project, Name: "fixture-box", UUID: pr178A, HostSHA256: r.HostSHA256, GuardSHA256: r.GuardSHA256, PlanSHA256: strings.Repeat("e", 64), Binding: state.VerifiedCreateBinding{Bridge: r.Bridge, ACL: acl, MAC: "02:16:3e:11:22:33", IPv4: "10.55.8.11", IPv6: "fd55:8::11"}, Start: true, Internet: true, BootAutostart: false, Shares: true}
	for _, status := range []string{"DISPATCH_UNKNOWN", "ACL_VERIFIED", "VERIFIED"} {
		l.Status = status
		if err = scopedLifecycleWrite(op, l); err != nil {
			t.Fatal(err)
		}
		path := filepath.Join(opDir, scopedLifecycleFile(status))
		if status != "ACL_VERIFIED" {
			baselineRecordGolden(t, "lifecycle-"+strings.ToLower(status)+"-v2", recordBytes(t, path))
		}
		if got, e := scopedLifecycleRead(op, status); e != nil || got != l {
			t.Fatalf("lifecycle read: %v", e)
		}
		if err = scopedLifecycleWrite(op, l); err == nil {
			t.Fatal("lifecycle original replaced")
		}
	}
	finalPath := filepath.Join(opDir, "verified.json")
	final := recordBytes(t, finalPath)
	if err = os.WriteFile(finalPath, bytes.Replace(final, []byte(`"Schema":2`), []byte(`"Schema":2,"FutureEffect":true`), 1), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err = scopedLifecycleRead(op, "VERIFIED"); err == nil {
		t.Fatal("future lifecycle effect accepted")
	}
}

func TestEvolutionBaselineBootRecordChain(t *testing.T) {
	ctx := context.Background()
	proof, nw, obs := pr178FourRootScopedFixture(t)
	proof.Before = nil
	proof.After = proof.After[1:]
	r := nativePeerFreshJournalRecord{Schema: 1, Mode: nativePeerFreshMode, HostSHA256: strings.Repeat("b", 64), Project: proof.Intent.Project, Bridge: proof.Intent.Bridge, IPv4CIDR: nw.Config["ipv4.address"], IPv6CIDR: nw.Config["ipv6.address"]}
	initial, err := nativePeerFreshInitialGuard(pr178GuardTarget(), nw)
	if err != nil {
		t.Fatal(err)
	}
	dir := filepath.Join(t.TempDir(), "journal")
	uid := uint32(os.Geteuid())
	d, err := nativePeerFreshJournalCreateAt(dir, uid)
	if err != nil {
		t.Fatal(err)
	}
	defer d.Close()
	write := func(p state.ScopedPeerOriginalProof) (NativePeerGuardPlan, scopedPeerBootPolicy, string) {
		t.Helper()
		plan, e := NativePeerScopedRootTransitionFromEvidence(p, nw, obs)
		if e != nil {
			t.Fatal(e)
		}
		raw, e := json.Marshal(p)
		if e != nil {
			t.Fatal(e)
		}
		if p.Intent.Allow {
			baselineRecordGolden(t, "peer-original-proof-v2.wire", raw)
			baselineRecordGolden(t, "peer-intent-v2.wire", mustRecordJSON(t, p.Intent))
		}
		sha := state.ScopedPeerProofSHA256(p)
		hash := sha256.Sum256(append([]byte("boxweave/scoped-peer-original/v2\n"), raw...))
		if sha != hex.EncodeToString(hash[:]) {
			t.Fatal("peer proof digest framing changed")
		}
		recovery := p
		recovery.RecoveryOnly = true
		if state.ScopedPeerProofSHA256(recovery) != sha {
			t.Fatal("recovery marker changed original identity")
		}
		scope := scopedPeerEffectJournalScope{r.HostSHA256, sha, strings.Repeat("c", 64)}
		rec, e := nativeScopedPeerEffectsOnce(ctx, dir, uid, plan, scope, func(_ context.Context, i int) (string, error) {
			return nativePrepareStateDigest("fixture-prefix", i), nil
		}, func(context.Context, nativePeerScopedEffectStep) error { return nil })
		if e != nil {
			t.Fatal(e)
		}
		if _, _, e = scopedPeerBootCurrent(dir, uid, r, initial, ""); e == nil {
			t.Fatal("unpublished proof restored")
		}
		receipt := state.ScopedPeerRootReceipt{OriginalID: p.OriginalID, Project: r.Project, Bridge: r.Bridge, Status: rec.Status, ProofSHA256: scope.LedgerSHA256, PlanSHA256: rec.PlanSHA256, FinalSHA256: rec.FinalSHA256, VerifiedSteps: rec.VerifiedSteps}
		if e = scopedPeerBootPublish(ctx, dir, uid, r, initial, p, receipt, func(_ context.Context, g NativePeerGuardPlan) error {
			if g != plan.GuardAfter {
				t.Fatal("wrong policy")
			}
			return nil
		}); e != nil {
			t.Fatal(e)
		}
		guard, last, e := scopedPeerBootCurrent(dir, uid, r, initial, "")
		if e != nil || guard != plan.GuardAfter {
			t.Fatalf("baseline boot reader refused: %v", e)
		}
		name := scopedPeerBootPolicyName(last.Sequence)
		wire := baselineRecordGolden(t, "boot-policy-"+map[bool]string{true: "grant", false: "revoke"}[p.Intent.Allow]+"-v2", recordBytes(t, filepath.Join(dir, name)))
		_, digest, e := scopedPeerBootReadDigest(d, uid, name)
		independent := sha256.Sum256(append([]byte("\"scoped-peer-boot-policy-v2\"\n"), wire...))
		if e != nil || digest != hex.EncodeToString(independent[:]) || digest != nativePrepareStateDigest("scoped-peer-boot-policy-v2", last) {
			t.Fatal("boot policy digest framing changed")
		}
		if p.Intent.Allow {
			origDir := filepath.Join(dir, "peer-"+p.OriginalID)
			baselineRecordGolden(t, "peer-step-intent-v2", recordBytes(t, filepath.Join(origDir, "step-00-intent.json")))
			baselineRecordGolden(t, "peer-terminal-v2", recordBytes(t, filepath.Join(origDir, "complete.json")))
		}
		_, driver, sysfs, _ := pr178RootKernelFixture(t)
		for _, a := range plan.ExpectedAfterByUUID {
			driver.aclByName[a.Name].NetworkACLPut = a.NetworkACLPut
		}
		witness, e := nativeScopedPeerRecoverWithDriver(ctx, dir, uid, r, initial, func(context.Context) (state.ScopedPeerOriginalProof, error) { return recovery, nil }, driver, sysfs, func(_ context.Context, g NativePeerGuardPlan) error {
			if g != guard {
				t.Fatal("wrong restored guard")
			}
			return nil
		}, func(context.Context, state.ScopedPeerOriginalProof, nativePeerScopedSDKSnapshot) (string, error) {
			return strings.Repeat("a", 64), nil
		})
		if e != nil || !witness.RecoveryOnly || witness.OriginalID != p.OriginalID || witness.ProofSHA256 != sha {
			t.Fatalf("read-only recovery: %v", e)
		}
		return guard, last, digest
	}
	_, first, firstDigest := write(proof)
	path := filepath.Join(dir, scopedPeerBootPolicyName(1))
	old := recordBytes(t, path)
	before, err := os.Stat(path)
	if err != nil {
		t.Fatal(err)
	}
	proof.OriginalID = strings.Repeat("f", 32)
	proof.Intent.Allow = false
	proof.Before = proof.After
	proof.After = nil
	proof.RevokedAfter = proof.Before
	lastGuard, last, _ := write(proof)
	after, err := os.Stat(path)
	if err != nil || first.Sequence != 1 || last.Sequence != 2 || last.PreviousSHA256 != firstDigest || lastGuard != initial || !bytes.Equal(old, recordBytes(t, path)) || !os.SameFile(before, after) {
		t.Fatal("B changed original A policy")
	}
	// A correctly rehashed but unsupported policy schema or extra field
	// still cannot become boot/recovery authority.
	second := filepath.Join(dir, scopedPeerBootPolicyName(2))
	raw := recordBytes(t, second)
	for _, bad := range [][]byte{bytes.Replace(raw, []byte(`"Schema":2`), []byte(`"Schema":3`), 1), bytes.Replace(raw, []byte(`"Schema":2`), []byte(`"Schema":2,"Future":true`), 1), bytes.Replace(raw, []byte(last.PreviousSHA256), []byte(strings.Repeat("d", 64)), 1)} {
		if err = os.WriteFile(second, bad, 0600); err != nil {
			t.Fatal(err)
		}
		if _, _, err = scopedPeerBootCurrent(dir, uid, r, initial, ""); err == nil {
			t.Fatal("unknown or changed record restored")
		}
	}
	if err = os.WriteFile(second, raw, 0600); err != nil {
		t.Fatal(err)
	}
	if _, p, e := scopedPeerBootCurrent(dir, uid, r, initial, ""); e != nil || p.Sequence != 2 {
		t.Fatal("exact original restoration refused", e)
	}
}
func mustRecordJSON(t *testing.T, v any) []byte {
	t.Helper()
	raw, e := json.Marshal(v)
	if e != nil {
		t.Fatal(e)
	}
	return raw
}

func TestEvolutionBaselineOpaqueHandoffCleanup(t *testing.T) {
	h := testForwardAdmission()
	h.Phase = "COMPLETE"
	body := []byte(`{"schema":912,"future_route":{"unrecognized":true}}`)
	raw, err := encodeForwardAdmission(h, body)
	if err != nil {
		t.Fatal(err)
	}
	baselineRecordGolden(t, "admission-opaque-v1", raw)
	e, err := decodeForwardAdmission(raw)
	if err != nil || !bytes.Equal(e.Body, body) {
		t.Fatal("stable header cannot read future body")
	}
	if _, err = decodeForwardReceiptBody(e); err == nil {
		t.Fatal("baseline full reader reinterpreted future body")
	}
	if !e.Admission.permitsStartup(h.HostSHA256, h.Project, h.TargetSHA256, h.TargetManifestSHA256, h.TargetSchema, h.TargetLayout) {
		t.Fatal("exact older target refused")
	}
	if os.Geteuid() != 0 {
		t.Skip("owned cleanup fixture requires root")
	}
	dir := t.TempDir()
	fence := filepath.Join(dir, "fence")
	retained := filepath.Join(dir, "retained")
	handoff := filepath.Join(dir, "handoff")
	review := ForwardUpgradeReview{HostSHA256: h.HostSHA256, Project: h.Project, Source: forwardTestIdentity("1.0.0", "d"), ManifestSHA: h.TargetManifestSHA256}
	if review.Source.SHA256 != h.TargetSHA256 {
		t.Fatal("fixture source mismatch")
	}
	// The original startup header has a valid digest even if the newer
	// body has a schema this reader cannot understand. It must remain
	// while a fence or exact coordinator remains.
	if err = os.WriteFile(handoff, raw, 0644); err != nil {
		t.Fatal(err)
	}
	cleanup := func(r ForwardUpgradeReview) error {
		return clearCompletedForwardHandoffAt(fence, retained, handoff, h.HostSHA256, r)
	}
	for _, path := range []string{fence, retained} {
		if err = os.WriteFile(path, []byte("original"), 0644); err != nil {
			t.Fatal(err)
		}
		if err = cleanup(review); err == nil || !bytes.Equal(raw, recordBytes(t, handoff)) {
			t.Fatal("active original cleared")
		}
		if err = os.Remove(path); err != nil {
			t.Fatal(err)
		}
	}
	for _, change := range []func(*ForwardUpgradeReview){func(r *ForwardUpgradeReview) { r.Project = "user-1003" }, func(r *ForwardUpgradeReview) { r.Source.SHA256 = strings.Repeat("f", 64) }, func(r *ForwardUpgradeReview) { r.ManifestSHA = strings.Repeat("f", 64) }, func(r *ForwardUpgradeReview) { r.Source.Build.StateSchema++ }, func(r *ForwardUpgradeReview) { r.Source.Build.FilesystemLayout++ }} {
		bad := review
		change(&bad)
		if err = cleanup(bad); err == nil || !bytes.Equal(raw, recordBytes(t, handoff)) {
			t.Fatal("foreign completed handoff cleared")
		}
	}
	for _, phase := range []string{"STARTING", "ACTIVATING"} {
		x := h
		x.Phase = phase
		bad, err := encodeForwardAdmission(x, body)
		if err != nil {
			t.Fatal(err)
		}
		if err = os.WriteFile(handoff, bad, 0644); err != nil {
			t.Fatal(err)
		}
		if err = cleanup(review); err == nil || !bytes.Equal(bad, recordBytes(t, handoff)) {
			t.Fatal("non-completed handoff cleared")
		}
	}
	damaged := bytes.Replace(raw, []byte(`"body":"`), []byte(`"body":"A`), 1)
	if err = os.WriteFile(handoff, damaged, 0644); err != nil {
		t.Fatal(err)
	}
	if err = cleanup(review); err == nil || !bytes.Equal(damaged, recordBytes(t, handoff)) {
		t.Fatal("tampered handoff cleared")
	}
	if err = os.WriteFile(handoff, raw, 0644); err != nil {
		t.Fatal(err)
	}
	if err = cleanup(review); err != nil {
		t.Fatal("valid completed opaque record not cleared", err)
	}
	if _, err = os.Lstat(handoff); !os.IsNotExist(err) {
		t.Fatal("handoff remains")
	}
	if err = cleanup(review); err != nil {
		t.Fatal("repeat cleanup", err)
	}
}
