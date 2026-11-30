package install

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"syscall"

	"github.com/vanishs/boxweave/internal/state"
	"golang.org/x/sys/unix"
)

func forwardLedger(ctx context.Context, p Plan, cold bool) (state.MaintenanceLedger, string, error) {
	var zero state.MaintenanceLedger
	s, err := state.OpenDiagnosticSnapshot(ctx, filepath.Join(p.StateDir, "ledger.sqlite"))
	if err != nil {
		return zero, "", err
	}
	defer s.Close()
	if cold && s.Capture != "SQLITE_EXCLUSIVE_COLD_COPY" {
		return zero, "", errors.New("UPGRADE_COLD_LEDGER_REQUIRED")
	}
	l, err := s.ReadScopedMaintenanceLedger(ctx, p.Project)
	// Claims are durable history, not a count of live locks. The exact
	// original states and claim lineage are verified by ForwardUpgradeDigest.
	if err != nil || len(l.Originals) != 0 || l.ForeignRows != 0 ||
		l.OrphanBindings != 0 || l.OrphanFences != 0 || len(l.LegacyPending) != 0 || len(l.LegacyCompactions) != 0 {
		return zero, "", errors.New("UPGRADE_LEDGER_UNSETTLED_OR_SCOPE_UNVERIFIED")
	}
	digest, err := s.ForwardUpgradeDigest(ctx)
	return l, digest, err
}

// Independent native read: no guest exec, native write, restart or repair.
// Existing full scoped lifecycle verifier proves exact owner and ACL policy;
// maintenance observation double-reads native topology and Forward references.
func forwardNative(ctx context.Context, p Plan, l state.MaintenanceLedger) (string, error) {
	incus := diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState", "MainPID")
	guard := diagnosticSystemd(ctx, scopedGuardUnitName, "LoadState", "ActiveState", "ActiveEnterTimestampMonotonic")
	if diagnosticUnitState(incus) != "ACTIVE" || diagnosticUnitState(guard) != "ACTIVE" || incus["MainPID"] == "0" ||
		incus["MainPID"] == "" || guard["ActiveEnterTimestampMonotonic"] == "" {
		return "", errors.New("UPGRADE_NATIVE_OR_GUARD_INACTIVE")
	}
	r, _, err := nativePeerFreshVerifiedPlan()
	if err != nil || r.Project != p.Project || nativePeerFreshQuarantineReceipt(r) != nil {
		return "", errors.New("UPGRADE_NATIVE_ROOT_SCOPE_UNVERIFIED")
	}
	if _, err = nativePeerFreshGuardCurrent(ctx, r.Project, r.Bridge); err != nil {
		return "", err
	}
	pre, err := scopedRetirementPreimageRead(r)
	if err != nil {
		return "", err
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return "", err
	}
	c = c.UseProject("default")
	_, _, nw, err := nativePeerFreshQuarantineRead(ctx, c, r, "")
	if err != nil {
		return "", err
	}
	db, err := state.OpenNetworkAuditReadOnly(filepath.Join(p.StateDir, "ledger.sqlite"))
	if err != nil {
		return "", err
	}
	err = nativeScopedLifecycleInventory(ctx, c, db, r, nw, "", "", "")
	ce := db.Close()
	if err != nil || ce != nil {
		return "", errors.Join(err, ce)
	}
	i := MaintenanceInstallation{Adapter: "EXACT_RUNNING_OBSERVER_BINARY", Mode: "SCOPED_V2", Preimage: me("OBSERVED", ""),
		bridge: r.Bridge, acl: pre.Quarantine.Name, beforeProject: pre.BeforeProject, afterProject: pre.AfterProject,
		beforeProfile: pre.BeforeProfile, afterProfile: pre.AfterProfile, bridgePut: &pre.Bridge}
	q := pre.Quarantine.NetworkACLPut
	i.aclPut = &q
	n := ObserveMaintenanceNative(ctx, p, i, &l)
	if n.Evidence.State != "OBSERVED" || n.ActiveOperations != 0 || n.Unowned != 0 || len(n.OwnedUnverified) != 0 ||
		len(n.OwnedMatched) != len(l.Boxes) || n.ProjectConfig != "AFTER" || n.ProfileConfig != "AFTER" ||
		n.BridgeConfig != "RECORDED_PREIMAGE_MATCH" || n.BridgeConsumers != "OWNED_REFERENCES_ONLY" ||
		n.BaseACLConfig != "RECORDED_PREIMAGE_MATCH" || n.BoxACLReferences != "OBSERVED" || n.ForwardReferences != "OBSERVED" {
		return "", errors.New("UPGRADE_NATIVE_WITNESS_UNVERIFIED")
	}
	// Identity continuity for already-running guests, not merely names.
	pids := map[string]int64{}
	for _, b := range l.Boxes {
		s, _, e := c.UseProject(p.Project).GetInstanceState(b.Name)
		if e != nil || s == nil {
			return "", errors.New("UPGRADE_INSTANCE_STATE_UNVERIFIED")
		}
		pids[b.UUID] = s.Pid
	}
	return nativePrepareStateDigest("forward-native-v1", n.Evidence.SHA256, incus["MainPID"],
		guard["ActiveEnterTimestampMonotonic"], pids), nil
}

