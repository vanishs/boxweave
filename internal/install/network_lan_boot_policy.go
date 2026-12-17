package install

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"reflect"
	"syscall"

	"golang.org/x/sys/unix"
)

// nativeLANInstalledPolicy is the durable boot/install identity for the
// topology LAN route guard. Absent means legacy blocked-range installs.
// Present records do not by themselves authorize ACL relaxation.
type nativeLANInstalledPolicy struct {
	Schema          int                        `json:"schema"`
	Identity        nativeEgressPolicyIdentity `json:"identity"`
	Project         string                     `json:"project"`
	Bridge          string                     `json:"bridge"`
	HostSHA256      string                     `json:"host_sha256"`
	InventoryDigest string                     `json:"inventory_digest"`
	ReviewDigest    string                     `json:"review_digest"`
	FenceSHA256     string                     `json:"fence_sha256"`
	GuardSHA256     string                     `json:"guard_sha256"`
	Table           string                     `json:"table"`
	Uplinks         []nativeLANInstalledUplink `json:"uplinks"`
}

const nativeLANInstalledPolicyName = "installed-policy-v1.json"
const nativeLANInstalledFencePlanName = "installed-fence-plan-v1.json"
const nativeLANInstalledGuardPlanName = "installed-guard-plan-v1.json"

func nativeLANInstalledPolicyPathAt(dir string) string {
	return filepath.Join(dir, nativeLANInstalledPolicyName)
}

func nativeLANInstalledFencePlanPathAt(dir string) string {
	return filepath.Join(dir, nativeLANInstalledFencePlanName)
}

func nativeLANInstalledGuardPlanPathAt(dir string) string {
	return filepath.Join(dir, nativeLANInstalledGuardPlanName)
}

func nativeLANInstalledPolicyValid(p nativeLANInstalledPolicy) error {
	if p.Schema != 1 || p.Identity != nativeEgressPolicyTopologyLANV1 {
		return errors.New("unsupported LAN installed policy identity")
	}
	if !safePrereqName.MatchString(p.Project) || !safePrereqName.MatchString(p.Bridge) ||
		!nativeLANRouteGuardTable.MatchString(p.Table) {
		return errors.New("untrusted LAN installed policy scope")
	}
	for _, digest := range []string{p.HostSHA256, p.InventoryDigest, p.ReviewDigest, p.FenceSHA256, p.GuardSHA256} {
		if !nativePeerGuardSHA256Valid(digest) {
			return errors.New("untrusted LAN installed policy digest")
		}
	}
	if p.FenceSHA256 == p.GuardSHA256 {
		return errors.New("LAN installed policy missing fence-to-guard delta")
	}
	if len(p.Uplinks) > 128 {
		return errors.New("unbounded LAN installed uplink review")
	}
	if nativeLANUplinkReviewDigest(p.Uplinks) != p.ReviewDigest {
		return errors.New("LAN installed policy uplink review digest mismatch")
	}
	return nil
}

func nativeLANInstalledPolicyLoadAt(dir string, uid uint32) (nativeLANInstalledPolicy, error) {
	var zero nativeLANInstalledPolicy
	path := nativeLANInstalledPolicyPathAt(dir)
	st, err := os.Lstat(path)
	if err != nil {
		return zero, err
	}
	stat, ok := st.Sys().(*syscall.Stat_t)
	if !ok || !st.Mode().IsRegular() || st.Mode().Perm() != 0600 ||
		st.Mode()&os.ModeSymlink != 0 || stat.Uid != uid || stat.Nlink != 1 {
		return zero, errors.New("LAN installed policy inode owner/mode/links unverified")
	}
	f, err := os.Open(path)
	if err != nil {
		return zero, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(data) > 65536 {
		return zero, errors.New("LAN installed policy content untrusted or oversized")
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	var p nativeLANInstalledPolicy
	if err := decoder.Decode(&p); err != nil {
		return zero, err
	}
	var extra any
	if err := decoder.Decode(&extra); err != io.EOF {
		return zero, errors.New("LAN installed policy contains trailing data")
	}
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return zero, err
	}
	return p, nil
}

func nativeLANInstalledPolicyStoreAt(dir string, uid uint32, p nativeLANInstalledPolicy) error {
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return err
	}
	if err := nativeLANRouteGuardJournalPrepareAt(dir, uid); err != nil {
		return err
	}
	data, err := json.Marshal(p)
	if err != nil {
		return err
	}
	data = append(data, '\n')
	path := nativeLANInstalledPolicyPathAt(dir)
	fd, err := unix.Open(path, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0600)
	if err != nil {
		return fmt.Errorf("LAN installed policy already present or inaccessible: %w", err)
	}
	f := os.NewFile(uintptr(fd), path)
	_, err = f.Write(data)
	if err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	d, err := os.Open(dir)
	if err != nil {
		return err
	}
	defer d.Close()
	if err := d.Sync(); err != nil {
		return err
	}
	got, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if err != nil || !reflect.DeepEqual(got, p) {
		return errors.New("LAN installed policy durable readback mismatch")
	}
	return nil
}

// nativeLANRouteGuardBootRestore restores the restrictive fence and full
// topology guard from durable digests plus independently supplied plans.
// Missing installed policy means legacy installs keep the peer-only boot path.
func nativeLANRouteGuardBootRestore(ctx context.Context, dir string, uid uint32,
	fence, guard nativeLANRouteGuardPlan,
	observe nativeLANRouteGuardObserve,
	witness nativeLANRouteGuardWitness,
	write nativeLANRouteGuardBatch) error {
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil
		}
		return err
	}
	if p.FenceSHA256 != fence.DigestSHA256 || p.GuardSHA256 != guard.DigestSHA256 ||
		p.Table != fence.Table || p.Table != guard.Table {
		return errors.New("LAN boot restore plans disagree with installed policy")
	}
	out, err := nativeLANRouteGuardInstallOnce(ctx, fence, guard, observe, witness, write)
	if err != nil {
		return fmt.Errorf("LAN boot restore refused: %w", err)
	}
	if !out.FenceVerified || !out.GuardVerified {
		return errors.New("LAN boot restore incomplete")
	}
	return nil
}

