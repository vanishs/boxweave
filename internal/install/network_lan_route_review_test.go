package install

import (
	"encoding/json"
	"reflect"
	"slices"
	"testing"
)

func nativeLANRouteFixture(t *testing.T) (nativeLANWorkloadInventory, nativeLANHostInventory, nativeLANReconciled) {
	t.Helper()
	target, w, h, u := nativeLANReconcileFixture(t)
	h.Nexthops = []json.RawMessage{}
	h.Routes6 = []json.RawMessage{json.RawMessage(`{"dst":"default","dev":"eth0","gateway":"fe80::1","protocol":"ra","expires":123,"metric":100}`), json.RawMessage(`{"dst":"fd83::/64","dev":"incusbr-1001","protocol":"kernel"}`)}
	h.Rules4 = append(h.Rules4, json.RawMessage(`{"priority":100,"iif":"incusbr-1001","fwmark":"0x1","table":100}`))
	h.Routes4 = append(h.Routes4, json.RawMessage(`{"dst":"192.168.9.0/24","table":100,"nexthops":[{"dev":"eth0","gateway":"192.168.9.1","weight":1},{"dev":"lo","weight":1}]}`))
	top, err := nativeLANReconcile(target, w, h, u)
	if err != nil {
		t.Fatal(err)
	}
	return w, h, top
}

func TestNativeLANRouteReview(t *testing.T) {
	w, h, top := nativeLANRouteFixture(t)
	got, err := nativeLANReviewRoutes(w, h, top)
	if err != nil {
		t.Fatal(err)
	}
	if got.PolicyRules != 3 || len(got.Paths) != 7 || !slices.ContainsFunc(got.Paths, func(p nativeLANRoutePath) bool { return p.Table == "100" && p.Boundary == "FENCED" }) ||
		!slices.ContainsFunc(got.Paths, func(p nativeLANRoutePath) bool { return p.Table == "100" && p.Boundary == "REVIEWED_UPLINK" }) {
		t.Fatalf("missing policy routing/multipath boundaries: %+v", got)
	}
	top.Uplinks = nil
	got, err = nativeLANReviewRoutes(w, h, top)
	if err != nil || slices.ContainsFunc(got.Paths, func(p nativeLANRoutePath) bool { return p.Boundary == "REVIEWED_UPLINK" }) {
		t.Fatalf("unreviewed default route granted: %+v %v", got, err)
	}
}
func TestNativeLANRouteReviewRefusesUnknown(t *testing.T) {
	for _, tc := range []struct{ name, route string }{
		{"route encapsulation", `{"dst":"default","dev":"eth0","encap":{"type":"seg6"}}`},
		{"named nexthop", `{"dst":"default","nhid":1}`},
		{"unknown output", `{"dst":"default","dev":"missing"}`},
		{"ambiguous multipath", `{"dst":"default","dev":"eth0","nexthops":[{"dev":"eth0"}]}`},
		{"unresolved multipath", `{"dst":"default","nexthops":[{"dev":"eth0"},{"dev":"missing"}]}`},
		{"workload bridge routed default", `{"dst":"default","dev":"foreign"}`},
		{"uplink overlaps foreign", `{"dst":"11.22.33.0/24","dev":"eth0"}`},
		{"unknown route type", `{"dst":"default","type":"unusual","dev":"eth0"}`},
		{"invalid destination family", `{"dst":"fd83::/64","dev":"eth0"}`},
	} {
		t.Run(tc.name, func(t *testing.T) {
			w, h, top := nativeLANRouteFixture(t)
			h.Routes4 = append(h.Routes4, json.RawMessage(tc.route))
			got, err := nativeLANReviewRoutes(w, h, top)
			if err == nil || !reflect.DeepEqual(got, nativeLANRouteReview{}) {
				t.Fatalf("unmodeled route accepted: %+v %v", got, err)
			}
		})
	}
	t.Run("unsupported policy action", func(t *testing.T) {
		w, h, top := nativeLANRouteFixture(t)
		h.Rules4 = append(h.Rules4, json.RawMessage(`{"priority":99,"goto":100}`))
		if _, err := nativeLANReviewRoutes(w, h, top); err == nil {
			t.Fatal("unknown rule action accepted")
		}
	})
}

func TestNativeLANRouteReviewKernelAnycast(t *testing.T) {
	w, h, top := nativeLANRouteFixture(t)
	h.Routes6 = append(h.Routes6, json.RawMessage(`{"type":"anycast","dst":"fd83::","dev":"incusbr-1001","table":"local","protocol":"kernel","metric":0,"flags":[],"pref":"medium"}`))
	got, err := nativeLANReviewRoutes(w, h, top)
	if err != nil || got.Paths[len(got.Paths)-1].Boundary != "PROTOCOL_LOCAL" {
		t.Fatalf("kernel anycast not classified as local: %+v %v", got, err)
	}
	h.Routes6 = append(h.Routes6, json.RawMessage(`{"type":"anycast","dst":"fd99::","dev":"eth0","table":"main","protocol":"static"}`))
	if _, err = nativeLANReviewRoutes(w, h, top); err == nil {
		t.Fatal("unverified anycast route accepted")
	}
}
