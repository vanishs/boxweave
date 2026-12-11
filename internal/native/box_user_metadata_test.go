package native

import (
	"encoding/json"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/usermetadata"
	"testing"
)

func TestUserMetadataNativeObservationAndPolicy(t *testing.T) {
	inst := &api.Instance{InstancePut: api.InstancePut{Config: api.ConfigMap{usermetadata.Prefix + "topic": "ci.v1", "user.boxweave.create_operation": "original", "volatile.uuid": "id"}}, ExpandedConfig: api.ConfigMap{usermetadata.Prefix + "topic": "ci.v1", usermetadata.Prefix + "profile": "ignored"}, Name: "fixture", Project: "user-1"}
	got := observedBoxState("user-1", "fixture", "id", inst)
	if len(got.MetadataMap()) != 1 || got.MetadataMap()["topic"] != "ci.v1" || got.UserMetadataCoverage != "" {
		t.Fatal(got)
	}
	c := InstanceChanges{UserMetadata: &usermetadata.Patch{Set: map[string]string{"topic": "ci.v1"}, Remove: []string{"old"}}}
	if !InstanceChangesMatch(c, got) {
		t.Fatal("exact patch not matched")
	}
	prior := rebuildPolicyDigest(inst)
	inst.Config[usermetadata.Prefix+"topic"] = "ciXv1"
	got = observedBoxState("user-1", "fixture", "id", inst)
	if InstanceChangesMatch(c, got) || rebuildPolicyDigest(inst) == prior {
		t.Fatal("changed label missed by postcondition or disk-only policy")
	}
	inst.Config[usermetadata.Prefix+"bad key"] = "value"
	got = observedBoxState("user-1", "fixture", "id", inst)
	if got.UserMetadata != nil || got.UserMetadataCoverage != "UNVERIFIED" || InstanceChangesMatch(c, got) {
		t.Fatal("partial native map accepted", got)
	}
	raw, _ := json.Marshal(InstanceChanges{})
	var obj map[string]any
	if json.Unmarshal(raw, &obj) != nil {
		t.Fatal(string(raw))
	}
	if _, ok := obj["UserMetadata"]; ok {
		t.Fatal("legacy update intent changed")
	}
}
