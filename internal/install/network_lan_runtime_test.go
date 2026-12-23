package install

import (
	"context"
	"encoding/json"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func (*pr178RootNativeReadDriver) lanBoundary(context.Context, string, string) (*nativeLANBoundary, error) {
	return nil, nil
}

func TestLANOfflineApprovalBinding(t *testing.T) {
	review := ScopedOfflineReview{Project: "user-1001"}
	digest := func(lan string) string {
		return scopedOfflineDigest(nativePeerFreshJournalRecord{}, scopedRetirementPreimage{},
			state.ScopedOfflineArchiveLedger{}, nil, scopedPeerBootPolicy{}, "guard", lan, review)
	}
	review.ReviewSHA256 = digest("original")
	if digest("original") != review.ReviewSHA256 || digest("changed") == review.ReviewSHA256 {
		t.Fatal("offline archive and final retirement must bind the same LAN review")
	}
}

func TestLANStageRecoveryOrder(t *testing.T) {
	for _, step := range []string{"native_quarantine_intent", "native_quarantine_preimage", "native_quarantine_acl", "native_project", "native_profile"} {
		if !stageNeedsLANFence(step) {
			t.Fatal("quarantine effect before LAN fence", step)
		}
	}
	for _, step := range []string{"native_guard_intent", "native_guard", "guard_receipt", "lan_activation", ""} {
		if stageNeedsLANFence(step) {
			t.Fatal("incorrect recovery order", step)
		}
	}
	if !stageNativePrefixAdvanced("guard_receipt", []string{"lan_fence", "native_quarantine_intent"}) ||
		stageNativePrefixAdvanced("guard_receipt", []string{"lan_fence", "native_project"}) ||
		stageNativePrefixAdvanced("guard_receipt", []string{"lan_fence"}) {
		t.Fatal("incorrect guard receipt successor")
	}
}

func TestLANReceipt(t *testing.T) {
	digest := strings.Repeat("a", 64)
	valid := "42 " + digest + "\n"
	if h, err := parseLANReceipt(valid, digest); err != nil || h != 42 {
		t.Fatal(h, err)
	}
	for _, data := range []string{"", valid + valid, "0" + valid, "0 " + digest + "\n", "junk " + valid,
		"18446744073709551616 " + digest + "\n", strings.TrimSpace(valid), strings.ReplaceAll(valid, "a", "b")} {
		if _, err := parseLANReceipt(data, digest); err == nil {
			t.Fatal("accepted ambiguous receipt", data)
		}
	}
}

func TestLANPreflightOriginalPhases(t *testing.T) {
	for _, a := range []string{"box_create", "box_start", "box_restart", "box_pause", "box_resume", "box_update"} {
		if !lanPreflightOriginal(a, "DISPATCHING", "") || lanPreflightOriginal(a, "UNKNOWN", "") || lanPreflightOriginal(a, "DISPATCHING", "id") || lanPreflightOriginal(a, "VERIFYING", "id") != (a == "box_create") {
			t.Fatal(a)
		}
	}
	if lanPreflightOriginal("box_stop", "DISPATCHING", "") || lanPreflightOriginal("box_rename", "DISPATCHING", "") || lanPreflightOriginal("box_create", "VERIFYING", "") {
		t.Fatal("unrelated or unbound effect")
	}
}
func TestLANPreflightIsReadOnlyOriginal(t *testing.T) {
	id := strings.Repeat("a", 32)
	req := NativePeerRootRequest{OperationID: id, ReviewMode: lanPreflight}
	if nativePeerRootValidateRequest(req) != nil || scopedLifecycleRequestKind(req, "box_create", "VERIFYING") != "" {
		t.Fatal("preflight must not select an effect")
	}
	for _, bad := range []NativePeerRootRequest{{ReviewMode: lanPreflight}, {OperationID: id, ReviewMode: lanPreflight, ReconcileApproved: true}, {OperationID: id, ReviewMode: lanPreflight, Key: "unexpected"}, {OperationID: id, ReviewMode: lanPreflight, ActorID: id}} {
		if nativePeerRootValidateRequest(bad) == nil {
			t.Fatal("mixed preflight request accepted")
		}
	}
}

func TestLANHandleFromExactCapture(t *testing.T) {
	p, err := lanTestBoundary().bootFence()
	if err != nil {
		t.Fatal(err)
	}
	objects, debug := nativeLANKernelTestFixture(t, p)
	verify := func() (uint64, error) {
		raw, err := json.Marshal(map[string]any{"nftables": objects})
		if err != nil {
			t.Fatal(err)
		}
		var h uint64
		err = nativeLANVerifyHandle(p, append([]byte(debug), raw...), &h)
		return h, err
	}
	objects[1]["table"]["handle"] = 733
	if h, e := verify(); e != nil || h != 733 {
		t.Fatalf("missing exact handle: %d %v", h, e)
	}
	objects = objects[:len(objects)-1]
	if h, e := verify(); e == nil || h != 0 {
		t.Fatal("partial table exposed a trusted handle")
	}
}

func TestLANRecordRejectsScopeDrift(t *testing.T) {
	const digest = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
	r := nativeLANRecord{HostSHA256: digest, NativeReview: digest, UplinkMAC: "02:00:00:00:00:01"}
	r.Digest = r.digest()
	if r.validate(digest, "user-a", "br0") == nil {
		t.Fatal("empty boundary accepted")
	}
	b := lanTestBoundary()
	r.Boundary = b
	r.Digest = r.digest()
	if err := r.validate(digest, b.Project, b.Owner.Name); err != nil {
		t.Fatal(err)
	}
	if r.validate(digest, "other", b.Owner.Name) == nil || r.validate(digest, b.Project, "other") == nil {
		t.Fatal("wrong scope accepted")
	}
	r.Boundary.Uplinks[0].Index++
	if r.validate(digest, b.Project, b.Owner.Name) == nil {
		t.Fatal("unapproved uplink accepted")
	}
}

func TestLANBootFenceReadback(t *testing.T) {
	b := lanTestBoundary()
	p, err := b.bootFence()
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(p.Ruleset, "meta iif ") || strings.Contains(p.Ruleset, b.Uplinks[0].Name) || strings.Count(p.Ruleset, "counter drop") != 9 || strings.Count(p.Ruleset, b.Gateway4.Masked().String()) != 3 || strings.Count(p.Ruleset, b.Gateway6.Masked().String()) != 3 {
		t.Fatal("boot fence depends on a live interface")
	}
	objects, debug := nativeLANKernelTestFixture(t, p)
	check := func() error {
		data, e := json.Marshal(map[string]any{"nftables": objects})
		if e != nil {
			t.Fatal(e)
		}
		return nativeLANRouteGuardVerifyKernel(p, append([]byte(debug), data...))
	}
	if err = check(); err != nil {
		t.Fatal(err)
	}
	objects = objects[:len(objects)-1]
	if check() == nil {
		t.Fatal("missing input rule accepted")
	}
}

func TestLANHostLoopbackOnlyAfterOwnerChecks(t *testing.T) {
	b := lanTestBoundary()
	p, err := b.compileGuard(false)
	if err != nil {
		t.Fatal(err)
	}
	_, input, ok := strings.Cut(p.Ruleset, "chain host_input {")
	if !ok {
		t.Fatal("no host input chain")
	}
	owner := strings.Index(input, "meta iifgroup 31415 jump from_owner_local")
	local := strings.Index(input, `meta iif 1 meta iifname "lo" accept`)
	fallback := strings.Index(input, "ip saddr 10.83.0.0/24 jump from_owner_local")
	if owner < 0 || local <= owner || fallback <= local {
		t.Fatal("host exception bypasses bridge identity or is unreachable")
	}
	objects, debug := nativeLANKernelTestFixture(t, p)
	raw, err := json.Marshal(map[string]any{"nftables": objects})
	if err != nil {
		t.Fatal(err)
	}
	bad := strings.Replace(debug, "[ cmp eq reg 1 0x00000001 ]", "[ cmp eq reg 1 0x00000002 ]", 1)
	if bad == debug || nativeLANRouteGuardVerifyKernel(p, append([]byte(bad), raw...)) == nil {
		t.Fatal("accepted non-loopback interface")
	}
	b.Uplinks[0].Index = 1
	if _, err = b.compileGuard(false); err == nil {
		t.Fatal("loopback was accepted as an exit")
	}
}

func TestLANGatewayEchoIsNotHostServiceAccess(t *testing.T) {
	b := lanTestBoundary()
	p, e := b.compileGuard(false)
	if e != nil {
		t.Fatal(e)
	}
	_, chain, _ := strings.Cut(p.Ruleset, "chain from_owner_local {")
	for _, clause := range []string{
		"ip saddr 10.83.0.0/24 ip daddr 10.83.0.1 icmp type echo-request accept",
		"ip6 saddr fd83::/64 ip6 daddr fd83::1 icmpv6 type echo-request accept",
		"ip6 saddr fe80::/10 ip6 daddr fe80::/10 icmpv6 type echo-request accept",
	} {
		if !strings.Contains(chain, clause) {
			t.Fatal(clause)
		}
	}
	for _, line := range strings.Split(chain, "\n") {
		if strings.Contains(line, "accept") && !strings.Contains(line, "dport 53 ") && !strings.Contains(line, "sport 68 udp dport 67") && !strings.Contains(line, "sport 546 udp dport 547") && !strings.Contains(line, "icmpv6 type { nd-router-solicit") && !strings.Contains(line, "type echo-request") {
			t.Fatal("unexpected Host allowance", line)
		}
	}
}
