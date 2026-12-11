package boxlabels

import (
	"fmt"
	"maps"
	"strings"
	"testing"
)

func TestLabelsValidationAndAtomicPatch(t *testing.T) {
	for _, k := range []string{"", "a b", "a/", "é", "_a", strings.Repeat("x", 65)} {
		if Valid(map[string]string{k: "v"}) {
			t.Fatal("invalid key", k)
		}
	}
	for _, v := range []string{"", "a\n", "\x00", "\xff", strings.Repeat("界", 86)} {
		if Valid(map[string]string{"k": v}) {
			t.Fatal("invalid value")
		}
	}
	config := map[string]string{"user.other": "keep", "user.boxweave.create_operation": "id", Prefix + "topic": "ci.v1", Prefix + "old": "gone"}
	patch := &Patch{Set: map[string]string{"topic": "空 格", "Project": "BW"}, Remove: []string{"old"}}
	if err := patch.Apply(config); err != nil {
		t.Fatal(err)
	}
	got, e := Read(config)
	if e != nil || !patch.Matches(got, true) || got["topic"] != "空 格" || config["user.other"] != "keep" || config["user.boxweave.create_operation"] != "id" {
		t.Fatal(got, e, config)
	}
	if _, ok := config[Prefix+"old"]; ok {
		t.Fatal("remove not applied")
	}
	for _, p := range []*Patch{{}, {Set: map[string]string{"k": ""}}, {Set: map[string]string{"k": "v"}, Remove: []string{"k"}}, {Remove: []string{"x", "x"}}} {
		before := maps.Clone(config)
		if p.Apply(config) == nil || !maps.Equal(before, config) {
			t.Fatal("invalid patch changed config", p)
		}
	}
	full := map[string]string{}
	for i := 0; i < MaxLabels; i++ {
		full[Prefix+fmt.Sprintf("k%d", i)] = "v"
	}
	before := maps.Clone(full)
	if (&Patch{Set: map[string]string{"new": "v"}}).Apply(full) == nil || !maps.Equal(before, full) {
		t.Fatal("over capacity not atomic")
	}
	if e := (&Patch{Set: map[string]string{"new": "v"}, Remove: []string{"k0"}}).Apply(full); e != nil {
		t.Fatal(e)
	}
	full[Prefix+"invalid key"] = "v"
	if got, e := Read(full); e == nil || got != nil {
		t.Fatal("partial labels accepted", got, e)
	}
}
func TestLabelFilterExactAndConjunctive(t *testing.T) {
	actual := map[string]string{"topic": "ci.v1", "project": "BW"}
	for _, f := range []map[string]string{{"topic": "ci.v1"}, {"project": "", "topic": "ci.v1"}} {
		if !MatchFilter(actual, f) {
			t.Fatal(f)
		}
	}
	for _, f := range []map[string]string{{"topic": "ciXv1"}, {"project": "bw"}, {"missing": ""}, {"project": "BW", "topic": "ciXv1"}} {
		if MatchFilter(actual, f) {
			t.Fatal(f)
		}
	}
	if (&Patch{Remove: []string{"old"}}).Matches(nil, true) {
		t.Fatal("nil observation proved absence")
	}
}
