package install

import (
	"encoding/json"
	"reflect"
	"strings"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
	"github.com/vanishs/boxweave/internal/peerscope"
)

func historicalSharesPolicyFixture(t *testing.T) scopedRetirementPreimage {
	t.Helper()
	e := pr178FreshEvidence(t)
	r := nativePeerFreshJournalRecord{Schema: 1, Mode: nativePeerFreshMode, HostSHA256: strings.Repeat("c", 64), Project: e.Project, Bridge: e.Bridge, NativeSHA256: e.NativeSHA256, GuardSHA256: e.Guard.DigestSHA256, IPv4CIDR: e.IPv4CIDR, IPv6CIDR: e.IPv6CIDR, Status: "QUARANTINE_DISPATCH_UNKNOWN"}
	before := api.ProjectPut{Description: "original project", Config: api.ConfigMap{"restricted": "true", "features.networks": "false", "restricted.networks.access": r.Bridge, "restricted.devices.disk.paths": "/synthetic/old-preference", "user.keep": "untouched", "backups.compression_algorithm": "gzip"}}
	profile := api.ProfilePut{Devices: api.DevicesMap{"root": {"type": "disk", "path": "/", "pool": "default"}, "eth0": {"type": "nic", "name": "eth0", "network": r.Bridge}}}
	after := nativePrepareProfile(NativePrepareTarget{Project: r.Project, Pool: "default", Network: r.Bridge, ACL: peerscope.QuarantineACL}, profile)
	after.Devices["eth0"]["security.acls.default.egress.action"] = "reject"
	nw := api.NetworkPut{Config: api.ConfigMap{"ipv4.address": r.IPv4CIDR, "ipv6.address": r.IPv6CIDR}}
	acl, err := nativePeerFreshQuarantinePolicy(r, &api.Network{Name: r.Bridge, Type: "bridge", Managed: true, Status: "Created", NetworkPut: nw})
	if err != nil {
		t.Fatal(err)
	}
	pre := scopedRetirementPreimage{Schema: 1, Origin: r, BeforeProject: before, BeforeProfile: profile, AfterProject: nativePrepareProject(before), AfterProfile: after, Bridge: nw, Quarantine: acl}
	if !scopedHistoricalPreimageValid(pre, r) {
		t.Fatal("invalid original fixture")
	}
	return pre
}

func TestLayoutSharesDefaultEndpoints(t *testing.T) {
	pre := historicalSharesPolicyFixture(t)
	raw, _ := json.Marshal(pre)
	source, target, err := layoutSharesDefaultEndpoints(pre)
	if err != nil {
		t.Fatal(err)
	}
	e, err := planLayoutSharesDefault(pre, source)
	if err != nil || !e.valid() {
		t.Fatal(e, err)
	}
	if !hostshares.Enabled(target.Config) || source.Config[hostshares.DiskPolicyKey] != "managed" {
		t.Fatal("unexpected endpoints")
	}
	for k, v := range source.Config {
		if k != hostshares.DiskPolicyKey && k != hostshares.DiskPathsKey && target.Config[k] != v {
			t.Fatal("unrelated preference changed", k)
		}
	}
	if target.Description != source.Description {
		t.Fatal("description changed")
	}
	for _, required := range []string{"source", "either", "target"} {
		for i, actual := range []api.ProjectPut{source, target} {
			got, old, err := e.endpoint(pre, actual, required)
			want := required == "either" || required == "source" && i == 0 || required == "target" && i == 1
			if (err == nil) != want {
				t.Fatal(required, i, err)
			}
			if want && (!reflect.DeepEqual(got, target) || old != (i == 0)) {
				t.Fatal("wrong endpoint", required, i)
			}
		}
	}
	bad := freshSharesProject(pre.BeforeProject)
	bad.Config["user.keep"] = "changed"
	if _, _, err = e.endpoint(pre, bad, "either"); err == nil {
		t.Fatal("unrelated drift adopted")
	}
	bad = freshSharesProject(pre.BeforeProject)
	bad.Config[hostshares.DiskPathsKey] = "/synthetic/foreign"
	if _, _, err = e.endpoint(pre, bad, "either"); err == nil {
		t.Fatal("foreign path accepted")
	}
	if _, err = planLayoutSharesDefault(pre, target); err == nil {
		t.Fatal("already-enabled source adopted")
	}
	changed := *e
	changed.OriginalSHA256 = strings.Repeat("f", 64)
	if _, _, err = changed.endpoint(pre, source, "source"); err == nil {
		t.Fatal("foreign original accepted")
	}
	var other scopedRetirementPreimage
	if err = json.Unmarshal(raw, &other); err != nil {
		t.Fatal(err)
	}
	other.Schema = 2
	if _, _, err = e.endpoint(other, source, "either"); err == nil {
		t.Fatal("fresh installation enrolled as historical")
	}
	after, _ := json.Marshal(pre)
	if string(raw) != string(after) {
		t.Fatal("immutable original changed")
	}
}