func nativeLANInstalledPlanValid(plan nativeLANRouteGuardPlan, wantDigest, wantTable string) error {
	if plan.Table == "" || plan.Ruleset == "" || plan.ExpectedKernelJSON == "" ||
		plan.DigestSHA256 == "" || len(plan.Ruleset) > 1<<20 ||
		len(plan.ExpectedKernelJSON) > 1<<20 {
		return errors.New("untrusted LAN installed plan content")
	}
	if !nativeLANRouteGuardTable.MatchString(plan.Table) || plan.Table != wantTable {
		return errors.New("LAN installed plan table mismatch")
	}
	if plan.DigestSHA256 != wantDigest || plan.DigestSHA256 != nativeLANRouteGuardDigest(plan) {
		return errors.New("LAN installed plan digest mismatch")
	}
	return nil
}

func nativeLANInstalledPlanLoadAt(path string, uid uint32, wantDigest, wantTable string) (nativeLANRouteGuardPlan, error) {
	var zero nativeLANRouteGuardPlan
	st, err := os.Lstat(path)
	if err != nil {
		return zero, err
	}
	stat, ok := st.Sys().(*syscall.Stat_t)
	if !ok || !st.Mode().IsRegular() || st.Mode().Perm() != 0600 ||
		st.Mode()&os.ModeSymlink != 0 || stat.Uid != uid || stat.Nlink != 1 {
		return zero, errors.New("LAN installed plan inode owner/mode/links unverified")
	}
	f, err := os.Open(path)
	if err != nil {
		return zero, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, (1<<20)+1))
	if err != nil || len(data) > 1<<20 {
		return zero, errors.New("LAN installed plan content untrusted or oversized")
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	var plan nativeLANRouteGuardPlan
	if err := decoder.Decode(&plan); err != nil {
		return zero, err
	}
	var extra any
	if err := decoder.Decode(&extra); err != io.EOF {
		return zero, errors.New("LAN installed plan contains trailing data")
	}
	if err := nativeLANInstalledPlanValid(plan, wantDigest, wantTable); err != nil {
		return zero, err
	}
	return plan, nil
}

func nativeLANInstalledPlansLoadAt(dir string, uid uint32, p nativeLANInstalledPolicy) (nativeLANRouteGuardPlan, nativeLANRouteGuardPlan, error) {
	var zero nativeLANRouteGuardPlan
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return zero, zero, err
	}
	fence, err := nativeLANInstalledPlanLoadAt(nativeLANInstalledFencePlanPathAt(dir), uid, p.FenceSHA256, p.Table)
	if err != nil {
		return zero, zero, err
	}
	guard, err := nativeLANInstalledPlanLoadAt(nativeLANInstalledGuardPlanPathAt(dir), uid, p.GuardSHA256, p.Table)
	if err != nil {
		return zero, zero, err
	}
	if fence.DigestSHA256 == guard.DigestSHA256 {
		return zero, zero, errors.New("LAN installed plans missing fence-to-guard delta")
	}
	return fence, guard, nil
}

func nativeLANInstalledPlanStoreAt(path string, uid uint32, plan nativeLANRouteGuardPlan, wantDigest, wantTable string) error {
	if err := nativeLANInstalledPlanValid(plan, wantDigest, wantTable); err != nil {
		return err
	}
	data, err := json.Marshal(plan)
	if err != nil {
		return err
	}
	data = append(data, '\n')
	fd, err := unix.Open(path, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0600)
	if err != nil {
		return fmt.Errorf("LAN installed plan already present or inaccessible: %w", err)
	}
	f := os.NewFile(uintptr(fd), path)
	_, err = f.Write(data)
	if err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	got, err := nativeLANInstalledPlanLoadAt(path, uid, wantDigest, wantTable)
	if err != nil || !reflect.DeepEqual(got, plan) {
		return errors.New("LAN installed plan durable readback mismatch")
	}
	return nil
}

// nativeLANInstalledPlansStoreAt persists fence/guard plans for pre-Incus boot
// restore. Activate must store these so cold boot never connects to the Incus
// socket (Requires=guard would otherwise deadlock on socket activation).
func nativeLANInstalledPlansStoreAt(dir string, uid uint32, p nativeLANInstalledPolicy, fence, guard nativeLANRouteGuardPlan) error {
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return err
	}
	if err := nativeLANRouteGuardJournalPrepareAt(dir, uid); err != nil {
		return err
	}
	if err := nativeLANInstalledPlanStoreAt(nativeLANInstalledFencePlanPathAt(dir), uid, fence, p.FenceSHA256, p.Table); err != nil {
		return err
	}
	if err := nativeLANInstalledPlanStoreAt(nativeLANInstalledGuardPlanPathAt(dir), uid, guard, p.GuardSHA256, p.Table); err != nil {
		return err
	}
	gotFence, gotGuard, err := nativeLANInstalledPlansLoadAt(dir, uid, p)
	if err != nil || !reflect.DeepEqual(gotFence, fence) || !reflect.DeepEqual(gotGuard, guard) {
		return errors.New("LAN installed plans durable readback mismatch")
	}
	return nil
}

// nativeLANIncusDaemonActive reports whether Incus is already running without
// connecting to the unix socket (which would trigger socket activation).
func nativeLANIncusDaemonActive(ctx context.Context) bool {
	return diagnosticUnitState(diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState")) == "ACTIVE"
}
