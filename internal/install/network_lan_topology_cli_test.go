package install

import (
	"net/netip"
	"strings"
	"testing"
)

func pr304ActivateEmptyWork(t *testing.T) (nativeLANHostInventory, nativeLANWorkloadInventory) {
	t.Helper()
	_, work, host, _ := nativeLANReconcileFixture(t)
	// Activate is empty-install only: strip owned NICs and their live bridge
	// ports so reconcile matches an empty owned Project.
	empty := work
	empty.NICs = nil
	dropPorts := map[string]bool{}
	for _, nic := range work.NICs {
		if nic.Project == "user-1001" && nic.Network == "incusbr-1001" {
			if nic.HostPort != "" {
				dropPorts[nic.HostPort] = true
			}
			continue
		}
		empty.NICs = append(empty.NICs, nic)
	}
	host.Links = append([]nativeLANLink(nil), host.Links...)
	kept := host.Links[:0]
	for _, link := range host.Links {
		if dropPorts[link.Name] {
			continue
		}
		kept = append(kept, link)
	}
	host.Links = kept
	return host, empty
}

func TestPR304R2P4ActivatePlanRefusesMissingExclusiveUplink(t *testing.T) {
	host, work := pr304ActivateEmptyWork(t)
	// eth0 in fixture has exclusive group; strip it to simulate missing marker.
	for i := range host.Links {
		if host.Links[i].Name == "eth0" {
			host.Links[i].Group = "default"
		}
	}
	plan, err := nativeLANTopologyActivatePlanFrom(host, work, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("b", 32))
	if err != nil {
		t.Fatal(err)
	}
	if plan.Ready || len(plan.Blockers) == 0 || plan.PlanSHA256 == "" {
		t.Fatalf("want not-ready plan with blockers: %+v", plan)
	}
	joined := strings.Join(plan.Blockers, " ")
	if !strings.Contains(joined, "exclusive group") {
		t.Fatalf("want exclusive-group blocker, got %q", joined)
	}
}

func TestPR304R2P4ActivatePlanRefusesAmbiguousUplink(t *testing.T) {
	host, work := pr304ActivateEmptyWork(t)
	host.Links = append(host.Links, host.Links[1]) // duplicate eth0 name/index path
	host.Links[len(host.Links)-1].Index = 99
	plan, err := nativeLANTopologyActivatePlanFrom(host, work, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("c", 32))
	if err != nil {
		t.Fatal(err)
	}
	if plan.Ready {
		t.Fatal("ambiguous uplink must not be ready")
	}
	if !strings.Contains(strings.Join(plan.Blockers, " "), "ambiguous") {
		t.Fatalf("want ambiguous blocker: %+v", plan.Blockers)
	}
}

func TestPR304R2P4ActivatePlanReadyWithExclusiveMarkers(t *testing.T) {
	host, work := pr304ActivateEmptyWork(t)
	plan, err := nativeLANTopologyActivatePlanFrom(host, work, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("d", 32))
	if err != nil {
		t.Fatal(err)
	}
	if !plan.Ready || plan.PlanSHA256 == "" || len(plan.Blockers) != 0 {
		t.Fatalf("want ready plan: %+v", plan)
	}
	if plan.InventoryDigest == "" || plan.InventoryDigest == strings.Repeat("0", 64) {
		t.Fatal("activate plan must bind a real inventory digest")
	}
	again, err := nativeLANTopologyActivatePlanFrom(host, work, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("d", 32))
	if err != nil || again.PlanSHA256 != plan.PlanSHA256 {
		t.Fatalf("plan digest unstable: %v %s %s", err, plan.PlanSHA256, again.PlanSHA256)
	}
}

func TestPR304R2P4ActivatePlanDigestBindsUplinkIdentity(t *testing.T) {
	host, work := pr304ActivateEmptyWork(t)
	a, err := nativeLANTopologyActivatePlanFrom(host, work, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("e", 32))
	if err != nil || !a.Ready {
		t.Fatalf("base plan: %+v %v", a, err)
	}
	host2 := host
	host2.Links = append([]nativeLANLink{}, host.Links...)
	for i := range host2.Links {
		if host2.Links[i].Name == "eth0" {
			host2.Links[i].Address = "02:ff:ff:ff:ff:ff"
		}
	}
	b, err := nativeLANTopologyActivatePlanFrom(host2, work, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("e", 32))
	if err != nil || !b.Ready {
		t.Fatalf("changed plan: %+v %v", b, err)
	}
	if a.PlanSHA256 == b.PlanSHA256 {
		t.Fatal("uplink MAC change must change plan digest")
	}
}

func TestPR304R2P4ActivatePlanRefusesOwnedBoxes(t *testing.T) {
	_, work, host, _ := nativeLANReconcileFixture(t)
	plan, err := nativeLANTopologyActivatePlanFrom(host, work, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("f", 32))
	if err != nil {
		t.Fatal(err)
	}
	if plan.Ready {
		t.Fatal("owned Boxes must refuse activate and guide migrate")
	}
	joined := strings.Join(plan.Blockers, " ")
	if !strings.Contains(joined, "migrate") {
		t.Fatalf("want migrate guidance: %q", joined)
	}
}

func TestPR304R2P4ActivatePlanInventoryChurnChangesDigest(t *testing.T) {
	host, work := pr304ActivateEmptyWork(t)
	a, err := nativeLANTopologyActivatePlanFrom(host, work, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("1", 32))
	if err != nil || !a.Ready {
		t.Fatalf("base: %+v %v", a, err)
	}
	work2 := work
	work2.Foreign = append([]netip.Prefix{}, work.Foreign...)
	if len(work2.Foreign) == 0 {
		t.Fatal("fixture missing foreign prefixes")
	}
	work2.Foreign = append([]netip.Prefix{}, work.Foreign...)
	p := work2.Foreign[0]
	work2.Foreign[0] = netip.PrefixFrom(p.Addr().Next(), p.Bits())
	b, err := nativeLANTopologyActivatePlanFrom(host, work2, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("1", 32))
	if err != nil {
		t.Fatal(err)
	}
	if b.Ready && (a.InventoryDigest == b.InventoryDigest || a.PlanSHA256 == b.PlanSHA256) {
		t.Fatal("inventory churn must change activate plan digest when still Ready")
	}
	if !b.Ready && len(b.Blockers) == 0 {
		t.Fatal("not-ready inventory churn must report blockers")
	}
}
