package native

import (
	"context"
	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

// BoxObservationSession shares the confined connection within one read request.
// Every returned instance is independently identified.
type BoxObservationSession struct {
	client  incus.InstanceServer
	project string
}

func (r Reader) NewBoxObservationSession(ctx context.Context) (*BoxObservationSession, error) {
	c, e := r.confined(ctx)
	if e != nil {
		return nil, e
	}
	return &BoxObservationSession{client: c, project: r.Project}, nil
}
func (s *BoxObservationSession) exact(name, uuid string) (*api.Instance, error) {
	if !safeName.MatchString(name) || uuid == "" {
		return nil, ErrNotOwned
	}
	inst, _, e := s.client.GetInstance(name)
	if e != nil {
		return nil, e
	}
	if inst == nil || inst.Name != name || inst.Config["volatile.uuid"] != uuid || (inst.Project != "" && inst.Project != s.project) {
		return nil, ErrNotOwned
	}
	return inst, nil
}
func (s *BoxObservationSession) Basic(name, uuid string) (BoxState, error) {
	inst, e := s.exact(name, uuid)
	if e != nil {
		return BoxState{}, e
	}
	return observedBoxState(s.project, name, uuid, inst), nil
}

// ForwardPresence observes all requested devices on the same exact instance.
// It is not dispatch or packet evidence.
func (s *BoxObservationSession) ForwardPresence(name, uuid string, specs []ForwardSpec) ([]bool, error) {
	out := make([]bool, len(specs))
	if len(specs) == 0 {
		return out, nil
	}
	inst, e := s.exact(name, uuid)
	if e != nil {
		return nil, e
	}
	if !nicPrivate(inst.ExpandedDevices) {
		return nil, ErrNotOwned
	}
	for i, f := range specs {
		if f.Validate() != nil {
			continue
		}
		local, l := inst.Devices[f.Device]
		expanded, x := inst.ExpandedDevices[f.Device]
		out[i] = l && x && exactForwardDevice(local, f) && exactForwardDevice(expanded, f)
	}
	return out, nil
}
func (s *BoxObservationSession) Full(name, uuid string) (BoxFullObservation, error) {
	return readExactBoxFull(s.client, s.project, name, uuid)
}

// ArchiveChild is a read-only child observation on this request's scoped
// client. It checks the parent before reading the exact managed child.
func (s *BoxObservationSession) ArchiveChild(name, uuid string, a ArchiveChild) (ArchiveChildObservation, error) {
	if _, e := s.Basic(name, uuid); e != nil {
		return ArchiveChildObservation{}, e
	}
	return readArchiveChildObservation(s.client, name, a)
}
