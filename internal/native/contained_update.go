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
	return observeContainedStopped(ctx, c, project, name, uuid, id, bridge, acl, mac, ipv4, ipv6, false)
}

// ObserveContainedLocal is a read-only witness on an exact confined sibling.
// The existing Delete Project claim and original resource claim remain held.
func (r Reader) ObserveContainedLocal(ctx context.Context, name, uuid, id, bridge, acl, mac, v4, v6 string) (string, error) {
	c, _, _, err := r.confinedExactBox(ctx, name, uuid)
	if err != nil {
		return "", err
	}
	return ObserveContainedLocalClient(ctx, c, r.Project, name, uuid, id, bridge, acl, mac, v4, v6)
}

// ObserveContainedLocalClient is shared by the independently authorized
// Root observer and the confined controller. It performs no native mutation.
func ObserveContainedLocalClient(ctx context.Context, c incus.InstanceServer, project, name, uuid, id, bridge, acl, mac, v4, v6 string) (string, error) {
	return observeContainedStopped(ctx, c, project, name, uuid, id, bridge, acl, mac, v4, v6, true)
}

func observeContainedStopped(ctx context.Context, c incus.InstanceServer, project, name, uuid, id, bridge, acl, mac, ipv4, ipv6 string, local bool) (string, error) {
	if (!local && id == "") || len(id) > 128 {
		return "", ErrUnverified
	}
	var before *api.Instance
	var etag string
	for i := 0; i < 2; i++ {
		if err := ctx.Err(); err != nil {
			return "", err
		}
		// An absent ACK cannot be queried by ID. In the local-only route
		// we still require the full native operation inventory and exact
		// stopped/idle instance twice, under the existing Project fence.
		if id != "" {
			if _, _, err := c.GetOperation(id); !api.StatusErrorCheck(err, http.StatusNotFound) {
				return "", ErrUnverified
			}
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
		if err != nil || tag == "" {
			return "", ErrUnverified
		}
		if local {
			if !ContainedStoppedLocalInstance(inst, project, name, uuid, bridge, acl, mac, ipv4, ipv6) {
				return "", ErrUnverified
			}
			power, _, e := c.GetInstanceState(name)
			if e != nil || power == nil || power.Status != "Stopped" || power.Pid > 0 {
				return "", ErrUnverified
			}
		} else if !ContainedStoppedUpdateInstance(inst, project, name, uuid, bridge, acl, mac, ipv4, ipv6) {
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
	domain := "boxweave-contained-update-v1"
	if local {
		domain = "boxweave-contained-local-v1"
	}
	b, err := json.Marshal(struct {
		Domain, Project, OriginalNativeID, ETag string
		Instance                                *api.Instance
	}{
		domain, project, id, etag, before,
	})
	if err != nil {
		return "", err
	}
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:]), nil
}
