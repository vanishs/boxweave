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
	return forwardPresenceForInstance(inst, specs)
}

func forwardPresenceForInstance(inst *api.Instance, specs []ForwardSpec) ([]bool, error) {
	out := make([]bool, len(specs))
	if len(specs) == 0 {
		return out, nil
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

// ArchiveSamples reuses exact same-point full observations when available.
// Otherwise bracket the native child reads with exact parent observations.
// It is a read-only projection, never a mutation or authorization witness.
type ArchiveSample struct {
	Observation ArchiveChildObservation
	Err         error
}

func (s *BoxObservationSession) ArchiveSamples(name, uuid string, children []ArchiveChild, full BoxFullObservation) ([]ArchiveSample, bool, error) {
	out := make([]ArchiveSample, len(children))
	if len(children) == 0 {
		return out, false, nil
	}
	f := full.InstanceFull
	exact := f != nil && f.Name == name && f.Config["volatile.uuid"] == uuid && (f.Project == "" || f.Project == s.project) && full.Box.UUID == uuid && full.Box.Project == s.project
	checked := false
	allFull := exact
	for i, a := range children {
		if !a.valid() || a.CreatedAt == "" {
			out[i].Err = ErrNotOwned
			continue
		}
		found := false
		if exact && (a.Kind != "backup" || s.client.HasExtension("container_backup")) {
			if a.Kind == "snapshot" {
				for j := range f.Snapshots {
					v := &f.Snapshots[j]
					if archiveNameMatches(v.Name, name, a.name()) {
						if found {
							out[i] = ArchiveSample{Err: ErrUnverified}
							break
						}
						found = true
						out[i].Observation, out[i].Err = projectArchiveSnapshot(name, a, v, s.client.HasExtension("snapshot_disk_usage"))
					}
				}
			} else {
				for j := range f.Backups {
					v := &f.Backups[j]
					if archiveNameMatches(v.Name, name, a.name()) {
						if found {
							out[i] = ArchiveSample{Err: ErrUnverified}
							break
						}
						found = true
						out[i].Observation, out[i].Err = projectArchiveBackup(name, a, v)
					}
				}
			}
		}
		if found {
			continue
		}
		allFull = false
		if !checked {
			if _, e := s.exact(name, uuid); e != nil {
				return nil, false, e
			}
			checked = true
		}
		out[i].Observation, out[i].Err = readArchiveChildObservation(s.client, name, a)
	}
	// Caller performs its final exact parent and credential check for the full response.
	return out, allFull, nil
}

func (s *BoxObservationSession) ForwardPresenceFromFull(name, uuid string, specs []ForwardSpec, full BoxFullObservation) ([]bool, error) {
	f := full.InstanceFull
	if f == nil {
		return s.ForwardPresence(name, uuid, specs)
	}
	if f.Name != name || f.Config["volatile.uuid"] != uuid || (f.Project != "" && f.Project != s.project) || full.Box.UUID != uuid || full.Box.Project != s.project {
		return nil, ErrNotOwned
	}
	return forwardPresenceForInstance(&f.Instance, specs)
}

// AttachedVolume observes the exact volume using this same scoped client.
// The independent UsedBy/device checks are retained.
func (s *BoxObservationSession) AttachedVolume(identity VolumeIdentity, expected *VolumeAttachment) (VolumeObservation, error) {
	return observeVolume(s.client, s.project, identity, expected, false)
}
