package install

import (
	"context"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"syscall"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"github.com/vanishs/boxweave/internal/state"
	"golang.org/x/sys/unix"
)

// The coordinator already holds both locks on gate. Passing the same open
// file description keeps them held until the worker exits even if the
// coordinator dies after dispatch. No new lock file or public SQL surface.
func runForwardSchemaWorker(ctx context.Context, p Plan, r ForwardUpgradeReceipt, gate *os.File) error {
	if os.Geteuid() != 0 || gate == nil || r.Phase != "MIGRATING" || len(r.Review.SchemaRoute) != 1 {
		return state.ErrInvalid
	}
	if err := validateForwardReceipt(r); err != nil {
		return err
	}
	if err := forwardOriginal(p, r, r.Review.ReviewSHA256); err != nil {
		return err
	}
	if err := scopedRetirementInactive(ctx, serviceName, scopedLifecycleUnitName); err != nil {
		return err
	}
	uid, gid, err := ServiceIdentity(p)
	if err != nil || uid <= 0 {
		return state.ErrInvalid
	}
	pair, err := unix.Socketpair(unix.AF_UNIX, unix.SOCK_STREAM|unix.SOCK_CLOEXEC, 0)
	if err != nil {
		return err
	}
	parent := os.NewFile(uintptr(pair[0]), "forward-migration-parent")
	child := os.NewFile(uintptr(pair[1]), "forward-migration-child")
	defer parent.Close()
	defer child.Close()
	// The wrapper executes a root-private 0500 temporary coordinator.
	// After switching UID, /proc/self/exe cannot execute those bytes.
	// Only the already-published, digest-verified root-owned 0555
	// candidate is executable by the service actor.
	if present, e := forwardStagedCandidateState(r.Review.Target.SHA256); e != nil || !present {
		return errors.New("UPGRADE_ORIGINAL_STAGED_CANDIDATE_UNVERIFIED")
	}
	executable := forwardCandidatePath
	if r.Review.Transition == "DOWNGRADE" {
		if err := verifyForwardDowngradeSource(r); err != nil {
			return err
		}
		executable = forwardDowngradeSourcePath
	}
	cmd := forwardSchemaWorkerCommandFor(ctx, executable, uid, gid, child, gate)
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("UPGRADE_SCHEMA_WORKER_UNACKNOWLEDGED: %w", err)
	}
	return nil
}

func forwardSchemaWorkerCommand(ctx context.Context, uid, gid int, child, gate *os.File) *exec.Cmd {
	return forwardSchemaWorkerCommandFor(ctx, forwardCandidatePath, uid, gid, child, gate)
}

func forwardSchemaWorkerCommandFor(ctx context.Context, executable string, uid, gid int, child, gate *os.File) *exec.Cmd {
	cmd := exec.CommandContext(ctx, executable, "forward-schema-worker")
	cmd.SysProcAttr = &syscall.SysProcAttr{Pdeathsig: syscall.SIGKILL, Credential: &syscall.Credential{Uid: uint32(uid), Gid: uint32(gid), Groups: []uint32{uint32(gid)}}}
	cmd.ExtraFiles = []*os.File{child, gate}
	cmd.Env = []string{"PATH=/usr/bin:/bin", "HOME=" + hostlayout.V1HomeDir, "LANG=C"}
	return cmd
}

// Check a genuinely inherited, already-exclusive gate. A separate open
// description must observe both locks as conflicting; the inherited
// description must be the same inode and own the locks. Do not unlock or
// replace the gate. A root-origin socketpair is mandatory independently.
func verifyForwardSchemaWorkerGate(gate *os.File) error {
	if gate == nil {
		return state.ErrInvalid
	}
	other, err := openForwardGate(false)
	if err != nil {
		return err
	}
	defer other.Close()
	return verifyInheritedForwardSchemaGate(gate, other)
}

func verifyInheritedForwardSchemaGate(gate, other *os.File) error {
	if gate == nil || other == nil {
		return state.ErrInvalid
	}
	a, e := gate.Stat()
	b, be := other.Stat()
	if e != nil || be != nil || !os.SameFile(a, b) {
		return state.ErrInvalid
	}
	if err := unix.Flock(int(other.Fd()), unix.LOCK_SH|unix.LOCK_NB); !errors.Is(err, unix.EWOULDBLOCK) {
		return state.ErrInvalid
	}
	if err := forwardRequestLock(other, false); !errors.Is(err, unix.EAGAIN) && !errors.Is(err, unix.EACCES) {
		return state.ErrInvalid
	}
	if err := unix.Flock(int(gate.Fd()), unix.LOCK_EX|unix.LOCK_NB); err != nil {
		return state.ErrInvalid
	}
	if err := forwardRequestLock(gate, true); err != nil {
		return state.ErrInvalid
	}
	return nil
}

// ForwardSchemaWorker is a private subprocess entry, not an operator
// command. It accepts no arguments, paths, SQL, or request body. Root's
// durable exact receipt and inherited gate are the only migration input.
func ForwardSchemaWorker(ctx context.Context) error {
	if os.Geteuid() == 0 {
		return state.ErrInvalid
	}
	peer, err := unix.GetsockoptUcred(3, unix.SOL_SOCKET, unix.SO_PEERCRED)
	if err != nil || peer.Uid != 0 || peer.Pid <= 1 || int(peer.Pid) != os.Getppid() {
		return state.ErrInvalid
	}
	root := os.NewFile(3, "forward-schema-root")
	gate := os.NewFile(4, "forward-schema-gate")
	defer root.Close()
	defer gate.Close()
	if err := verifyForwardSchemaWorkerGate(gate); err != nil {
		return err
	}
	if err := errors.Join(CheckScopedGuardDegraded(), CheckScopedRetirementFence(), CheckScopedDrainFence(), CheckOfflineRetirementFence()); err != nil {
		return err
	}
	r, err := readForwardReceipt()
	if err != nil || r.Phase != "MIGRATING" || len(r.Review.SchemaRoute) != 1 {
		return state.ErrInvalid
	}
	m := r.SourceManifest
	p := Plan{User: m.ServiceUser, Project: m.Project, Version: m.Version, StateDir: m.StateDir, BinaryPath: m.BinaryPath, UnitPath: "/etc/systemd/system/boxweave.service", Socket: m.Socket}
	uid, gid, err := ServiceIdentity(p)
	if err != nil || uid != os.Geteuid() || gid != os.Getegid() || p.Project != fmt.Sprintf("user-%d", uid) || !fixedMaintenancePlan(p, hostlayout.V1Ledger) {
		return state.ErrInvalid
	}
	host, err := migrationHostDigest()
	if err != nil || host != r.Review.HostSHA256 {
		return state.ErrInvalid
	}
	self, err := sha("/proc/self/exe")
	if err != nil || self != forwardCoordinatorDigest(r.Review.Source, r.Review.Target) {
		return state.ErrInvalid
	}
	var seals []state.LocalOriginalSeal
	for _, local := range r.Review.RetainedLocal {
		seals = append(seals, state.LocalOriginalSeal{ID: local.ID, SHA256: local.LedgerSHA256})
	}
	return state.ApplyForwardSchemaMigration(ctx, r.Review.SchemaRoute[0], r.LedgerSHA256, seals...)
}
