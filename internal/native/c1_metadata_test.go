package native

import (
	"encoding/json"
	"github.com/lxc/incus/v7/shared/api"
	"testing"
	"time"
)

func TestC1ResourceTuningPresenceAndReadback(t *testing.T) {
	allowance, priority, proc, mode, swap, delay, boot := 50, 0, int64(128), "hard", false, int64(0), int64(10)
	opts := InstanceOptions{CPUAllowancePercent: &allowance, CPUPriority: &priority, Processes: &proc, MemoryEnforce: &mode, MemorySwap: &swap, BootDelay: &delay, BootPriority: &boot}
	c := api.ConfigMap{"user.existing": "preserve"}
	if opts.IsZero() || opts.RequiresStop() || opts.Apply(c, nil) != nil || !opts.Matches(observedNativeOptions(c)) {
		t.Fatal("typed options failed", c)
	}
	if c["limits.cpu.allowance"] != "50%" || c["limits.cpu.priority"] != "0" || c["limits.memory.swap"] != "false" || c["boot.autostart.delay"] != "0" || c["user.existing"] != "preserve" {
		t.Fatal(c)
	}
	delete(c, "limits.memory.swap")
	if opts.Matches(observedNativeOptions(c)) {
		t.Fatal("missing matched explicit false")
	}
	allowance = 0
	if opts.ValidateTuning() == nil {
		t.Fatal("invalid allowance accepted")
	}
}
func TestC1DescriptionAndNativeMetadata(t *testing.T) {
	stamp := time.Date(2026, 1, 1, 0, 0, 0, 0, time.UTC)
	inst := &api.Instance{InstancePut: api.InstancePut{Description: "hello", Architecture: "x86_64"}, CreatedAt: stamp, Status: "Stopped", StatusCode: api.Stopped}
	got := observedBoxState("user-1", "test", "id", inst)
	if got.Description != "hello" || got.Architecture != "x86_64" || got.NativeStatusCode != int(api.Stopped) || got.CreatedAt == nil || got.LastUsedAt != nil {
		t.Fatal(got)
	}
	desc := "hello"
	if !InstanceChangesMatch(InstanceChanges{Description: &desc}, got) {
		t.Fatal("description-only change did not match")
	}
	desc = ""
	if InstanceChangesMatch(InstanceChanges{Description: &desc}, got) {
		t.Fatal("clear matched nonempty")
	}
	got.Description = ""
	if !InstanceChangesMatch(InstanceChanges{Description: &desc}, got) {
		t.Fatal("clear did not match")
	}
	b, _ := json.Marshal(InstanceChanges{})
	var fields map[string]any
	json.Unmarshal(b, &fields)
	if _, ok := fields["Description"]; ok {
		t.Fatal("omission changed historical intent")
	}
}