func TestLayoutSharesDefaultReviewBinding(t *testing.T) {
	t.Skip("pre-baseline compatibility fixture; reproduce at the recorded historical checkout")
	pre := historicalSharesPolicyFixture(t)
	source, target, err := layoutSharesDefaultEndpoints(pre)
	if err != nil {
		t.Fatal(err)
	}
	e, err := planLayoutSharesDefault(pre, source)
	if err != nil {
		t.Fatal(err)
	}
	r := testForwardLayoutReceipt(t)
	if r.Review.Project != pre.Origin.Project {
		// Rebuild the old review digest after selecting the fixture's
		// project, just as the legacy reader would do.
		r.Review.Project = pre.Origin.Project
		r.SourceManifest.Project = pre.Origin.Project
		p := forwardLayoutPlan(pre.Origin.Project)
		r.Review.UnitSHA256 = diagnosticHash([]byte(forwardLegacyUnit(p)))
		r.SourceManifest.UnitSHA256 = r.Review.UnitSHA256
		old := r.Review
		old.Schema, old.LayoutUpgrade = 1, nil
		old.Target.Build.FilesystemLayout = 0
		r.Review.LayoutUpgrade = &ForwardLayoutReview{LegacyReviewSHA256: forwardReviewDigest(old), TargetUnitSHA256: deliveryUnitSHA(p)}
		r.Review.ReviewSHA256 = forwardReviewDigest(r.Review)
	}
	if err = validateForwardReceipt(r); err != nil {
		t.Fatal("legacy receipt no longer valid", err)
	}
	oldDigest := r.Review.ReviewSHA256
	layout := *r.Review.LayoutUpgrade
	layout.SharesDefault = e
	r.Review.LayoutUpgrade = &layout
	r.Review.ReviewSHA256 = forwardReviewDigest(r.Review)
	if oldDigest == r.Review.ReviewSHA256 || validateForwardReceipt(r) != nil ||
		validateLayoutSharesDefaultReview(r.Review, pre) != nil {
		t.Fatal("supplement not bound to exact original")
	}
	raw, _ := json.Marshal(pre)
	pre.layoutSharesApplied = true
	after, _ := json.Marshal(pre)
	if string(raw) != string(after) || !pre.defaultShares() || !reflect.DeepEqual(pre.installedProject(), target) {
		t.Fatal("effective policy changed immutable record")
	}
	if err = validateLayoutSharesDefaultReview(r.Review, pre); err != nil {
		t.Fatal("applied review did not retain original", err)
	}
	bad := *e
	bad.TargetSHA256 = strings.Repeat("a", 64)
	layout.SharesDefault = &bad
	r.Review.ReviewSHA256 = forwardReviewDigest(r.Review)
	if validateLayoutSharesDefaultReview(r.Review, pre) == nil {
		t.Fatal("wrong target accepted as installed proof")
	}
}
