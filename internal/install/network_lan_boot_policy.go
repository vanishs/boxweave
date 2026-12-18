package install

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"syscall"

	"github.com/vanishs/boxweave/internal/lanpolicy"
	"golang.org/x/sys/unix"
)

// nativeLANInstalledPolicy is the durable boot/install identity for the
// topology LAN route guard. Absent means legacy blocked-range installs.
// Present records do not by themselves authorize ACL relaxation.
//
// InventorySealed is durable activate/migrate transaction evidence that a
// matching installed-inventory-v1.json seal was required. Historically
// unsealed policies omit the field (false); Ready may use the full path.
// When true, a missing or unreadable seal is damaged activated state and
// must refuse — never fall back to full Host inventory equality.
type nativeLANInstalledPolicy struct {
	Schema          int                        `json:"schema"`
	Identity        nativeEgressPolicyIdentity `json:"identity"`
	Project         string                     `json:"project"`
	Bridge          string                     `json:"bridge"`
	BridgeGroup     string                     `json:"bridge_group,omitempty"`
	HostSHA256      string                     `json:"host_sha256"`
	InventoryDigest string                     `json:"inventory_digest"`
	InventorySealed bool                       `json:"inventory_sealed,omitempty"`
	ReviewDigest    string                     `json:"review_digest"`
	FenceSHA256     string                     `json:"fence_sha256"`
	GuardSHA256     string                     `json:"guard_sha256"`
	Table           string                     `json:"table"`
	Uplinks         []nativeLANInstalledUplink `json:"uplinks"`
}

const nativeLANInstalledPolicyName = "installed-policy-v1.json"
const nativeLANInstalledFencePlanName = "installed-fence-plan-v1.json"
const nativeLANInstalledGuardPlanName = "installed-guard-plan-v1.json"
const nativeLANInstalledWorkloadName = "installed-workload-v1.json"
const nativeLANInstalledInventoryName = "installed-inventory-v1.json"

func nativeLANInstalledPolicyPathAt(dir string) string {
	return filepath.Join(dir, nativeLANInstalledPolicyName)
}

func nativeLANInstalledFencePlanPathAt(dir string) string {
	return filepath.Join(dir, nativeLANInstalledFencePlanName)
}

func nativeLANInstalledGuardPlanPathAt(dir string) string {
	return filepath.Join(dir, nativeLANInstalledGuardPlanName)
}

func nativeLANInstalledWorkloadPathAt(dir string) string {
	return filepath.Join(dir, nativeLANInstalledWorkloadName)
}

