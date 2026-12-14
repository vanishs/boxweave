package hostshares

import (
	"errors"
	"maps"
	"os"
	"path/filepath"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestExactOperatorPolicy(t *testing.T) {
	legacy := api.ConfigMap{"restricted": "true", DiskPolicyKey: "managed", DiskPathsKey: "/home/boxweave"}
	if Enabled(legacy) || !PolicySupported(legacy) {
		t.Fatal("legacy mode changed")
	}
	for _, path := range []string{"", "/var/lib/boxweave", ViewPrefix + "/", ViewPrefix + ",/tmp", "/tmp"} {
		c := maps.Clone(legacy)
		c[DiskPolicyKey] = "allow"
		c[DiskPathsKey] = path
		if Enabled(c) || PolicySupported(c) {
			t.Fatalf("unapproved prefix %q accepted", path)
		}
	}
	c := maps.Clone(legacy)
	c[DiskPolicyKey] = "allow"
	c[DiskPathsKey] = ViewPrefix
	if !Enabled(c) || !PolicySupported(c) {
		t.Fatal("exact default policy refused")
	}
	c["restricted"] = "false"
	if Enabled(c) || PolicySupported(c) {
		t.Fatal("unrestricted Project accepted")
	}
}

func TestExactShareDeviceShape(t *testing.T) {
	v, err := ForBox(testUUID)
	if err != nil {
		t.Fatal(err)
	}
	inst := &api.Instance{InstancePut: api.InstancePut{Config: api.ConfigMap{"volatile.uuid": testUUID}, Devices: api.DevicesMap{}}, ExpandedDevices: api.DevicesMap{}}
	if has, e := InstanceShape(inst); e != nil || has {
		t.Fatal(has, e)
	}
	inst.Devices[DeviceName] = v.Spec()
	inst.ExpandedDevices[DeviceName] = v.Spec()
	if has, e := InstanceShape(inst); e != nil || !has {
		t.Fatal(has, e)
	}
	for _, mut := range []func(map[string]string){
		func(d map[string]string) { d["readonly"] = "true" },
		func(d map[string]string) { d["source"] = ViewPrefix + "/other" },
		func(d map[string]string) { d["recursive"] = "false" },
		func(d map[string]string) { d["path"] = "/mnt/other" },
	} {
		inst.ExpandedDevices[DeviceName] = v.Spec()
		mut(inst.ExpandedDevices[DeviceName])
		if _, e := InstanceShape(inst); e == nil {
			t.Fatal("unverified expanded device accepted")
		}
	}
	inst.ExpandedDevices[DeviceName] = v.Spec()
	delete(inst.Devices, DeviceName)
	if _, e := InstanceShape(inst); e == nil {
		t.Fatal("inherited view accepted")
	}
	delete(inst.ExpandedDevices, DeviceName)
	inst.ExpandedDevices["foreign"] = map[string]string{"type": "disk", "source": "/tmp", "path": "/mnt/other"}
	if _, e := InstanceShape(inst); e == nil {
		t.Fatal("foreign Host disk accepted")
	}
	inst.ExpandedDevices["foreign"]["pool"] = "default"
	if _, e := InstanceShape(inst); e != nil {
		t.Fatal("ordinary managed pool volume rejected", e)
	}
}

func TestShareDeviceRejectsOverlappingManagedDisk(t *testing.T) {
	v, err := ForBox(testUUID)
	if err != nil {
		t.Fatal(err)
	}
	for _, path := range []string{"/mnt/shares", "/mnt/shares/child", "/mnt", "/", "/mnt/../mnt/shares", "", "relative"} {
		for _, local := range []bool{true, false} {
			i := &api.Instance{InstancePut: api.InstancePut{Config: api.ConfigMap{"volatile.uuid": testUUID}, Devices: api.DevicesMap{DeviceName: v.Spec(), "root": {"type": "disk", "pool": "default", "path": "/"}}}, ExpandedDevices: api.DevicesMap{DeviceName: v.Spec(), "root": {"type": "disk", "pool": "default", "path": "/"}}}
			devices := i.ExpandedDevices
			if local {
				devices = i.Devices
			}
			devices["managed-volume"] = map[string]string{"type": "disk", "pool": "default", "source": "volume", "path": path}
			if _, err := InstanceShape(i); err == nil || err.Error() != "SHARES_DISK_PATH_CONFLICT" {
				t.Fatalf("overlap %q local=%v: %v", path, local, err)
			}
			delete(i.Devices, DeviceName)
			delete(i.ExpandedDevices, DeviceName)
			if _, err := InstanceShape(i); err != nil {
				t.Fatalf("managed-only semantics changed: %v", err)
			}
			if !GuestMountConflict(i) {
				t.Fatalf("legacy overlap %q local=%v not observed", path, local)
			}
		}
	}
	i := &api.Instance{InstancePut: api.InstancePut{Config: api.ConfigMap{"volatile.uuid": testUUID}, Devices: api.DevicesMap{DeviceName: v.Spec(), "root": {"type": "disk", "pool": "default", "path": "/"}, "managed-volume": {"type": "disk", "pool": "default", "source": "volume", "path": "/mnt/shares-other"}}}, ExpandedDevices: api.DevicesMap{DeviceName: v.Spec(), "root": {"type": "disk", "pool": "default", "path": "/"}, "managed-volume": {"type": "disk", "pool": "default", "source": "volume", "path": "/mnt/shares-other"}}}
	if has, err := InstanceShape(i); !has || err != nil {
		t.Fatal("independent managed volume refused", has, err)
	}
	delete(i.Devices, DeviceName)
	delete(i.ExpandedDevices, DeviceName)
	if GuestMountConflict(i) {
		t.Fatal("disjoint legacy volume reported as conflict")
	}
	if !GuestMountConflict(nil) {
		t.Fatal("missing observation accepted")
	}
}

func TestNamespaceRetainedInputsNotBootEnrollment(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned fixture")
	}
	root := filepath.Join(t.TempDir(), "shares")
	v, e := newView(root, testUUID)
	if e != nil {
		t.Fatal(e)
	}
	if e = v.Prepare(); e != nil {
		t.Fatal(e)
	}
	if e = os.WriteFile(filepath.Join(v.Input(), "marker"), []byte("retained"), 0600); e != nil {
		t.Fatal(e)
	}
	st, e := os.Stat(filepath.Join(root, "input"))
	if e != nil || st.Mode().Perm() != 0700 {
		t.Fatal("input parent not private", e)
	}
	if e = v.Retire(); e != nil {
		t.Fatal(e)
	}
	if e = restoreViews(root, nil, false); e != nil {
		t.Fatal(e)
	}
	called := false
	e = restoreViews(root, func(names []string) error {
		called = true
		if len(names) != 0 {
			t.Fatalf("expected empty view inventory: %v", names)
		}
		return errors.New("TEST_EXPECTED_VIEW_MISSING")
	}, true)
	if !called || e == nil || e.Error() != "TEST_EXPECTED_VIEW_MISSING" {
		t.Fatal("empty inventory skipped lineage validation", called, e)
	}
	if _, e = os.Lstat(v.Published()); !os.IsNotExist(e) {
		t.Fatal("retired generation republished", e)
	}
	if b, e := os.ReadFile(filepath.Join(v.Input(), "marker")); e != nil || string(b) != "retained" {
		t.Fatal("retired input changed", e)
	}
}

