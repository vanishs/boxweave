package install

import (
	"context"
	"errors"
	"net/http"
	"reflect"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

// Keep the exact original and single claim protected across activation.
// Only a stopped, fully pinned owned container with no effective GPU is
// supported initially; the entire native inventory is still independently
// verified by forwardNative. This never asserts the Update failed or succeeded.
func forwardRetainableUpdate(l state.MaintenanceLedger, id string) bool {
	if len(l.Originals) != 1 || !scopedLifecycleID.MatchString(id) {
		return false
	}
	o := l.Originals[0]
	if o.ID != id || o.Action != "box_update" || o.State != "UNKNOWN" || !o.NativeReceipt ||
		o.Claims != 1 || o.ClaimProtection != "RETAINED" || o.BoxUUID == "" || o.BoxUUID != o.Incarnation {
		return false
	}
	for _, b := range l.Boxes {
		if b.UUID == o.BoxUUID && b.Incarnation == o.Incarnation && b.CreateProof && b.BindingState == "PINNED" {
			return true
		}
	}
	return false
}

func forwardRetainedUpdateInstance(inst *api.Instance, t state.RecoveryTarget) bool {
	if inst == nil || inst.Name != t.Name || inst.Project != t.Layer || inst.Type != "container" ||
		inst.Status != "Stopped" || inst.Config["volatile.uuid"] != t.UUID ||
		inst.Config["user.boxweave.gpu"] != "" || inst.ExpandedConfig["user.boxweave.gpu"] != "" {
		return false
	}
	for _, devices := range []api.DevicesMap{inst.Devices, inst.ExpandedDevices} {
		for name, d := range devices {
			if name == "bw-gpu0" || d["type"] == "gpu" {
				return false
			}
		}
	}
	p := t.LifecycleBinding
	return native.ValidatePeerACLBox(inst, t.Layer, p.Bridge, p.ACL,
		native.PeerACLBox{Name: t.Name, UUID: t.UUID, MAC: p.MAC, IPv4: p.IPv4, IPv6: p.IPv6}, false) == nil
}

func forwardReadRetainedUpdate(ctx context.Context, p Plan, s *state.DiagnosticSnapshot, id string) (string, string, error) {
	block := func() (string, string, error) {
		return "", "", errors.New("UPGRADE_RETAINED_UPDATE_CONTAINMENT_UNVERIFIED")
	}
	if diagnosticUnitState(diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState")) != "ACTIVE" {
		return block()
	}
	o, err := s.ReadForwardRetainedUpdate(ctx, p.Project, id)
	if err != nil {
		return block()
	}
	t := o.Target
	c, err := prepareClient(ctx)
	if err != nil {
		return block()
	}
	own := c.UseProject(p.Project)
	var before *api.Instance
	var tag string
	for i := 0; i < 2; i++ {
		// A missing receipt establishes neither outcome. If the receipt is
		// still available, use the ordinary recovery route instead.
		if _, _, err = own.GetOperation(t.NativeID); !api.StatusErrorCheck(err, http.StatusNotFound) {
			return block()
		}
		ops, err := own.GetOperations()
		if err != nil || forwardOperationInventoryError(ops) != nil {
			return block()
		}
		inst, etag, err := own.GetInstance(t.Name)
		if err != nil || etag == "" || !forwardRetainedUpdateInstance(inst, t) {
			return block()
		}
		if i == 0 {
			before, tag = inst, etag
		} else if tag != etag || !reflect.DeepEqual(before, inst) {
			return block()
		}
	}
	if ctx.Err() != nil {
		return block()
	}
	return nativePrepareStateDigest("boxweave-forward-retained-update-v1", o.Digest, before.Writable(), before.ExpandedDevices, before.ExpandedConfig, before.Status, tag), o.Digest, nil
}
