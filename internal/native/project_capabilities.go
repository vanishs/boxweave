package native

import (
	"errors"
	"fmt"
)

var (
	ErrNetworkAddressCapacityExhausted = fmt.Errorf("NETWORK_ADDRESS_CAPACITY_EXHAUSTED: no verified unreserved dual-stack address tuple remains: %w", ErrNativeUnsupported)
	ErrProjectSnapshotDenied           = fmt.Errorf("PROJECT_SNAPSHOT_DENIED: restricted.snapshots=allow requires host approval: %w", ErrNativeUnsupported)
	ErrProjectBackupDenied             = fmt.Errorf("PROJECT_BACKUP_DENIED: restricted.backups=allow requires host approval: %w", ErrNativeUnsupported)
	ErrProjectProxyDenied              = fmt.Errorf("PROJECT_PROXY_DENIED: restricted.devices.proxy=allow requires host approval: %w", ErrNativeUnsupported)
	ErrProjectNestingDenied            = fmt.Errorf("PROJECT_NESTING_DENIED: restricted.containers.nesting=allow required: %w", ErrNativeUnsupported)
	ErrProjectInterceptionDenied       = fmt.Errorf("PROJECT_INTERCEPTION_DENIED: restricted.containers.interception=allow requires host approval: %w", ErrNativeUnsupported)
	ErrProjectLowlevelDenied           = fmt.Errorf("PROJECT_LOWLEVEL_DENIED: restricted.containers.lowlevel=allow requires separate host review: %w", ErrNativeUnsupported)
	ErrForwardPolicyDenied             = fmt.Errorf("FORWARD_EXTERNAL_POLICY_DENIED: effective host service policy does not permit this external bind: %w", ErrNativeUnsupported)
	ErrForwardAddressUnverified        = fmt.Errorf("FORWARD_HOST_ADDRESS_UNVERIFIED: address not uniquely verified on an allowed active host interface: %w", ErrNativeUnsupported)
	ErrIDMapReservationUnavailable     = fmt.Errorf("IDMAP_RESERVATION_UNAVAILABLE: persistent UID/GID reservation is not implemented: %w", ErrNativeUnsupported)
	ErrRootDiskGrowthRequired          = fmt.Errorf("root disk resize requires verified smaller current size: %w", ErrNativeUnsupported)
	ErrVolumeGrowthRequired            = fmt.Errorf("volume resize requires verified smaller current size: %w", ErrNativeUnsupported)
	ErrPrivilegedBoxDenied             = fmt.Errorf("PRIVILEGED_BOX_DENIED: privileged guests are not supported by this confined runtime: %w", ErrNativeUnsupported)
	ErrInheritedAppArmorDenied         = fmt.Errorf("INHERITED_APPARMOR_DENIED: unchanged requires this controller AppArmor to be enforcing: %w", ErrNativeUnsupported)
	ErrAppArmorUnconfinedDenied        = fmt.Errorf("APPARMOR_UNCONFINED_DENIED: unconfined AppArmor is not supported: %w", ErrNativeUnsupported)
	ErrRebuildSnapshotsPresent         = fmt.Errorf("REBUILD_SNAPSHOTS_PRESENT: rebuild conflicts with existing snapshots: %w", ErrNativeDependents)
)

