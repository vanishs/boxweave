package install

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"reflect"
	"strings"
	"testing"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

// Private future policy example. The real new baseline is unchanged.
// Applying an absent-only image cache expiry is meaningful but does not
// grant extra privileges or require creating/deleting user resources.
const probeProjectDefault = "images.remote_cache_expiry"

func probeProjectPair() forwardProjectPolicyPair {
	a, b := freshSharesProjectPolicy(), freshSharesProjectPolicy()
	b.defaults[probeProjectDefault] = "15"
	return forwardProjectPolicyPair{"test-only-project-cache-default-v1", a, b}
}

func probeProjectOriginal() api.ProjectPut {
	return api.ProjectPut{Description: "native-owner-description", Config: api.ConfigMap{
		"restricted": "true", "features.networks": "false", "restricted.networks.access": "incusbr-1001",
		"backups.compression_algorithm": "gzip", "images.compression_algorithm": "none",
		"restricted.containers.interception": "block", "user.owner.keep": "untouched",
	}}
}

type policyRoundTripTransport func(*http.Request) (*http.Response, error)

func (f policyRoundTripTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestEvolutionBaselineProjectPolicyRoundTrip(t *testing.T) {
	pair := probeProjectPair()
	orig := probeProjectOriginal()
	source, target, seal, err := pair.endpoints(orig, "incusbr-1001")
	if err != nil || seal == nil || len(seal.Changes) != 1 ||
		seal.Changes[0] != (forwardProjectPolicyChange{Key: probeProjectDefault, To: "15", ToPresent: true}) ||
		!reflect.DeepEqual(source, freshSharesProject(orig)) {
		t.Fatal("unexpected explicit pair", seal, err)
	}
	if _, ok := freshSharesProject(orig).Config[probeProjectDefault]; ok {
		t.Fatal("test default leaked into production")
	}
	// The legacy production evolution validator does not register this
	// private future policy, even when the complete endpoint hashes match.
	fake := &ForwardProjectEvolution{SourceSHA: seal.SourceSHA, TargetSHA: seal.TargetSHA,
		Changes: []ProjectPolicySetting{{Key: probeProjectDefault, Expected: "15", Repairable: true}}}
	if fake.valid() {
		t.Fatal("test pair escaped into active production receipt")
	}
	receipt := testForwardReceipt()
	receipt.Review.ProjectEvolution = fake
	receipt.Review.Schema = forwardReviewSchemaFor(nil, true)
	receipt.Schema = forwardReceiptSchemaFor(nil, true)
	receipt.Review.ReviewSHA256 = forwardReviewDigest(receipt.Review)
	if validateForwardReceipt(receipt) == nil {
		t.Fatal("unregistered project policy receipt admitted")
	}
	for _, key := range []string{"backups.compression_algorithm", "images.compression_algorithm", "restricted.containers.interception", "user.owner.keep", "restricted.networks.access"} {
		if source.Config[key] != orig.Config[key] || target.Config[key] != orig.Config[key] {
			t.Fatal("owner value changed", key)
		}
	}
	for _, explicit := range []string{"", "27"} {
		before := probeProjectOriginal()
		before.Config[probeProjectDefault] = explicit
		a, b, none, e := pair.endpoints(before, "incusbr-1001")
		if e != nil || none != nil || !reflect.DeepEqual(a, b) || a.Config[probeProjectDefault] != explicit {
			t.Fatal("explicit default must remain a no-op", e)
		}
	}
	for _, required := range []string{"target", "bad-phase"} {
		if _, _, e := pair.endpoint(orig, source, "incusbr-1001", required, seal); e == nil {
			t.Fatal("unapproved phase accepted")
		}
	}
	if _, _, e := pair.endpoint(orig, target, "incusbr-1001", "source", seal); e == nil {
		t.Fatal("unapproved target accepted")
	}
	wrong := probeProjectOriginal()
	wrong.Config["restricted.networks.access"] = "foreign"
	if _, _, _, e := pair.endpoints(wrong, "incusbr-1001"); e == nil {
		t.Fatal("foreign scope admitted")
	}
	actual := api.Project{Name: "user-1001", ProjectPut: source, UsedBy: []string{"/1.0/instances/bw-box?project=user-1001", "/1.0/storage-pools/pool/volumes/custom/data?project=user-1001"}}
	tag, n := "\"etag-A\"", 0
	puts, applied := 0, 0
	missingTag, foreignName, busy, race, lost := false, false, false, false, false
	flipTagAfterReads := 0
	// Exercise the real Incus SDK's GET, operation inventory and PUT wire
	// requests without a daemon or mutation of any host resource. The
	// transport rejects every other method/resource. This fixture models
	// ETag CAS and lost acknowledgement; installed P7 must prove the daemon.
	respond := func(status int, metadata any, etag string) (*http.Response, error) {
		value := map[string]any{"type": "sync", "status": "Success", "status_code": 200, "metadata": metadata}
		if status != 200 {
			value = map[string]any{"type": "error", "error": "fixture conflict", "error_code": status}
		}
		raw, e := json.Marshal(value)
		if e != nil {
			return nil, e
		}
		h := make(http.Header)
		h.Set("Content-Type", "application/json")
		if etag != "" {
			h.Set("ETag", etag)
		}
		return &http.Response{StatusCode: status, Status: fmt.Sprintf("%d %s", status, http.StatusText(status)), Header: h, Body: io.NopCloser(strings.NewReader(string(raw)))}, nil
	}
	transport := policyRoundTripTransport(func(req *http.Request) (*http.Response, error) {
		if req.URL.Query().Get("project") != "user-1001" {
			t.Errorf("wrong SDK project %s", req.URL)
			return nil, errors.New("wrong project")
		}
		switch req.Method + " " + req.URL.Path {
		case "GET /1.0/projects/user-1001":
			if flipTagAfterReads > 0 {
				flipTagAfterReads--
				if flipTagAfterReads == 0 {
					tag = "\"changed-readback-etag\""
				}
			}
			p := actual
			etag := tag
			if missingTag {
				etag = ""
			}
			if foreignName {
				p.Name = "foreign"
			}
			return respond(200, p, etag)
		case "GET /1.0/operations":
			if req.URL.Query().Get("recursion") != "1" {
				t.Error("operation inventory not recursive")
			}
			if race {
				tag = "\"concurrent-etag\""
				race = false
			}
			ops := map[string][]api.Operation{}
			if busy {
				ops["running"] = []api.Operation{{ID: "busy", StatusCode: api.Running}}
			}
			return respond(200, ops, "")
		case "PUT /1.0/projects/user-1001":
			puts++
			if req.Header.Get("If-Match") != tag {
				return respond(412, nil, "")
			}
			var p api.ProjectPut
			if e := json.NewDecoder(req.Body).Decode(&p); e != nil {
				return nil, e
			}
			if !reflect.DeepEqual(p, source) && !reflect.DeepEqual(p, target) {
				t.Error("unreviewed wire body")
				return respond(400, nil, "")
			}
			actual.ProjectPut = p
			applied++
			n++
			tag = fmt.Sprintf("\"etag-%d\"", n)
			if lost {
				lost = false
				return nil, errors.New("fixture lost acknowledgement")
			}
			return respond(200, nil, "")
		default:
			t.Errorf("unexpected native effect %s %s", req.Method, req.URL)
			return nil, errors.New("unexpected native request")
		}
	})
	ctx := t.Context()
	sdk, e := incus.ConnectIncusHTTPWithContext(ctx, &incus.ConnectionArgs{SkipGetServer: true}, &http.Client{Transport: transport})
	if e != nil {
		t.Fatal(e)
	}
	own := sdk.UseProject("user-1001")
	apply := func(p forwardProjectPolicyPair, s *forwardProjectPolicySeal) error {
		return reconcileForwardProjectPut(own, "user-1001", func(current api.ProjectPut) (api.ProjectPut, bool, error) {
			return p.endpoint(orig, current, "incusbr-1001", "either", s)
		}, func(string, uint32) string { return "PRESENT" })
	}
	planned, e := pair.plan(orig, actual.Writable(), "incusbr-1001")
	if e != nil || !reflect.DeepEqual(planned, seal) {
		t.Fatal("source review", e)
	}
	forged := *seal
	forged.Changes = append([]forwardProjectPolicyChange(nil), seal.Changes...)
	forged.Changes[0].ToPresent = false
	if e := apply(pair, &forged); e == nil || puts != 0 {
		t.Fatal("forged seal dispatched", e)
	}
	missingTag = true
	if e := apply(pair, seal); e == nil || puts != 0 {
		t.Fatal("missing ETag dispatched", e)
	}
	missingTag = false
	foreignName = true
	if e := apply(pair, seal); e == nil || puts != 0 {
		t.Fatal("foreign project dispatched", e)
	}
	foreignName = false
	busy = true
	if e := apply(pair, seal); e == nil || puts != 0 {
		t.Fatal("busy Project dispatched", e)
	}
	busy = false
	race = true
	if e := apply(pair, seal); e == nil || !strings.Contains(e.Error(), "412") || puts != 1 || applied != 0 || !reflect.DeepEqual(actual.Writable(), source) {
		t.Fatal("stale ETag was not refused", e, puts, applied)
	}
	// Lost acknowledgement after the effect: exact target readback is a
	// retry proof, not a second PUT or a restoration of the old config.
	lost = true
	if e := apply(pair, seal); e == nil || puts != 2 || applied != 1 || !reflect.DeepEqual(actual.Writable(), target) {
		t.Fatal("lost ack not modelled", e, puts, applied)
	}
	if e := apply(pair, seal); e != nil || puts != 2 || applied != 1 {
		t.Fatal("target replayed", e, puts, applied)
	}

	flipTagAfterReads = 3
	if e := apply(pair, seal); e == nil || puts != 2 {
		t.Fatal("unstable readback accepted", e)
	}
	if e := apply(pair, seal); e != nil || puts != 2 {
		t.Fatal("stable repeat failed", e)
	}

	reverse := forwardProjectPolicyPair{"test-only-project-cache-default-reverse-v1", pair.target, pair.source}
	back, e := reverse.plan(orig, actual.Writable(), "incusbr-1001")
	if e != nil || back == nil || len(back.Changes) != 1 || back.Changes[0] != (forwardProjectPolicyChange{Key: probeProjectDefault, From: "15", FromPresent: true}) {
		t.Fatal("reverse is not the exact absent-only removal", back, e)
	}
	// An operator-modified B endpoint is unrepresentable as this sealed
	// original, and must not be erased to manufacture the A witness.
	drift := pair.target.prepare(orig)
	drift.Config[probeProjectDefault] = "99"
	actual.ProjectPut = drift
	if e := apply(reverse, back); e == nil || puts != 2 {
		t.Fatal("changed default erased", e)
	}
	drift = pair.target.prepare(orig)
	drift.Config["user.unreviewed"] = "foreign"
	actual.ProjectPut = drift
	if e := apply(reverse, back); e == nil || puts != 2 {
		t.Fatal("unreviewed drift adopted", e)
	}
	actual.ProjectPut = target
	if e := apply(reverse, back); e != nil || puts != 3 || applied != 2 || !reflect.DeepEqual(actual.Writable(), source) {
		t.Fatal("reverse failed", e, puts, applied)
	}
	if _, ok := actual.Config[probeProjectDefault]; ok {
		t.Fatal("B-owned introduced preference retained by mistake")
	}
	if e := apply(reverse, back); e != nil || puts != 3 {
		t.Fatal("reverse replay dispatched", e)
	}
}

func TestEvolutionBaselineProjectProjectionPreservesOtherNativeFacts(t *testing.T) {
	hashObservation := func(o forwardNativeObservation) string {
		raw, e := json.Marshal(o)
		if e != nil {
			t.Fatal(e)
		}
		return diagnosticHash(raw)
	}
	pair := probeProjectPair()
	orig := probeProjectOriginal()
	a, b, _, e := pair.endpoints(orig, "incusbr-1001")
	if e != nil {
		t.Fatal(e)
	}
	// Uses the actual observation shape/projection from the installed
	// coordinator, not a separate projector that blindly masks drift.
	witness := func(p api.ProjectPut, tag string) forwardNativeObservation {
		inst := api.Instance{Name: "bw-box", Project: "user-1001", Status: "Running"}
		inst.Config = api.ConfigMap{"volatile.uuid": "10000000-0000-4000-8000-000000000301", "user.boxweave.create_operation": "sealed"}
		inst.Devices = api.DevicesMap{
			"root":   {"type": "disk", "pool": "pool", "path": "/"},
			"custom": {"type": "disk", "pool": "pool", "source": "data", "path": "/data"},
			"proxy":  {"type": "proxy", "listen": "unix:/safe", "connect": "unix:@guest"},
		}
		inst.ExpandedDevices = inst.Devices
		pf := &api.Profile{Name: "default"}
		pf.Devices = api.DevicesMap{"root": {"type": "disk", "pool": "pool", "path": "/"}, "eth0": {"type": "nic", "network": "incusbr-1001", "security.acls": "bw-acl"}}
		nw := &api.Network{Name: "incusbr-1001", Type: "bridge", Managed: true, Status: "Created"}
		nw.Config = api.ConfigMap{"ipv4.address": "10.1.0.1/24"}
		acl := api.NetworkACL{NetworkACLPost: api.NetworkACLPost{Name: "bw-acl"}, UsedBy: []string{"/1.0/instances/bw-box?project=user-1001"}}
		return forwardNativeObservation{Instances: []api.Instance{inst}, Projects: []string{"default", "user-1001", "foreign"}, Project: &api.Project{Name: "user-1001", ProjectPut: p, UsedBy: []string{"/1.0/storage-pools/pool/volumes/custom/data?project=user-1001", "/1.0/instances/bw-box?project=user-1001"}},
			Profile: pf, Bridge: nw, ACLs: map[string]api.NetworkACL{"bw-acl": acl}, PT: tag, FT: "profile-etag", Ops: []string{}}
	}
	old, newer := witness(a, "a-tag"), witness(b, "b-tag")
	projected, e := old.projectEndpoint(a, b)
	if e != nil || old.Project.Config[probeProjectDefault] != "" || old.PT != "a-tag" {
		t.Fatal("source observation mutated or refused", e)
	}
	normalized, e := newer.projectEndpoint(b, b)
	if e != nil || hashObservation(projected) != hashObservation(normalized) {
		t.Fatal("exact forward projection drift", e)
	}
	// Changing any other resource fact must change the hash; include
	// attached Volume reference, proxy Forward, UUID, ACL, bridge/profile
	// and Project UsedBy. Live native volume inventory remains P7.
	for _, mutate := range []func(*forwardNativeObservation){
		func(o *forwardNativeObservation) { o.Instances[0].Config["volatile.uuid"] = "foreign-uuid" },
		func(o *forwardNativeObservation) { o.Instances[0].Devices["custom"]["source"] = "other-volume" },
		func(o *forwardNativeObservation) { o.Instances[0].Devices["proxy"]["connect"] = "unix:@other" },
		func(o *forwardNativeObservation) { o.Instances[0].Status = "Stopped" },
		func(o *forwardNativeObservation) { o.Profile.Devices["eth0"]["security.acls"] = "foreign-acl" },
		func(o *forwardNativeObservation) { o.Bridge.Config["ipv4.address"] = "10.2.0.1/24" },
		func(o *forwardNativeObservation) {
			acl := o.ACLs["bw-acl"]
			acl.UsedBy = append(acl.UsedBy, "foreign")
			o.ACLs["bw-acl"] = acl
		},
		func(o *forwardNativeObservation) {
			o.Project.UsedBy = append(o.Project.UsedBy, "/1.0/storage-pools/pool/volumes/custom/new")
		},
		func(o *forwardNativeObservation) { o.Projects = append(o.Projects, "extra-project") },
		func(o *forwardNativeObservation) { o.FT = "different-profile-tag" },
	} {
		bad := witness(b, "b-tag")
		mutate(&bad)
		got, e := bad.projectEndpoint(b, b)
		if e != nil || hashObservation(got) == hashObservation(normalized) {
			t.Fatal("unrelated native difference masked", e)
		}
	}
	wrong := pair.target.prepare(orig)
	wrong.Config["user.owner.keep"] = "different"
	if _, e := witness(wrong, "tag").projectEndpoint(b, b); e == nil {
		t.Fatal("unverified actual endpoint projected")
	}
	// Independently seal the live B resource inventory after compatible
	// resources have been created there; do not restore A's old inventory
	// when reversing the Project policy.
	bLive := witness(b, "b-tag")
	extra := api.Instance{Name: "created-on-b", Project: "user-1001", Status: "Stopped"}
	extra.Config = api.ConfigMap{"volatile.uuid": "10000000-0000-4000-8000-000000000304"}
	bLive.Instances = append(bLive.Instances, extra)
	bLive.Project.UsedBy = append(bLive.Project.UsedBy, "/1.0/instances/created-on-b?project=user-1001")
	rev, e := bLive.projectEndpoint(b, a)
	if e != nil {
		t.Fatal(e)
	}
	after := witness(a, "a-new-tag")
	after.Instances = append(after.Instances, extra)
	after.Project.UsedBy = append(after.Project.UsedBy, "/1.0/instances/created-on-b?project=user-1001")
	revAfter, e := after.projectEndpoint(a, a)
	if e != nil || hashObservation(rev) != hashObservation(revAfter) {
		t.Fatal("reverse projection lost B-created resource", e)
	}
}
