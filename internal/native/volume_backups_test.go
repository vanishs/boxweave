package native

import (
	"testing"
	"time"

	"github.com/lxc/incus/v7/shared/api"
)

func TestVolumeBackupIdentity(t *testing.T) {
	id := "0123456789abcdef0123456789abcdef"
	created := time.Date(2026, 12, 9, 0, 0, 0, 0, time.UTC)
	backup := VolumeBackupIdentity{ID: id, CreatedAt: created.Format(time.RFC3339Nano)}
	vol := "bw-vol-" + id
	base := api.StorageVolumeBackup{Name: backup.name(), CreatedAt: created, VolumeOnly: true}
	if _, err := projectVolumeBackup(vol, backup, &base); err != nil {
		t.Fatal(err)
	}
	for _, mutate := range []func(*api.StorageVolumeBackup){
		func(v *api.StorageVolumeBackup) { v.Name = "foreign" },
		func(v *api.StorageVolumeBackup) { v.CreatedAt = created.Add(time.Second) },
		func(v *api.StorageVolumeBackup) { v.VolumeOnly = false },
		func(v *api.StorageVolumeBackup) { v.OptimizedStorage = true },
	} {
		v := base
		mutate(&v)
		if _, err := projectVolumeBackup(vol, backup, &v); err == nil {
			t.Fatalf("accepted mismatched backup: %+v", v)
		}
	}
}

func TestVolumeBackupTaskExactResources(t *testing.T) {
	id := "0123456789abcdef0123456789abcdef"
	volume := VolumeIdentity{ID: id, Pool: "default", CreatedAt: "2026-12-09T00:00:00Z"}
	backup := VolumeBackupIdentity{ID: "abcdef0123456789abcdef0123456789"}
	path := "/1.0/storage-pools/default/volumes/custom/" + volumeNativeName(id)
	op := &api.Operation{
		ID: "native-id", StatusCode: api.Success, Class: api.OperationClassTask,
		Description: "Creating custom volume backup",
		Resources: map[string][]string{
			"storage_volumes": {path + "?project=user-1001"},
			"backups":         {path + "/backups/" + backup.name() + "?project=user-1001"},
		},
	}
	if !verifiedVolumeBackupTask(op, op.ID, "user-1001", volume, backup, "create") {
		t.Fatal("rejected exact original task")
	}
	if verifiedVolumeBackupTask(op, op.ID, "user-1001", volume, backup, "delete") {
		t.Fatal("accepted wrong action")
	}
	op.Resources["storage_volumes"] = []string{path + "?project=foreign"}
	if verifiedVolumeBackupTask(op, op.ID, "user-1001", volume, backup, "create") {
		t.Fatal("accepted wrong project")
	}
	op.Resources["storage_volumes"] = []string{path}
	delete(op.Resources, "backups")
	if verifiedVolumeBackupTask(op, op.ID, "user-1001", volume, backup, "create") {
		t.Fatal("accepted missing backup resource")
	}
}
