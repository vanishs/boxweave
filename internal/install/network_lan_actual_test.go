package install

import (
	"context"
	"encoding/json"
	"os"
	"strings"
	"testing"
	"time"
)

// This opt-in witness is invoked only on the disposable nested lab by
// scripts/pr304_lan_actual.sh. Its inputs select the test case, never
// substitute data for the SDK or Linux observations.
func TestNativeLANActualTopology(t *testing.T) {
	mode := os.Getenv("BOXWEAVE_PR304_LAN_WITNESS")
	if mode == "" {
		t.Skip("requires dedicated actual Incus topology")
	}
	ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
	defer cancel()
	target := NativePrepareTarget{Project: "pr304-owner", Network: "pr304-own"}
	w, err := nativeLANWorkloadSnapshot(ctx, target)
	if mode == "identity" || mode == "overlap" || mode == "native-route" {
		want := map[string]string{"identity": "ambiguous expanded native instance identity", "overlap": "overlaps owner bridge", "native-route": "unmodeled bridge routed prefix"}[mode]
		if err == nil || !strings.Contains(err.Error(), want) {
			t.Fatalf("expected actual native refusal %q, got %v", want, err)
		}
		t.Logf("actual native refusal: %v", err)
		return
	}
	if err != nil {
		t.Fatal(err)
	}
	h, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		t.Fatal(err)
	}
	var uplinks []nativeLANLink
	for _, link := range h.Links {
		if link.Name == "eth0" {
			uplinks = append(uplinks, link)
		}
	}
	if len(uplinks) != 1 {
		t.Fatal("fixture external uplink identity missing")
	}
	r, err := nativeLANReconcile(target, w, h, uplinks)
	if mode == "extra-port" {
		if err == nil || !strings.Contains(err.Error(), "unverified live port") {
			t.Fatalf("expected extra port refusal, got %v", err)
		}
		t.Logf("actual extra port refusal: %v", err)
		return
	}
	if err != nil {
		t.Fatal(err)
	}
	if len(w.Own) != 2 || len(w.Foreign) != 2 || len(w.Networks) != 2 || len(w.NICs) != 3 || len(r.WorkloadPorts) != 2 {
		t.Fatalf("unexpected actual fixture: %+v %+v", w, r)
	}
	for _, nic := range w.NICs {
		if nic.UUID == "" || len(nic.Addresses) != 2 {
			t.Fatalf("missing native identity/static addresses: %+v", nic)
		}
		if nic.Active != (nic.Instance != "stopped") {
			t.Fatalf("unexpected actual lifecycle: %+v", nic)
		}
	}
	routes, err := nativeLANReviewRoutes(w, h, r)
	if err != nil {
		t.Fatal(err)
	}
	switch mode {
	case "guard-readback", "guard-tamper":
		plan, err := nativeLANRouteGuardCompile(target, w, h, uplinks)
		if err != nil {
			t.Fatal(err)
		}
		err = nativeLANRouteGuardKernelReadback(ctx, plan)
		if mode == "guard-tamper" {
			if err == nil {
				t.Fatal("tampered actual kernel policy accepted")
			}
			t.Logf("actual kernel tamper refused: %v", err)
			return
		}
		if err != nil {
			t.Fatal(err)
		}
		t.Logf("actual kernel readback matched %s", plan.DigestSHA256)
		return
	case "guard-export":
		plan, err := nativeLANRouteGuardCompile(target, w, h, uplinks)
		if err != nil {
			t.Fatal(err)
		}
		path := os.Getenv("BOXWEAVE_PR304_GUARD_EXPORT")
		if path == "" {
			t.Fatal("missing explicit guard export path")
		}
		f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if err != nil {
			t.Fatal(err)
		}
		_, err = f.WriteString(plan.Ruleset)
		closeErr := f.Close()
		if err != nil || closeErr != nil {
			t.Fatalf("guard export failed: %v %v", err, closeErr)
		}
		t.Logf("exported actual candidate table=%s digest=%s", plan.Table, plan.DigestSHA256)
	case "positive":
		seen := false
		for _, path := range routes.Paths {
			if path.Boundary == "REVIEWED_UPLINK" && path.Destination.Bits() == 0 {
				seen = true
			}
		}
		if !seen {
			t.Fatal("fixture has no reviewed default route")
		}
	case "unknown-route":
		seen := false
		for _, path := range routes.Paths {
			if path.Destination.String() == "198.18.44.0/24" && path.Boundary == "FENCED" {
				seen = true
			}
		}
		if !seen {
			t.Fatal("external unreviewed route not fenced")
		}
	default:
		t.Fatalf("unknown witness case %q", mode)
	}
	data, err := json.Marshal(struct {
		Workload nativeLANWorkloadInventory
		Topology nativeLANReconciled
		Routes   nativeLANRouteReview
	}{w, r, routes})
	if err != nil {
		t.Fatal(err)
	}
	t.Logf("actual observation: %s", data)
}
