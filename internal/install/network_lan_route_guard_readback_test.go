package install

import (
	"encoding/json"
	"fmt"
	"strings"
	"testing"
)

func nativeLANKernelTestFixture(t *testing.T, plan nativeLANRouteGuardPlan) ([]map[string]map[string]any, string) {
	t.Helper()
	var want nativeLANKernelExpected
	if err := json.Unmarshal([]byte(plan.ExpectedKernelJSON), &want); err != nil {
		t.Fatal(err)
	}
	objects := []map[string]map[string]any{
		{"metainfo": {"version": "1.0.9", "release_name": "test", "json_schema_version": 1}},
		{"table": {"family": "inet", "name": plan.Table, "handle": 1}},
	}
	i := 1
	for _, chain := range want.Chains {
		v := map[string]any{"family": "inet", "table": plan.Table, "name": chain.Name, "handle": i}
		i++
		if chain.Hook != "" {
			v["type"], v["hook"], v["prio"], v["policy"] = "filter", chain.Hook, -150, "accept"
		}
		objects = append(objects, map[string]map[string]any{"chain": v})
	}
	var diagnostic strings.Builder
	indexes := map[string]int{}
	for _, link := range want.Interfaces {
		indexes[link.Name] = link.Index
	}
	for _, chain := range want.Chains {
		for _, expr := range chain.Rules {
			fmt.Fprintf(&diagnostic, "inet %s %s %d\n", plan.Table, chain.Name, i)
			for _, check := range nativeLANIndexChecks(expr, indexes) {
				fmt.Fprintf(&diagnostic, "  [ meta load %s => reg 1 ]\n  [ cmp %s reg 1 0x%08x ]\n", check.key, check.op, check.index)
			}
			objects = append(objects, map[string]map[string]any{"rule": {"family": "inet", "table": plan.Table, "chain": chain.Name, "handle": i, "expr": expr}})
			i++
		}
	}
	return objects, diagnostic.String()
}

func TestNativeLANRouteGuardReadbackStrict(t *testing.T) {
	target, _, _, _ := nativeLANReconcileFixture(t)
	w, h, top := nativeLANRouteFixture(t)
	plan, err := nativeLANRouteGuardCompile(target, w, h, top.Uplinks)
	if err != nil {
		t.Fatal(err)
	}
	tests := []struct {
		name   string
		change func([]map[string]map[string]any, string) ([]map[string]map[string]any, string)
	}{
		{"positive", nil},
		{"counter", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) {
			for _, item := range o {
				if expr, ok := item["rule"]["expr"].([]any); ok {
					for _, part := range expr {
						if c, ok := part.(map[string]any)["counter"].(map[string]any); ok {
							c["packets"] = float64(12)
							return o, d
						}
					}
				}
			}
			t.Fatal("counter fixture unavailable")
			return o, d
		}},
		{"table", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) {
			o[1]["table"]["family"] = "bridge"
			return o, d
		}},
		{"hook", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) {
			o[2]["chain"]["hook"] = "input"
			return o, d
		}},
		{"priority", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) {
			o[2]["chain"]["prio"] = -149
			return o, d
		}},
		{"order", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) {
			o[7], o[8] = o[8], o[7]
			return o, d
		}},
		{"extra rule", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) {
			return append(o, o[len(o)-1]), d
		}},
		{"missing rule", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) {
			return o[:len(o)-1], d
		}},
		{"different verdict", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) {
			o[len(o)-1]["rule"]["expr"] = []any{map[string]any{"accept": nil}}
			return o, d
		}},
		{"different interface index", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) {
			return o, strings.Replace(d, "0x00000005", "0x00000006", 1)
		}},
		{"no numeric readback", func(o []map[string]map[string]any, d string) ([]map[string]map[string]any, string) { return o, "" }},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			o, d := nativeLANKernelTestFixture(t, plan)
			if tt.change != nil {
				o, d = tt.change(o, d)
			}
			raw, err := json.Marshal(map[string]any{"nftables": o})
			if err != nil {
				t.Fatal(err)
			}
			err = nativeLANRouteGuardVerifyKernel(plan, append([]byte(d), raw...))
			valid := tt.name == "positive" || tt.name == "counter"
			if (err == nil) != valid {
				t.Fatalf("valid=%v err=%v", valid, err)
			}
		})
	}
	if nativeLANRouteGuardVerifyKernel(plan, []byte("debug\n{invalid")) == nil {
		t.Fatal("invalid JSON accepted")
	}
}
