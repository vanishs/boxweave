package install

import (
	"context"
	"errors"
	"os"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
)

// The opt-in pair is a root-native operator decision, not a change to the
// immutable installation or Forward preparation stages.
func operationalProjectPolicy(config api.ConfigMap) projectPreparationPolicy {
	p := currentProjectPreparationPolicy()
	if hostshares.Enabled(config) {
		p.capabilities[hostshares.DiskPolicyKey] = "allow"
		p.capabilities[hostshares.DiskPathsKey] = hostshares.ViewPrefix
	}
	return p
}
func operationalProject(p api.ProjectPut) api.ProjectPut {
	return operationalProjectPolicy(p.Config).prepare(p)
}

// The existing Root service is the only normal caller that creates views.
// The native Project is explicitly opted in by the local administrator;
// no MCP request can set the policy or supply a Host pathname.
func initializeHostShares(ctx context.Context, project string) error {
	c, err := prepareClient(ctx)
	if err != nil {
		return err
	}
	p, tag, err := c.UseProject(project).GetProject(project)
	if err != nil || p == nil || tag == "" || p.Name != project {
		return errors.New("SHARES_PROJECT_UNVERIFIED")
	}
	if hostshares.Enabled(p.Config) {
		if err = hostshares.PrepareNamespace(); err != nil {
			return err
		}
		return hostshares.RestoreViews()
	}
	// Existing managed-only installations do not create a Shares tree.
	// Do not block ordinary reviewed repair of unrelated Project drift.
	return nil
}

func prepareCreateShare(c incus.InstanceServer, project string, p scopedCreateNativeProof, inst *api.Instance) (map[string]string, error) {
	pr, tag, err := c.UseProject(project).GetProject(project)
	if err != nil || pr == nil || tag == "" || pr.Name != project || hostshares.Enabled(pr.Config) != p.Shares {
		return nil, errors.New("SHARES_PROJECT_CHANGED")
	}
	if !p.Shares {
		return nil, nil
	}
	if inst == nil || inst.Status != "Stopped" || inst.Config["volatile.uuid"] != p.UUID {
		return nil, errors.New("SHARES_CREATE_IDENTITY_UNVERIFIED")
	}
	has, err := hostshares.InstanceShape(inst)
	if err != nil || has {
		return nil, errors.New("SHARES_CREATE_DEVICE_CONFLICT")
	}
	v, err := hostshares.ForBox(p.UUID)
	if err != nil {
		return nil, err
	}
	// A new original may not adopt an existing generation input/view.
	for _, path := range []string{v.Input(), v.Published()} {
		if _, e := os.Lstat(path); !errors.Is(e, os.ErrNotExist) {
			return nil, errors.New("SHARES_CREATE_GENERATION_CONFLICT")
		}
	}
	if err = v.Prepare(); err != nil {
		return nil, err
	}
	if err = v.Publish(); err != nil {
		return nil, err
	}
	return v.Device()
}

func boolShareCount(has bool) int {
	if has {
		return 1
	}
	return 0
}
