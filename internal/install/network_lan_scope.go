package install

import (
	"context"
	"errors"
	"sync"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/native"
)

type lanScopeSample struct {
	network                      *api.Network
	defaultTag, tenantTag, nwTag string
}

func (s lanScopeSample) sameScope(other lanScopeSample) bool {
	return s.defaultTag == other.defaultTag && s.tenantTag == other.tenantTag &&
		s.nwTag == other.nwTag && sameLANConsumers(s.network.UsedBy, other.network.UsedBy)
}

type lanProjectRead func(string) (*api.Project, string, error)

// Only overlap independent metadata reads inside one sample. The instance
// and port checks still separate the two samples. Never cache across calls.
func (b nativeLANBoundary) readScope(ctx context.Context, root, tenant lanProjectRead,
	network func(string) (*api.Network, string, error)) (lanScopeSample, error) {
	var s lanScopeSample
	if err := ctx.Err(); err != nil {
		return s, err
	}
	var def, project *api.Project
	var defErr, projectErr, networkErr error
	var wg sync.WaitGroup
	wg.Add(2)
	go func() {
		defer wg.Done()
		def, s.defaultTag, defErr = root("default")
	}()
	go func() {
		defer wg.Done()
		project, s.tenantTag, projectErr = tenant(b.Project)
	}()
	s.network, s.nwTag, networkErr = network(b.Owner.Name)
	wg.Wait()
	if defErr != nil || s.defaultTag == "" || def == nil || def.Name != "default" || def.Config["features.networks"] != "true" {
		return s, errors.New("default LAN network namespace unverified")
	}
	if projectErr != nil || s.tenantTag == "" || project == nil || project.Name != b.Project ||
		project.Config["features.networks"] != "false" || project.Config["restricted"] != "true" || !native.ProjectNICPolicy(project.Config, b.Owner.Name) {
		return s, errors.New("unverified LAN project network scope")
	}
	if networkErr != nil || s.nwTag == "" || !b.matchesBridge(s.network) {
		return s, errors.New("Incus LAN bridge differs from reviewed scope")
	}
	return s, ctx.Err()
}
