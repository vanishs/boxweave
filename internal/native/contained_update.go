package native

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"net/http"
	"reflect"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

// ContainedStoppedUpdateInstance verifies a deliberately narrow first
// recovery domain: an exact stopped, pinned, GPU-free owned container.
// It does not establish the outcome of an old Update, or grant permission.
func ContainedStoppedUpdateInstance(inst *api.Instance, project, name, uuid, bridge, acl, mac, ipv4, ipv6 string) bool {
	if inst == nil || inst.Name != name || inst.Project != project || inst.Type != "container" ||
		inst.Status != "Stopped" || inst.Config["volatile.uuid"] != uuid {
		return false
	}
	gpus, ok := observedGPU(inst)
	if !ok || len(gpus) != 0 {
		return false
	}
	return ValidatePeerACLBox(inst, project, bridge, acl, PeerACLBox{Name: name, UUID: uuid, MAC: mac, IPv4: ipv4, IPv6: ipv6}, false) == nil
}

// ContainedStoppedLocalInstance is a maintenance-only observation. Existing
// configured GPU devices are permitted only when their exact typed local and
// effective configuration verifies and the container is stopped. This grants
// no GPU allocation, recovery, claim release, or native power authority.
func ContainedStoppedLocalInstance(inst *api.Instance, project, name, uuid, bridge, acl, mac, ipv4, ipv6 string) bool {
	if inst == nil || inst.Name != name || inst.Project != project || inst.Type != "container" || inst.Status != "Stopped" || inst.Config["volatile.uuid"] != uuid {
		return false
	}
	if _, ok := observedGPU(inst); !ok {
		return false
	}
	return ValidatePeerACLBox(inst, project, bridge, acl, PeerACLBox{Name: name, UUID: uuid, MAC: mac, IPv4: ipv4, IPv6: ipv6}, false) == nil
}

// ObserveContainedUpdate is read-only and uses the existing confined
// local client. A missing receipt and an idle inventory cannot prove a
// historical outcome; they are prerequisites for an explicit local review.
// No device is opened, no native operation is retried, no admin fallback.
func (r Reader) ObserveContainedUpdate(ctx context.Context, name, uuid, id, bridge, acl, mac, ipv4, ipv6 string) (string, error) {
	c, _, _, err := r.confinedExactBox(ctx, name, uuid)
	if err != nil {
		return "", err
	}
	return observeContainedUpdate(ctx, c, r.Project, name, uuid, id, bridge, acl, mac, ipv4, ipv6)
}

func observeContainedUpdate(ctx context.Context, c incus.InstanceServer, project, name, uuid, id, bridge, acl, mac, ipv4, ipv6 string) (string, error) {
	if id == "" || len(id) > 128 {
		return "", ErrUnverified
	}
	var before *api.Instance
	var etag string
	for i := 0; i < 2; i++ {
		if err := ctx.Err(); err != nil {
			return "", err
		}
		if _, _, err := c.GetOperation(id); !api.StatusErrorCheck(err, http.StatusNotFound) {
			return "", ErrUnverified
		}
		ops, err := c.GetOperations()
		if err != nil || len(ops) > 8192 {
			return "", ErrUnverified
		}
		for _, op := range ops {
			if !op.StatusCode.IsFinal() {
				return "", ErrUnverified
			}
		}
		inst, tag, err := c.GetInstance(name)
		if err != nil || tag == "" || !ContainedStoppedUpdateInstance(inst, project, name, uuid, bridge, acl, mac, ipv4, ipv6) {
			return "", ErrUnverified
		}
		if i == 0 {
			before, etag = inst, tag
		} else if etag != tag || !reflect.DeepEqual(before, inst) {
			return "", ErrUnverified
		}
	}
	if err := ctx.Err(); err != nil {
		return "", err
	}
	// Bind every observed native instance field (including effective config,
	// local devices, UUID and NIC) and the exact ETag. Only a digest leaves
	// this private observer; it is not a success/failure receipt.
	b, err := json.Marshal(struct {
		Domain, Project, OriginalNativeID, ETag string
		Instance                                *api.Instance
	}{
		"boxweave-contained-update-v1", project, id, etag, before,
	})
	if err != nil {
		return "", err
	}
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:]), nil
}
