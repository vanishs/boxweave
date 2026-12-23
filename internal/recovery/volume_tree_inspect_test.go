package recovery

import (
	"context"
	"testing"

	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

type volumeInspectNative struct {
	Observer
}

func (volumeInspectNative) VerifyNewVolume(context.Context, native.VolumeIdentity, string, int64) (string, error) {
	return "", nil
}
func (volumeInspectNative) ObserveVolume(context.Context, native.VolumeIdentity, *native.VolumeAttachment, bool) (native.VolumeObservation, error) {
	return native.VolumeObservation{}, nil
}
func (volumeInspectNative) VerifyVolumeSize(context.Context, native.VolumeIdentity, int64) error {
	return nil
}
func (volumeInspectNative) VerifyCopiedVolumeSnapshotsAbsent(context.Context, native.VolumeIdentity) error {
	return nil
}
func (volumeInspectNative) VerifyVolumeAbsent(context.Context, native.VolumeIdentity) error {
	return nil
}
func (volumeInspectNative) VerifyVolumeAttachment(context.Context, native.VolumeIdentity, native.VolumeAttachment, bool, string, string) error {
	return nil
}
func (volumeInspectNative) VerifyPinnedDeleteNIC(context.Context, string, string, string, string, string, string, string) error {
	return nil
}

func TestInterruptedVolumeTreeInspectDoesNotRequireSyncAck(t *testing.T) {
	svc := Service{Native: volumeInspectNative{}, Layer: "user-1001"}
	for _, action := range []string{"volume_file_tree_import", "volume_file_tree_export", "volume_file_tree_copy"} {
		target := state.RecoveryTarget{
			ID: "0123456789abcdef0123456789abcdef", Action: action, State: "UNKNOWN",
			Layer: "user-1001", Volume: state.VolumeRecoveryEvidence{SyncAck: false},
		}
		view, _ := svc.observeVolumeRecovery(context.Background(), target, View{})
		if view.Disposition != state.RecoveryApproval || view.Reason != "FILE_TREE_POSTSTATE_UNPROVED" {
			t.Fatalf("%s inspect = %s %s", action, view.Disposition, view.Reason)
		}
	}
	acked := state.RecoveryTarget{
		ID: "0123456789abcdef0123456789abcdef", Action: "volume_file_create", State: "UNKNOWN",
		Layer: "user-1001", Volume: state.VolumeRecoveryEvidence{SyncAck: false},
	}
	view, _ := svc.observeVolumeRecovery(context.Background(), acked, View{})
	if view.Disposition != state.RecoveryBlocked || view.Reason != "VOLUME_ORIGINAL_UNVERIFIED" {
		t.Fatalf("unacked file create inspect = %s %s", view.Disposition, view.Reason)
	}
}