// Preserve actual private external files, inode identity and root originals.
// SQLite main/WAL are represented by the logical validated snapshot instead;
// shm is transient, and the manifest is separately bound by the receipt.
func forwardFiles(ctx context.Context, p Plan) (string, error) {
	uid, _, err := ServiceIdentity(p)
	if err != nil {
		return "", err
	}
	h := sha256.New()
	for _, root := range []struct {
		path string
		uid  uint32
	}{{p.StateDir, uint32(uid)}, {nativePeerFreshJournalDir, 0}} {
		err = filepath.WalkDir(root.path, func(path string, entry os.DirEntry, e error) error {
			if e != nil {
				return e
			}
			if ctx.Err() != nil {
				return ctx.Err()
			}
			rel, e := filepath.Rel(root.path, path)
			if e != nil {
				return e
			}
			if root.path == p.StateDir && (rel == "install-manifest.json" || rel == "ledger.sqlite-wal" ||
				rel == "ledger.sqlite-shm" || rel == "ledger.sqlite.serve.lock") {
				return nil
			}
			info, e := entry.Info()
			if e != nil {
				return e
			}
			st, ok := info.Sys().(*syscall.Stat_t)
			if !ok || st.Uid != root.uid || info.Mode()&0077 != 0 ||
				!info.IsDir() && (!info.Mode().IsRegular() || st.Nlink != 1) {
				return errors.New("UPGRADE_EXTERNAL_STATE_UNVERIFIED")
			}
			fmt.Fprintf(h, "%s\x00%s\x00%d/%d/%d/%d/%d\n", root.path, rel, st.Dev, st.Ino, st.Uid, st.Gid, st.Mode)
			if info.IsDir() || root.path == p.StateDir && rel == "ledger.sqlite" {
				return nil
			}
			fd, e := unix.Open(path, unix.O_RDONLY|unix.O_CLOEXEC|unix.O_NOFOLLOW|unix.O_NONBLOCK, 0)
			if e != nil {
				return e
			}
			f := os.NewFile(uintptr(fd), path)
			defer f.Close()
			a, e := f.Stat()
			if e != nil || !os.SameFile(info, a) {
				return errors.New("UPGRADE_EXTERNAL_STATE_CHANGED")
			}
			fmt.Fprintln(h, a.Size())
			if _, e = io.Copy(h, f); e != nil {
				return e
			}
			b, e := f.Stat()
			after, ae := os.Lstat(path)
			if e != nil || ae != nil || !os.SameFile(a, b) || !os.SameFile(a, after) ||
				a.Size() != b.Size() || !a.ModTime().Equal(b.ModTime()) || a.Mode() != b.Mode() {
				return errors.New("UPGRADE_EXTERNAL_STATE_CHANGED")
			}
			fmt.Fprintln(h)
			return nil
		})
		if err != nil {
			return "", err
		}
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

func forwardHelperIdentity(ctx context.Context, digest string) error {
	p := diagnosticSystemd(ctx, scopedLifecycleUnitName, "LoadState", "ActiveState", "MainPID")
	n, err := strconv.Atoi(p["MainPID"])
	if err != nil || n < 2 || diagnosticUnitState(p) != "ACTIVE" {
		return errors.New("UPGRADE_HELPER_INACTIVE")
	}
	path := filepath.Join("/proc", strconv.Itoa(n))
	st, err := os.Stat(path)
	if err != nil {
		return err
	}
	owner, ok := st.Sys().(*syscall.Stat_t)
	hash, err := sha(filepath.Join(path, "exe"))
	if !ok || owner.Uid != 0 || err != nil || hash != digest {
		return errors.New("UPGRADE_HELPER_IDENTITY_MISMATCH")
	}
	return nil
}
