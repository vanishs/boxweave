package native

import (
	"encoding/json"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/boxlabels"
	"testing"
)

func TestBoxLabelsNativeObservationAndPolicy(t *testing.T) {
	inst := &api.Instance{InstancePut: api.InstancePut{Config: api.ConfigMap{boxlabels.Prefix + "topic": "ci.v1", "user.boxweave.create_operation": "original", "volatile.uuid": "id"}}, ExpandedConfig: api.ConfigMap{boxlabels.Prefix + "topic": "ci.v1", boxlabels.Prefix + "profile": "ignored"}, Name: "fixture", Project: "user-1"}
	got := observedBoxState("user-1", "fixture", "id", inst)
	if len(got.LabelMap()) != 1 || got.LabelMap()["topic"] != "ci.v1" || got.LabelsCoverage != "" {
		t.Fatal(got)
	}
	c := InstanceChanges{Labels: &boxlabels.Patch{Set: map[string]string{"topic": "ci.v1"}, Remove: []string{"old"}}}
	if !InstanceChangesMatch(c, got) {
		t.Fatal("exact patch not matched")
	}
	prior := rebuildPolicyDigest(inst)
	inst.Config[boxlabels.Prefix+"topic"] = "ciXv1"
	got = observedBoxState("user-1", "fixture", "id", inst)
	if InstanceChangesMatch(c, got) || rebuildPolicyDigest(inst) == prior {
		t.Fatal("changed label missed by postcondition or disk-only policy")
	}
	inst.Config[boxlabels.Prefix+"bad key"] = "value"
	got = observedBoxState("user-1", "fixture", "id", inst)
	if got.Labels != nil || got.LabelsCoverage != "UNVERIFIED" || InstanceChangesMatch(c, got) {
		t.Fatal("partial native map accepted", got)
	}
	raw, _ := json.Marshal(InstanceChanges{})
	var obj map[string]any
	if json.Unmarshal(raw, &obj) != nil {
		t.Fatal(string(raw))
	}
	if _, ok := obj["Labels"]; ok {
		t.Fatal("legacy update intent changed")
	}
}
