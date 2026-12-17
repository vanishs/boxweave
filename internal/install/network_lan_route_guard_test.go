package install

import (
	"context"
	"os"
	"reflect"
	"strings"
	"testing"
)

func TestNativeLANRouteGuardCandidate(t *testing.T) {
	target, _, _, _ := nativeLANReconcileFixture(t)
	w, h, top := nativeLANRouteFixture(t)
	got, err := nativeLANRouteGuardCompile(target, w, h, top.Uplinks)
	if err != nil {
		t.Fatal(err)
	}
	if len(got.DigestSHA256) != 64 || !strings.HasPrefix(got.Table, "bw_lan_") {
		t.Fatalf("missing guard identity: %+v", got)
	}
	for _, expected := range []string{
		"hook forward priority -150; policy accept",
		"meta iif 5 jump from_owner",
		"meta iifname \"incusbr-1001\" jump from_owner",
		"meta oif 5 jump to_owner",
		"meta iif != 5 counter drop",
		"meta iifname != \"incusbr-1001\" counter drop",
		"ct status dnat counter drop",
		"11.22.33.0/24", "2001:4860:1::/64",
		"meta oif 2 meta oifname \"eth0\" meta oifgroup 31416 ct direction original ct state { new, established } accept",
		"meta iif 2 meta iifname \"eth0\" meta iifgroup 31416 ct direction reply ct state established accept",
		"hook input priority -150; policy accept",
		"ip saddr 10.83.0.0/24 ip daddr 10.83.0.1 tcp dport 53 accept",
		"ip6 hoplimit 255 icmpv6 type { nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert } accept",
	} {
		if !strings.Contains(got.Ruleset, expected) {
			t.Errorf("missing guard assertion %q", expected)
		}
	}
	from := strings.Split(strings.Split(got.Ruleset, " chain from_owner {")[1], " chain to_owner {")[0]
	if strings.Index(from, "ct status dnat counter drop") > strings.Index(from, "ct direction original") ||
		strings.Index(from, "11.22.33.0/24") > strings.Index(from, "ct direction original") {
		t.Fatal("egress authorization precedes required denials")
	}
	for _, forbidden := range []string{"ct state established accept", "meta oifname \"foreign\" ct", "meta oifname \"lo\" ct", "192.168.0.0/16"} {
		if forbidden == "ct state established accept" {
			// The only established accepts must include explicit direction
			// and an independently reviewed ingress boundary.
			for _, line := range strings.Split(got.Ruleset, "\n") {
				if strings.Contains(line, forbidden) && !strings.Contains(line, "ct direction reply") {
					t.Errorf("broad established accept %s", line)
				}
			}
		} else if strings.Contains(got.Ruleset, forbidden) {
			t.Errorf("unexpected guard rule %q", forbidden)
		}
	}
	again, err := nativeLANRouteGuardCompile(target, w, h, top.Uplinks)
	if err != nil || !reflect.DeepEqual(got, again) {
		t.Fatal("guard is not deterministic")
	}
	closed, err := nativeLANRouteGuardCompile(target, w, h, nil)
	if err != nil || strings.Contains(closed.Ruleset, "ct direction original") || closed.DigestSHA256 == got.DigestSHA256 {
		t.Fatalf("unreviewed uplink did not stay fenced: %+v %v", closed, err)
	}
}

// A synthetic namespace fixture supplies actual kernel link indices and
// routes while the native Project side remains a test inventory. This
// is not an installed Incus or BoxWeave migration acceptance.
func TestNativeLANRouteGuardRefusesBridgeNetfilter(t *testing.T) {
	for _, name := range []string{"unknown global", "enabled global", "enabled bridge", "missing bridge"} {
		t.Run(name, func(t *testing.T) {
			target, _, _, _ := nativeLANReconcileFixture(t)
			w, h, top := nativeLANRouteFixture(t)
			one := 1
			switch name {
			case "unknown global":
				h.BridgeNetfilter = ""
			case "enabled global":
				h.BridgeNetfilter = "enabled"
			case "enabled bridge":
				h.Links[4].LinkInfo.Data.NFCallIPv4 = &one
			case "missing bridge":
				h.Links[4].LinkInfo.Data.NFCallIPv6 = nil
			}
			if _, err := nativeLANRouteGuardCompile(target, w, h, top.Uplinks); err == nil {
				t.Fatal("unsafe bridge-netfilter admitted")
			}
		})
	}
}

func TestNativeLANRouteGuardRefusesGroupDrift(t *testing.T) {
	for _, name := range []string{"zero", "collision", "symbolic", "changed uplink"} {
		t.Run(name, func(t *testing.T) {
			target, _, _, _ := nativeLANReconcileFixture(t)
			w, h, top := nativeLANRouteFixture(t)
			switch name {
			case "zero":
				h.Links[4].Group = "default"
			case "collision":
				h.Links[2].Group = "31415"
			case "symbolic":
				h.Links[2].Group = "unreviewed"
			case "changed uplink":
				h.Links[1].Group = "31417"
			}
			if _, err := nativeLANRouteGuardCompile(target, w, h, top.Uplinks); err == nil {
				t.Fatal("unverified group admitted")
			}
		})
	}
}

func TestNativeLANRouteGuardExportNamespace(t *testing.T) {
	path := os.Getenv("BOXWEAVE_TEST_LAN_NAMESPACE_PLAN")
	if path == "" {
		t.Skip("explicit dedicated namespace fixture required")
	}
	target, w, _, _ := nativeLANReconcileFixture(t)
	h, err := nativeLANHostSnapshot(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	var reviewed []nativeLANLink
	for _, link := range h.Links {
		if link.Name == "eth0" {
			reviewed = append(reviewed, link)
		}
	}
	if len(reviewed) != 1 {
		t.Fatal("fixture uplink absent")
	}
	plan, err := nativeLANRouteGuardCompile(target, w, h, reviewed)
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(path, []byte(plan.Ruleset), 0600); err != nil {
		t.Fatal(err)
	}
	t.Logf("candidate table=%s digest=%s", plan.Table, plan.DigestSHA256)
}
