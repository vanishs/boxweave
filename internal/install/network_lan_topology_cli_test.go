package install

import (
	"strings"
	"testing"
)

func TestPR304R2P4ActivatePlanRefusesMissingExclusiveUplink(t *testing.T) {
	_, _, host, _ := nativeLANReconcileFixture(t)
	// eth0 in fixture has exclusive group; strip it to simulate missing marker.
	for i := range host.Links {
		if host.Links[i].Name == "eth0" {
			host.Links[i].Group = "default"
		}
	}
	plan, err := nativeLANTopologyActivatePlanFrom(host, strings.Repeat("a", 64),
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
	_, _, host, _ := nativeLANReconcileFixture(t)
	host.Links = append(host.Links, host.Links[1]) // duplicate eth0 name/index path
	host.Links[len(host.Links)-1].Index = 99
	plan, err := nativeLANTopologyActivatePlanFrom(host, strings.Repeat("a", 64),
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
	_, _, host, _ := nativeLANReconcileFixture(t)
	plan, err := nativeLANTopologyActivatePlanFrom(host, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("d", 32))
	if err != nil {
		t.Fatal(err)
	}
	if !plan.Ready || plan.PlanSHA256 == "" || len(plan.Blockers) != 0 {
		t.Fatalf("want ready plan: %+v", plan)
	}
	again, err := nativeLANTopologyActivatePlanFrom(host, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("d", 32))
	if err != nil || again.PlanSHA256 != plan.PlanSHA256 {
		t.Fatalf("plan digest unstable: %v %s %s", err, plan.PlanSHA256, again.PlanSHA256)
	}
}

func TestPR304R2P4ActivatePlanDigestBindsUplinkIdentity(t *testing.T) {
	_, _, host, _ := nativeLANReconcileFixture(t)
	a, err := nativeLANTopologyActivatePlanFrom(host, strings.Repeat("a", 64),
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
	b, err := nativeLANTopologyActivatePlanFrom(host2, strings.Repeat("a", 64),
		"user-1001", "incusbr-1001", "eth0", strings.Repeat("e", 32))
	if err != nil || !b.Ready {
		t.Fatalf("changed plan: %+v %v", b, err)
	}
	if a.PlanSHA256 == b.PlanSHA256 {
		t.Fatal("uplink MAC change must change plan digest")
	}
}