func nativeLANInstalledInventoryPathAt(dir string) string {
	return filepath.Join(dir, nativeLANInstalledInventoryName)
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
	if p.BridgeGroup != "" {
		if _, err := nativeLANGroup(p.BridgeGroup); err != nil {
			return errors.New("untrusted LAN installed bridge group")
		}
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

func nativeLANInstalledWorkloadStoreAt(dir string, uid uint32, work nativeLANWorkloadInventory) error {
	if err := nativeLANRouteGuardJournalPrepareAt(dir, uid); err != nil {
		return err
	}
	data, err := json.Marshal(work)
	if err != nil {
		return err
	}
	data = append(data, '\n')
	path := nativeLANInstalledWorkloadPathAt(dir)
	fd, err := unix.Open(path, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0600)
	if err != nil {
		return fmt.Errorf("LAN installed workload already present or inaccessible: %w", err)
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
	got, err := nativeLANInstalledWorkloadLoadAt(dir, uid)
	if err != nil || !reflect.DeepEqual(got, work) {
		return errors.New("LAN installed workload durable readback mismatch")
	}
	return nil
}

func nativeLANInstalledWorkloadLoadAt(dir string, uid uint32) (nativeLANWorkloadInventory, error) {
	var zero nativeLANWorkloadInventory
	path := nativeLANInstalledWorkloadPathAt(dir)
	st, err := os.Lstat(path)
	if err != nil {
		return zero, err
	}
	stat, ok := st.Sys().(*syscall.Stat_t)
	if !ok || !st.Mode().IsRegular() || st.Mode().Perm() != 0600 ||
		st.Mode()&os.ModeSymlink != 0 || stat.Uid != uid || stat.Nlink != 1 {
		return zero, errors.New("LAN installed workload inode owner/mode/links unverified")
	}
	f, err := os.Open(path)
	if err != nil {
		return zero, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, (1<<20)+1))
	if err != nil || len(data) > 1<<20 {
		return zero, errors.New("LAN installed workload content untrusted or oversized")
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	var work nativeLANWorkloadInventory
	if err := decoder.Decode(&work); err != nil {
		return zero, err
	}
	var extra any
	if err := decoder.Decode(&extra); err != io.EOF {
		return zero, errors.New("LAN installed workload contains trailing data")
	}
	return work, nil
}

// nativeLANInstalledInventoryStoreAt persists the reviewed topology inventory
// sealed at explicit activate/migrate. Routine Ready must not recapture this.
func nativeLANInstalledInventoryStoreAt(dir string, uid uint32, inv lanpolicy.Inventory, wantDigest string) error {
	if !nativePeerGuardSHA256Valid(wantDigest) {
		return errors.New("untrusted LAN installed inventory digest")
	}
	if nativeLANInventoryDigest(inv) != wantDigest {
		return errors.New("LAN installed inventory digest mismatch")
	}
	if err := nativeLANRouteGuardJournalPrepareAt(dir, uid); err != nil {
		return err
	}
	data, err := json.Marshal(inv)
	if err != nil {
		return err
	}
	data = append(data, '\n')
	path := nativeLANInstalledInventoryPathAt(dir)
	fd, err := unix.Open(path, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0600)
	if err != nil {
		return fmt.Errorf("LAN installed inventory already present or inaccessible: %w", err)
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
	got, err := nativeLANInstalledInventoryLoadAt(dir, uid, wantDigest)
	if err != nil || !reflect.DeepEqual(got, inv) {
		return errors.New("LAN installed inventory durable readback mismatch")
	}
	return nil
}

func nativeLANInstalledInventoryLoadAt(dir string, uid uint32, wantDigest string) (lanpolicy.Inventory, error) {
	var zero lanpolicy.Inventory
	if !nativePeerGuardSHA256Valid(wantDigest) {
		return zero, errors.New("untrusted LAN installed inventory digest")
	}
	path := nativeLANInstalledInventoryPathAt(dir)
	st, err := os.Lstat(path)
	if err != nil {
		return zero, err
	}
	stat, ok := st.Sys().(*syscall.Stat_t)
	if !ok || !st.Mode().IsRegular() || st.Mode().Perm() != 0600 ||
		st.Mode()&os.ModeSymlink != 0 || stat.Uid != uid || stat.Nlink != 1 {
		return zero, errors.New("LAN installed inventory inode owner/mode/links unverified")
	}
	f, err := os.Open(path)
	if err != nil {
		return zero, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, (1<<20)+1))
	if err != nil || len(data) > 1<<20 {
		return zero, errors.New("LAN installed inventory content untrusted or oversized")
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	var inv lanpolicy.Inventory
	if err := decoder.Decode(&inv); err != nil {
		return zero, err
	}
	var extra any
	if err := decoder.Decode(&extra); err != io.EOF {
		return zero, errors.New("LAN installed inventory contains trailing data")
	}
	if nativeLANInventoryDigest(inv) != wantDigest {
		return zero, errors.New("LAN installed inventory digest drifted from installed policy")
	}
	return inv, nil
}

// nativeLANReapplyInstalledGroups restores exclusive interface groups from the
// durable policy before nft restore. Nested stop/start clears groups. Live
// name/MAC(/index) identity is verified before any group write.
func nativeLANReapplyInstalledGroups(ctx context.Context, p nativeLANInstalledPolicy) error {
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return err
	}
	if p.BridgeGroup == "" && len(p.Uplinks) == 0 {
		return nil
	}
	ipBin, err := exec.LookPath("ip")
	if err != nil {
		ipBin = "/usr/sbin/ip"
	}
	if _, err := os.Stat(ipBin); err != nil {
		// Unit-test hosts may lack ip(8); production boot is root with ip.
		if os.Geteuid() != 0 {
			return nil
		}
		return fmt.Errorf("LAN group reapply requires ip: %w", err)
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		// Non-root unit hosts may lack live dumps; skip without writing.
		if os.Geteuid() != 0 {
			return nil
		}
		return fmt.Errorf("LAN group reapply host snapshot refused: %w", err)
	}
	byName := map[string]nativeLANLink{}
	for _, link := range host.Links {
		if byName[link.Name].Index != 0 {
			return errors.New("LAN group reapply refused: ambiguous live link name")
		}
		byName[link.Name] = link
	}
	set := func(name, group, wantAddress string, wantIndex int, allowIndexDrift bool) error {
		if !nativeLANNFTIfName.MatchString(name) {
			return errors.New("unsafe LAN group reapply name")
		}
		if _, err := nativeLANGroup(group); err != nil {
			return err
		}
		link, ok := byName[name]
		if !ok || link.Index == 0 {
			// Incus-managed bridges are absent until the daemon starts; skip
			// and let post-Incus lifecycle restore re-apply.
			if _, err := os.Lstat("/sys/class/net/" + name); errors.Is(err, os.ErrNotExist) {
				return nil
			}
			return fmt.Errorf("LAN group reapply %s: live link missing", name)
		}
		if wantAddress != "" && link.Address != wantAddress {
			return fmt.Errorf("LAN group reapply %s: live MAC drifted (refuse write)", name)
		}
		if !allowIndexDrift && wantIndex != 0 && link.Index != wantIndex {
			return fmt.Errorf("LAN group reapply %s: live ifindex drifted (refuse write)", name)
		}
		if link.Group == group {
			return nil
		}
		cmd := exec.CommandContext(ctx, ipBin, "link", "set", "dev", name, "group", group)
		cmd.Env = []string{"LC_ALL=C", "PATH=/usr/sbin:/usr/bin:/bin"}
		if out, err := cmd.CombinedOutput(); err != nil {
			return fmt.Errorf("LAN group reapply %s: %w (%s)", name, err, string(out))
		}
		return nil
	}
	if p.BridgeGroup != "" {
		if err := set(p.Bridge, p.BridgeGroup, "", 0, true); err != nil {
			return err
		}
	}
	for _, u := range p.Uplinks {
		// Boot renumbering is expected; MAC/group identity must still match.
		if err := set(u.Name, u.Group, u.Address, u.Index, true); err != nil {
			return err
		}
	}
	return nil
}

func nativeLANInstalledPolicyReplaceAt(dir string, uid uint32, p nativeLANInstalledPolicy) error {
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return err
	}
	data, err := json.Marshal(p)
	if err != nil {
		return err
	}
	data = append(data, '\n')
	path := nativeLANInstalledPolicyPathAt(dir)
	tmp := path + ".boot-new"
	_ = os.Remove(tmp)
	fd, err := unix.Open(tmp, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0600)
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(fd), tmp)
	_, err = f.Write(data)
	if err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		_ = os.Remove(tmp)
		return err
	}
	if closeErr != nil {
		_ = os.Remove(tmp)
		return closeErr
	}
	if err := os.Rename(tmp, path); err != nil {
		_ = os.Remove(tmp)
		return err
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
		return errors.New("LAN installed policy boot replace readback mismatch")
	}
	return nil
}

