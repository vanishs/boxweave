package install

import (
	"context"
	"errors"
	"os"
	"os/user"
	"reflect"
	"slices"
	"strings"
	"testing"
	"time"

	"github.com/lxc/incus/v7/shared/api"
)

// A counted real SDK writer. Only its acknowledgement is intercepted; the
// daemon itself handles the GET, operation inventory, If-Match and PUT.
type nativeProjectProbeWriter struct {
	forwardProjectPutClient
	puts int
	lose bool
}

func (w *nativeProjectProbeWriter) UpdateProject(name string, body api.ProjectPut, tag string) error {
	w.puts++
	if err := w.forwardProjectPutClient.UpdateProject(name, body, tag); err != nil {
		return err
	}
	if w.lose {
		w.lose = false
		return errors.New("test-only lost native acknowledgement")
	}
	return nil
}

// Run only on the already guarded disposable independent VM, between native
// bootstrap and the first controller install. Never mutate the managed Project
// or run this test against an installed controller.
func TestEvolutionBaselineProjectNativeProbe(t *testing.T) {
	if os.Getenv("BW_P7_PROJECT_NATIVE_PROBE") != "1" {
		t.Skip("independent disposable native VM only")
	}
	if os.Geteuid() != 0 || os.Getenv("GITHUB_ACTIONS") != "true" ||
		os.Getenv("RUNNER_ENVIRONMENT") != "github-hosted" ||
		os.Getenv("GITHUB_REPOSITORY") != "vanishs/boxweave" ||
		os.Getenv("GITHUB_EVENT_NAME") != "pull_request" ||
		!strings.HasPrefix(os.Getenv("GITHUB_WORKFLOW_REF"), "vanishs/boxweave/.github/workflows/v1-schema-evolution-installed.yml@") {
		t.Fatal("native Project probe requires guarded hosted VM")
	}
	for _, path := range []string{"/usr/local/bin/boxweave", "/etc/systemd/system/boxweave.service", nativePeerRootInstalledDB} {
		if _, err := os.Lstat(path); !os.IsNotExist(err) {
			t.Fatal("installed controller or unverified path", path)
		}
	}
	account, err := user.Lookup("boxweave")
	if err != nil {
		t.Fatal(err)
	}
	managed := "user-" + account.Uid
	// The SDK context must outlive the test body: testing.T.Context is
	// canceled before Cleanup callbacks run. Bound the independent probe
	// context and cancel it only after cleanup has finished.
	ctx, cancel := context.WithTimeout(context.Background(), 110*time.Second)
	t.Cleanup(cancel)
	c, err := prepareClient(ctx)
	if err != nil {
		t.Fatal(err)
	}
	managedBefore, managedTag, err := c.GetProject(managed)
	if err != nil || managedBefore == nil || managedTag == "" || managedBefore.Name != managed {
		t.Fatal("native bootstrap scope not verified", err)
	}
	bridge := managedBefore.Config["restricted.networks.access"]
	if !safePrereqName.MatchString(bridge) || !scopedProjectScopeMatches(managedBefore.Config, bridge) {
		t.Fatal("native bootstrap scope differs")
	}
	const name = "bw-p7-project-policy-probe"
	names, err := c.GetProjectNames()
	if err != nil || slices.Contains(names, name) {
		t.Fatal("probe Project not proven absent", err)
	}
	orig := probeProjectOriginal()
	orig.Config["restricted.networks.access"] = bridge
	pair := probeProjectPair()
	// Create an independent, empty native Project directly at A. The
	// managed Project remains untouched even if an assertion fails.
	if err := c.CreateProject(api.ProjectsPost{Name: name, ProjectPut: pair.source.prepare(orig)}); err != nil {
		t.Fatal("create isolated probe Project", err)
	}
	own := c.UseProject(name)
	t.Cleanup(func() {
		pr, tag, err := own.GetProject(name)
		if err != nil || pr == nil || tag == "" || pr.Name != name ||
			pr.Config["user.owner.keep"] != orig.Config["user.owner.keep"] ||
			!scopedProjectScopeMatches(pr.Config, bridge) {
			t.Error("probe identity lost; not deleting", err)
			return
		}
		instances, err := own.GetInstanceNames(api.InstanceTypeAny)
		if err != nil || len(instances) != 0 {
			t.Error("probe not proven empty; not deleting", err)
			return
		}
		if err := c.DeleteProject(name); err != nil {
			t.Error("remove isolated probe Project", err)
		}
		after, tag, err := c.GetProject(managed)
		if err != nil || after == nil || tag != managedTag || !reflect.DeepEqual(after, managedBefore) {
			t.Error("managed Project changed", err)
		}
	})
	// Incus can materialize feature defaults on creation. Freeze its real A
	// response, not a guessed set of defaults, and require the pair to
	// introduce only its explicit absent-only preference.
	a, tag, err := own.GetProject(name)
	if err != nil || a == nil || tag == "" || a.Name != name {
		t.Fatal("failed to observe real A", err)
	}
	observed := a.Writable()
	if _, present := observed.Config[probeProjectDefault]; present ||
		!reflect.DeepEqual(pair.source.prepare(observed), observed) ||
		observed.Description != orig.Description || observed.Config["user.owner.keep"] != orig.Config["user.owner.keep"] {
		t.Fatal("real A does not preserve the reviewed source")
	}
	source, target, seal, err := pair.endpoints(observed, bridge)
	if err != nil || seal == nil || len(seal.Changes) != 1 || seal.Changes[0].Key != probeProjectDefault {
		t.Fatal("native pair not exact", err)
	}
	w := &nativeProjectProbeWriter{forwardProjectPutClient: own, lose: true}
	apply := func(p forwardProjectPolicyPair, s *forwardProjectPolicySeal) error {
		return reconcileForwardProjectPut(w, name, func(current api.ProjectPut) (api.ProjectPut, bool, error) {
			return p.endpoint(observed, current, bridge, "either", s)
		}, diagnosticExecutableState)
	}
	assertEndpoint := func(want api.ProjectPut) {
		t.Helper()
		p, tag, err := own.GetProject(name)
		if err != nil || p == nil || tag == "" || p.Name != name ||
			!reflect.DeepEqual(p.Writable(), want) || !reflect.DeepEqual(p.UsedBy, a.UsedBy) {
			t.Fatal("real native Project endpoint differs", err)
		}
	}
	if err := apply(pair, seal); err == nil || w.puts != 1 {
		t.Fatal("expected lost acknowledgement after one PUT", err)
	}
	assertEndpoint(target)
	if err := apply(pair, seal); err != nil || w.puts != 1 {
		t.Fatal("real target resume dispatched a second PUT", err)
	}
	reverse := forwardProjectPolicyPair{"test-only-native-cache-default-reverse-v1", pair.target, pair.source}
	back, err := reverse.plan(observed, target, bridge)
	if err != nil || back == nil {
		t.Fatal("real reverse review", err)
	}
	w.lose = true
	if err := apply(reverse, back); err == nil || w.puts != 2 {
		t.Fatal("expected reverse lost acknowledgement after one PUT", err)
	}
	assertEndpoint(source)
	if err := apply(reverse, back); err != nil || w.puts != 2 {
		t.Fatal("real reverse resume dispatched a second PUT", err)
	}
}