func TestFreshReinstallRetainedInputs(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned fixture")
	}
	root := filepath.Join(t.TempDir(), "shares")
	v, err := newView(root, testUUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = v.RequireFresh(); err != nil {
		t.Fatal(err)
	}
	if err = v.Prepare(); err != nil {
		t.Fatal(err)
	}
	if err = verifyFreshNamespaceAt(root, true); err == nil {
		t.Fatal("registered view accepted")
	}
	marker := filepath.Join(v.Input(), "marker")
	if err = os.WriteFile(marker, []byte("operator"), 0600); err != nil {
		t.Fatal(err)
	}
	if err = os.Symlink("marker", filepath.Join(v.Input(), "opaque-link")); err != nil {
		t.Fatal(err)
	}
	if err = v.Retire(); err != nil {
		t.Fatal(err)
	}
	if err = verifyFreshNamespaceAt(root, false); err == nil {
		t.Fatal("historical strict empty proof accepted retained input")
	}
	if err = verifyFreshNamespaceAt(root, true); err != nil {
		t.Fatal(err)
	}
	if err = v.RequireFresh(); err == nil {
		t.Fatal("retired input can be adopted")
	}
	if b, err := os.ReadFile(marker); err != nil || string(b) != "operator" {
		t.Fatal("retained data changed", err)
	}
	bad := filepath.Join(root, "input", "bad")
	if err = os.WriteFile(bad, []byte("unexpected"), 0600); err != nil {
		t.Fatal(err)
	}
	if err = verifyFreshNamespaceAt(root, true); err == nil {
		t.Fatal("foreign input entry accepted")
	}
	if err = os.Remove(bad); err != nil {
		t.Fatal(err)
	}
	other, err := newView(root, "12345678-1234-1234-1234-123456789013")
	if err != nil {
		t.Fatal(err)
	}
	if err = os.Symlink(v.Input(), other.Input()); err != nil {
		t.Fatal(err)
	}
	if err = verifyFreshNamespaceAt(root, true); err == nil {
		t.Fatal("generation symlink accepted")
	}
	if err = os.Remove(other.Input()); err != nil {
		t.Fatal(err)
	}
	if err = os.Chmod(v.Input(), 0777); err != nil {
		t.Fatal(err)
	}
	if err = verifyFreshNamespaceAt(root, true); err == nil {
		t.Fatal("untrusted retained generation accepted")
	}
	if err = os.Chmod(v.Input(), inputMode); err != nil {
		t.Fatal(err)
	}
	if err = os.Mkdir(filepath.Join(root, "records"), 0700); err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(filepath.Join(root, "records", other.uuid+".json"), []byte("retained"), 0600); err != nil {
		t.Fatal(err)
	}
	if err = other.RequireFresh(); err == nil {
		t.Fatal("retained journal adopted")
	}
	if err = verifyFreshNamespaceAt(root, true); err != nil {
		t.Fatal(err)
	}
}