// nativeLANInstalledPlansReplaceAt replaces durable fence/guard plans after an
// ifindex-only boot recompile. Existing files are renamed aside only after the
// new plans are fsynced.
func nativeLANInstalledPlansReplaceAt(dir string, uid uint32, p nativeLANInstalledPolicy, fence, guard nativeLANRouteGuardPlan) error {
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return err
	}
	if err := nativeLANInstalledPlanValid(fence, p.FenceSHA256, p.Table); err != nil {
		return err
	}
	if err := nativeLANInstalledPlanValid(guard, p.GuardSHA256, p.Table); err != nil {
		return err
	}
	fencePath := nativeLANInstalledFencePlanPathAt(dir)
	guardPath := nativeLANInstalledGuardPlanPathAt(dir)
	tmpFence := fencePath + ".boot-new"
	tmpGuard := guardPath + ".boot-new"
	_ = os.Remove(tmpFence)
	_ = os.Remove(tmpGuard)
	if err := nativeLANInstalledPlanStoreAt(tmpFence, uid, fence, p.FenceSHA256, p.Table); err != nil {
		return err
	}
	if err := nativeLANInstalledPlanStoreAt(tmpGuard, uid, guard, p.GuardSHA256, p.Table); err != nil {
		_ = os.Remove(tmpFence)
		return err
	}
	if err := os.Rename(tmpFence, fencePath); err != nil {
		_ = os.Remove(tmpFence)
		_ = os.Remove(tmpGuard)
		return err
	}
	if err := os.Rename(tmpGuard, guardPath); err != nil {
		return err
	}
	d, err := os.Open(dir)
	if err != nil {
		return err
	}
	defer d.Close()
	return d.Sync()
}
