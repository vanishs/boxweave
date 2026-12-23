package control

import (
	"errors"
	"fmt"
	"testing"

	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

func TestGPUFailureClassificationConsistent(t *testing.T) {
	for _, tc := range []struct {
		err  error
		want string
	}{
		{native.ErrGPUInvalid, "GPU_INVALID_SELECTION"},
		{native.ErrGPUUnavailable, "GPU_INVENTORY_UNVERIFIED"},
		{native.ErrGPUDeviceMissing, "GPU_RENDER_DEVICE_MISSING"},
		{native.ErrGPUDeviceUnverified, "GPU_RENDER_DEVICE_UNVERIFIED"},
		{native.ErrGPUDenied, "PROJECT_GPU_DENIED"},
		{native.ErrGPUStopped, "GPU_REQUIRES_STOPPED"},
		{native.ErrGPUDrift, "GPU_CONFIG_UNVERIFIED"},
		{native.ErrGPUDetachRequired, "GPU_DETACH_REQUIRED"},
		{native.ErrRebuildSnapshotsPresent, "REBUILD_SNAPSHOTS_PRESENT"},
		{native.ErrProjectSnapshotDenied, "PROJECT_SNAPSHOT_DENIED"},
		{native.ErrProjectBackupDenied, "PROJECT_BACKUP_DENIED"},
		{native.ErrProjectProxyDenied, "PROJECT_PROXY_DENIED"},
		{native.ErrProjectNestingDenied, "PROJECT_NESTING_DENIED"},
		{native.ErrProjectInterceptionDenied, "PROJECT_INTERCEPTION_DENIED"},
		{native.ErrProjectLowlevelDenied, "PROJECT_LOWLEVEL_DENIED"},
		{native.ErrForwardPolicyDenied, "FORWARD_EXTERNAL_POLICY_DENIED"},
		{native.ErrForwardAddressUnverified, "FORWARD_HOST_ADDRESS_UNVERIFIED"},
		{native.ErrIDMapReservationUnavailable, "IDMAP_RESERVATION_UNAVAILABLE"},
		{native.ErrPrivilegedBoxDenied, "PRIVILEGED_BOX_DENIED"},
		{native.ErrInheritedAppArmorDenied, "INHERITED_APPARMOR_DENIED"},
		{native.ErrAppArmorUnconfinedDenied, "APPARMOR_UNCONFINED_DENIED"},
	} {
		t.Run(tc.want, func(t *testing.T) {
			err := fmt.Errorf("native preflight: %w", tc.err)
			if got := native.CapabilityDenialClass(err); got != tc.want {
				t.Fatalf("capability class %q, want %q", got, tc.want)
			}
			var pre state.PreDispatchError
			if got := preflightNative(err); !errors.As(got, &pre) || pre.Class != tc.want {
				t.Fatalf("pre-dispatch error %v, want %q", got, tc.want)
			}
			if got := newToolFailure("box_update", err); got.Code != tc.want || got.Admission != "UNVERIFIED" {
				t.Fatalf("direct tool failure %+v, want %q without assuming admission", got, tc.want)
			}
			if got := state.OperationCause(state.Receipt{State: "FAILED", ErrorClass: tc.want}); got != "ADMISSION_PRECONDITION" {
				t.Fatalf("durable diagnostic %q, want ADMISSION_PRECONDITION", got)
			}
		})
	}
}
