package install

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"os"
	"reflect"
	"syscall"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostlayout"
	"github.com/vanishs/boxweave/internal/peerscope"
	"golang.org/x/sys/unix"
)

const scopedRetirementPreimageName = "retirement-preimage.json"

// Written by the original scoped fresh setup before its first Project,
// Profile or ACL effect. Older installs have only a digest and are never
// allowed to synthesize a preimage from today's native configuration.
type scopedRetirementPreimage struct {
	Schema        int
	Origin        nativePeerFreshJournalRecord
	BeforeProject api.ProjectPut
	BeforeProfile api.ProfilePut
	AfterProject  api.ProjectPut
	AfterProfile  api.ProfilePut
	Bridge        api.NetworkPut
	Quarantine    api.NetworkACLsPost

	// Derived from the independently validated supplemental Forward
	// review; never serialized into the immutable original preimage.
	layoutSharesApplied bool
}

func scopedRetirementPreimageValid(p scopedRetirementPreimage, r nativePeerFreshJournalRecord) bool {
	switch p.Schema {
	case 1:
		return scopedPreimageValidWithProject(p, r, reflect.DeepEqual(p.AfterProject, nativePrepareProject(p.BeforeProject)))
	case 2:
		return scopedPreimageValidWithProject(p, r, reflect.DeepEqual(p.AfterProject, freshSharesProject(p.BeforeProject)))
	default:
		return false
	}
}

func scopedPreimageValidWithProject(p scopedRetirementPreimage, r nativePeerFreshJournalRecord, projectValid bool) bool {
	r.Status = "QUARANTINE_DISPATCH_UNKNOWN"
	target := NativePrepareTarget{Project: r.Project, Pool: p.BeforeProfile.Devices["root"]["pool"], Network: r.Bridge, ACL: peerscope.QuarantineACL}
	want := nativePrepareProfile(target, p.BeforeProfile)
	want.Devices["eth0"]["security.acls.default.egress.action"] = "reject"
	acl, err := nativePeerFreshQuarantinePolicy(r, &api.Network{Name: r.Bridge, Type: "bridge", Managed: true, Status: "Created", NetworkPut: p.Bridge})
	return (p.Schema == 1 || p.Schema == 2) && p.Origin == r && nativePeerFreshJournalRecordValid(r) &&
		p.BeforeProject.Config["restricted"] == "true" && p.BeforeProject.Config["features.networks"] == "false" &&
		p.BeforeProject.Config["restricted.networks.access"] == r.Bridge &&
		safePrereqName.MatchString(target.Pool) &&
		nativePrepareProfileEligible(p.BeforeProfile.Devices, target) == nil &&
		projectValid &&
		reflect.DeepEqual(p.AfterProfile, want) && err == nil && reflect.DeepEqual(p.Quarantine, acl)
}

func scopedRetirementPreimageWrite(d *os.File, p scopedRetirementPreimage) error {
	if !scopedRetirementPreimageValid(p, p.Origin) {
		return errors.New("invalid scoped retirement preimage")
	}
	data, err := json.Marshal(p)
	if err != nil || len(data) > 262143 {
		return errors.New("invalid scoped retirement preimage size")
	}
	fd, err := unix.Openat(int(d.Fd()), scopedRetirementPreimageName, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0600)
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(fd), scopedRetirementPreimageName)
	_, err = f.Write(append(data, '\n'))
	if err == nil {
		err = f.Sync()
	}
	ce := f.Close()
	if err != nil {
		return err
	}
	if ce != nil {
		return ce
	}
	return d.Sync()
}

// The installation's original policy, not an observed drifted policy, selects
// the installed endpoint for retirement and ordinary maintenance.
func (p scopedRetirementPreimage) defaultShares() bool {
	return p.Schema == 2 || p.layoutSharesApplied
}

func (p scopedRetirementPreimage) installedProject() api.ProjectPut {
	if p.defaultShares() {
		return freshSharesProject(p.BeforeProject)
	}
	return nativePrepareProject(p.BeforeProject)
}

func scopedRetirementPreimageRead(r nativePeerFreshJournalRecord) (scopedRetirementPreimage, error) {
	return scopedForwardPreimageRead(r)
}

// Exact released preparation stages in chronological order. Construct each
// from the immutable original, not from the live Project: later capability
// additions must not legitimize arbitrary drift or partially applied policy.
func recordedProjectPolicyStages(before api.ProjectPut) []api.ProjectPut {
	return recordedProjectPolicyStagesFor(before, compressionOnlyProjectPreparationPolicy(), currentProjectPreparationPolicy())
}