// CapabilityDenialClass maps only known pre-dispatch failures to durable diagnostics.
func CapabilityDenialClass(err error) string {
	if class := GPUDenialClass(err); class != "" {
		return class
	}
	for _, v := range []struct {
		err   error
		class string
	}{
		{errDeviceObservation, "DEVICE_OBSERVATION_UNVERIFIED"},
		{errDeviceStorage, "DEVICE_STORAGE_UNVERIFIED"},
		{errDeviceGrant, "DEVICE_GRANT_DENIED"},
		{errDeviceState, "DEVICE_STOPPED_CONTAINER_REQUIRED"},
		{errDeviceConflict, "DEVICE_CONFLICT"},
		{ErrNetworkAddressCapacityExhausted, "NETWORK_ADDRESS_CAPACITY_EXHAUSTED"},
		{ErrRootDiskGrowthRequired, "ROOT_DISK_GROWTH_REQUIRED"},
		{ErrVolumeGrowthRequired, "VOLUME_GROWTH_REQUIRED"},
		{ErrImageStageSpaceLow, "IMAGE_STAGE_SPACE_LOW"},
		{ErrImageStageSpaceUnverified, "IMAGE_STAGE_SPACE_UNVERIFIED"},
		{ErrProjectProxyDenied, "PROJECT_PROXY_DENIED"},
		{ErrProjectSnapshotDenied, "PROJECT_SNAPSHOT_DENIED"},
		{ErrProjectBackupDenied, "PROJECT_BACKUP_DENIED"},
		{ErrProjectNestingDenied, "PROJECT_NESTING_DENIED"},
		{ErrProjectInterceptionDenied, "PROJECT_INTERCEPTION_DENIED"},
		{ErrProjectLowlevelDenied, "PROJECT_LOWLEVEL_DENIED"},
		{ErrForwardPolicyDenied, "FORWARD_EXTERNAL_POLICY_DENIED"},
		{ErrForwardAddressUnverified, "FORWARD_HOST_ADDRESS_UNVERIFIED"},
		{ErrEndpointPathUnverified, "FORWARD_ENDPOINT_PATH_UNVERIFIED"},
		{ErrEndpointPathOccupied, "FORWARD_ENDPOINT_PATH_OCCUPIED"},
		{ErrEndpointEvidenceRequired, "FORWARD_ENDPOINT_ORIGINAL_EVIDENCE_REQUIRED"},
		{ErrIDMapReservationUnavailable, "IDMAP_RESERVATION_UNAVAILABLE"},
		{ErrPrivilegedBoxDenied, "PRIVILEGED_BOX_DENIED"},
		{ErrInheritedAppArmorDenied, "INHERITED_APPARMOR_DENIED"},
		{ErrAppArmorUnconfinedDenied, "APPARMOR_UNCONFINED_DENIED"},
		{ErrRebuildSnapshotsPresent, "REBUILD_SNAPSHOTS_PRESENT"},
	} {
		if errors.Is(err, v.err) {
			return v.class
		}
	}
	return ""
}

// ProjectPermissions reports only audited configuration, not proof of kernel
// capability, successful guest operation or packet reachability.
func ProjectPermissions(config map[string]string) map[string]string {
	out := map[string]string{}
	for _, key := range []string{
		"restricted.devices.proxy", "restricted.containers.nesting", "restricted.snapshots", "restricted.backups",
		"restricted.containers.interception", "restricted.containers.lowlevel",
		"restricted.containers.privilege", "restricted.devices.disk",
		"restricted.devices.unix-char", "restricted.devices.unix-block", "restricted.devices.unix-hotplug", "restricted.devices.gpu", "restricted.devices.nic",
	} {
		switch v := config[key]; v {
		case "":
			out[key] = "unset"
		case "allow", "block", "managed", "unprivileged", "isolated":
			out[key] = v
		default:
			out[key] = "other"
		}
	}
	return out
}

// ExternalForwardPolicyMode does not disclose individual interface addresses.
func (r Reader) ExternalForwardPolicyMode() string {
	rules, err := ParseExternalForwardAllow(r.ExternalForwardAllow)
	if err != nil {
		return "invalid"
	}
	if _, all := rules[ExternalForwardAll]; all {
		return "all"
	}
	if len(rules) == 0 {
		return "disabled"
	}
	return "exact"
}

func requireProjectProxy(config map[string]string) error {
	if config["restricted"] != "true" {
		return ErrNativeUnsupported
	}
	if config["restricted.devices.proxy"] != "allow" {
		return ErrProjectProxyDenied
	}
	return nil
}