func TestRestoreRequiresLineageBeforeMount(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned fixture")
	}
	root := filepath.Join(t.TempDir(), "shares")
	v, e := newView(root, testUUID)
	if e != nil {
		t.Fatal(e)
	}
	if e = v.Prepare(); e != nil {
		t.Fatal(e)
	}
	if e = restoreViews(root, nil, false); e == nil || e.Error() != "SHARES_VIEW_LINEAGE_REQUIRED" {
		t.Fatal(e)
	}
	called := false
	e = restoreViews(root, func(names []string) error {
		called = true
		if len(names) != 1 || names[0] != testUUID {
			t.Fatalf("wrong inventory %v", names)
		}
		return errors.New("TEST_LINEAGE_REFUSED")
	}, true)
	if !called || e == nil || e.Error() != "TEST_LINEAGE_REFUSED" {
		t.Fatal(called, e)
	}
	if e = v.Verify(); e == nil {
		t.Fatal("refused view was mounted")
	}
}

func TestRequiredBootNamespace(t *testing.T) {
	root := filepath.Join(t.TempDir(), "absent")
	if err := restoreViews(root, nil, false); err != nil {
		t.Fatal("legacy absent namespace refused", err)
	}
	if err := restoreViews(root, nil, true); err == nil || err.Error() != "SHARES_NAMESPACE_MISSING" {
		t.Fatal("default Shares absent namespace accepted", err)
	}
	if _, err := requiredViews(root, nil); err == nil || err.Error() != "SHARES_NAMESPACE_MISSING" {
		t.Fatal("missing running default namespace accepted", err)
	}
}

func TestOfflineRetirementPendingView(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned fixture")
	}
	root := filepath.Join(t.TempDir(), "shares")
	v, err := newView(root, testUUID)
	if err != nil {
		t.Fatal(err)
	}
	if err := verifyOfflineRetirementViewsAt(root, nil, "", true); err == nil {
		t.Fatal("required namespace missing")
	}
	if err := v.Prepare(); err != nil {
		t.Fatal(err)
	}
	if err := verifyOfflineRetirementViewsAt(root, []string{testUUID}, "", true); err == nil {
		t.Fatal("unmounted live view accepted")
	}
	if err := verifyOfflineRetirementViewsAt(root, nil, "", true); err == nil {
		t.Fatal("unowned view accepted")
	}
	if err := verifyOfflineRetirementViewsAt(root, nil, testUUID, true); err != nil {
		t.Fatal("exact pending placeholder rejected", err)
	}
	if err := v.Retire(); err != nil {
		t.Fatal(err)
	}
	if err := verifyOfflineRetirementViewsAt(root, nil, testUUID, true); err != nil {
		t.Fatal("already withdrawn pending view rejected", err)
	}
	if err := os.Symlink(v.Input(), v.Published()); err != nil {
		t.Fatal(err)
	}
	if err := verifyOfflineRetirementViewsAt(root, nil, testUUID, true); err == nil {
		t.Fatal("pending symlink accepted")
	}
}