func recordedProjectPolicyStagesFor(before api.ProjectPut, policies ...projectPreparationPolicy) []api.ProjectPut {
	v120 := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
	gpuBlocked := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
	gpuBlocked.Config["restricted.devices.gpu"] = "block"
	preRC18 := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
	preRC18.Config["restricted.devices.gpu"] = "block"
	for _, key := range []string{"restricted.snapshots", "restricted.backups"} {
		if value, ok := before.Config[key]; ok {
			preRC18.Config[key] = value
		} else {
			delete(preRC18.Config, key)
		}
	}
	stages := []api.ProjectPut{preRC18, gpuBlocked, v120}
	// Append only an exact new stage reconstructed from the immutable
	// original. A no-op stage (e.g. all defaults explicitly configured)
	// must not create a fictitious historical migration.
	for _, policy := range policies {
		next := policy.prepare(before)
		if !reflect.DeepEqual(next, stages[len(stages)-1]) {
			stages = append(stages, next)
		}
	}
	return stages
}

// The immutable original preparation may match any exact released stage.
// Fresh writes and forward/retirement live policy still require current.
func forwardRecordedProjectValid(before, after api.ProjectPut) bool {
	for _, stage := range recordedProjectPolicyStages(before) {
		if reflect.DeepEqual(after, stage) {
			return true
		}
	}
	return false
}

func scopedHistoricalPreimageValid(p scopedRetirementPreimage, original nativePeerFreshJournalRecord) bool {
	if p.Schema == 2 {
		return scopedRetirementPreimageValid(p, original)
	}
	return p.Schema == 1 && scopedPreimageValidWithProject(p, original, forwardRecordedProjectValid(p.BeforeProject, p.AfterProject))
}
func scopedForwardPreimageRead(r nativePeerFreshJournalRecord) (scopedRetirementPreimage, error) {
	return scopedForwardPreimageReadAt(nativePeerFreshJournalDir, r)
}

func scopedForwardPreimageReadAt(dir string, r nativePeerFreshJournalRecord) (scopedRetirementPreimage, error) {
	pre, err := scopedPreimageReadValidatedAt(dir, r, scopedHistoricalPreimageValid)
	if err != nil || dir != hostlayout.V2ScopedDir || pre.Schema == 2 {
		// Schema 2 fresh installs carry their own immutable default policy.
		// A retained supplement from a retired historical installation
		// is evidence only, never the authority for the new controller.
		return pre, err
	}
	record, err := readLayoutSharesDefaultReview(pre)
	if err != nil {
		return pre, err
	}
	pre.layoutSharesApplied = record != nil
	return pre, nil
}

func scopedPreimageReadValidated(r nativePeerFreshJournalRecord, valid func(scopedRetirementPreimage, nativePeerFreshJournalRecord) bool) (scopedRetirementPreimage, error) {
	return scopedPreimageReadValidatedAt(nativePeerFreshJournalDir, r, valid)
}

func scopedPreimageReadValidatedAt(dir string, r nativePeerFreshJournalRecord, valid func(scopedRetirementPreimage, nativePeerFreshJournalRecord) bool) (scopedRetirementPreimage, error) {
	var p scopedRetirementPreimage
	d, err := nativePeerFreshJournalOpenAt(dir, 0)
	if err != nil {
		return p, err
	}
	defer d.Close()
	fd, err := unix.Openat(int(d.Fd()), scopedRetirementPreimageName, unix.O_RDONLY|unix.O_NONBLOCK|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0)
	if err != nil {
		return p, errors.New("SCOPED_RETIREMENT_PREIMAGE_MISSING: no safe reconstruction; retain original installation")
	}
	f := os.NewFile(uintptr(fd), scopedRetirementPreimageName)
	defer f.Close()
	st, err := f.Stat()
	if err != nil {
		return p, err
	}
	own, ok := st.Sys().(*syscall.Stat_t)
	if !ok || own.Uid != 0 || own.Nlink != 1 || !st.Mode().IsRegular() || st.Mode().Perm() != 0600 {
		return p, errors.New("untrusted scoped retirement preimage")
	}
	data, err := io.ReadAll(io.LimitReader(f, 262145))
	if err != nil || len(data) > 262144 || json.Unmarshal(data, &p) != nil {
		return p, errors.New("unreadable scoped retirement preimage")
	}
	canonical, err := json.Marshal(p)
	if err != nil || !bytes.Equal(data, append(canonical, '\n')) || !valid(p, r) {
		return p, errors.New("scoped retirement preimage identity mismatch")
	}
	return p, nil
}
