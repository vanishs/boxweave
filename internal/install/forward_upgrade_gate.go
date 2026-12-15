package install

import (
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"time"

	"golang.org/x/sys/unix"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

const forwardGatePath = "/run/lock/boxweave-forward-v1.lock"
const forwardFencePath = hostlayout.V2ForwardFence
const forwardCandidatePath = hostlayout.V2ForwardCandidate

var errForwardBusy = errors.New("FORWARD_UPGRADE_IN_PROGRESS: review upgrade-status and resume exact original")

func CheckForwardFence() error {
	for _, path := range []string{hostlayout.V1ForwardFence, forwardFencePath} {
		if _, err := os.Lstat(path); !errors.Is(err, os.ErrNotExist) {
			return errForwardBusy
		}
	}
	return nil
}

func openForwardGate(write bool) (*os.File, error) {
	flags := unix.O_RDONLY
	if write {
		flags = unix.O_RDWR
	}
	fd, err := unix.Open(forwardGatePath, flags|unix.O_CLOEXEC|unix.O_NOFOLLOW|unix.O_NONBLOCK, 0)
	if err != nil {
		return nil, err
	}
	f := os.NewFile(uintptr(fd), forwardGatePath)
	var st unix.Stat_t
	if unix.Fstat(fd, &st) != nil || st.Mode&unix.S_IFMT != unix.S_IFREG ||
		st.Mode&0777 != 0644 || st.Uid != 0 || st.Nlink != 1 {
		f.Close()
		return nil, errors.New("UPGRADE_UNTRUSTED_COORDINATION_INODE")
	}
	return f, nil
}

func ensureForwardGate() error {
	if os.Geteuid() != 0 {
		return errors.New("local root required for forward gate")
	}
	fd, err := unix.Open(forwardGatePath, unix.O_RDWR|unix.O_CREAT|unix.O_EXCL|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0644)
	if err == nil {
		if err = unix.Fchmod(fd, 0644); err == nil {
			err = unix.Fsync(fd)
		}
		_ = unix.Close(fd)
		if err != nil {
			return err
		}
	} else if !errors.Is(err, unix.EEXIST) {
		return err
	}
	f, err := openForwardGate(false)
	if err == nil {
		err = f.Close()
	}
	return err
}

// Every installed state/native writer (including private CLI workers and
// the separate Root lifecycle process) holds a shared lifetime flock. The
// coordinator takes its exclusive counterpart only after stopping services.
// A separate OFD byte lock covers HTTP requests and periodic retention work;
// it can drain those requests while the service lifetime lock is still held.
func AcquireForwardCommand(command string) (func(), error) {
	// A verified no-grant degraded boot is permission for Incus startup,
	// not BoxWeave mutation admission or an upgrade/recovery approval.
	switch command {
	case "build-info", "doctor", "doctor-native-worker", "native-scoped-guard-boot", "upgrade-status":
	default:
		if err := CheckScopedGuardDegraded(); err != nil {
			return nil, err
		}
	}
	noop := func() {}
	switch command {
	case "build-info", "doctor", "doctor-native-worker", "native-scoped-guard-boot",
		"forward-schema-worker", "upgrade-plan", "upgrade-apply", "upgrade-resume", "upgrade-status", "upgrade-cancel-before-activation":
		return noop, nil
	}
	f, err := openForwardGate(false)
	if errors.Is(err, os.ErrNotExist) {
		if CheckForwardFence() != nil {
			return nil, errForwardBusy
		}
		exe, e := os.Readlink("/proc/self/exe")
		if e != nil || exe == "/usr/local/bin/boxweave" {
			return nil, errors.New("UPGRADE_COORDINATION_GATE_MISSING")
		}
		return noop, nil // developer/old-baseline observations, not upgrade authority.
	}
	if err != nil {
		return nil, err
	}
	if err = unix.Flock(int(f.Fd()), unix.LOCK_SH|unix.LOCK_NB); err != nil {
		f.Close()
		return nil, errForwardBusy
	}
	if CheckForwardFence() != nil {
		if command != "serve" && command != "native-scoped-lifecycle-serve" {
			f.Close()
			return nil, errForwardBusy
		}
		if _, e := readForwardStartingAdmission(); e != nil {
			f.Close()
			return nil, errForwardBusy
		}
	}
	return func() { _ = f.Close() }, nil
}

func forwardRequestLock(f *os.File, write bool) error {
	kind := int16(unix.F_RDLCK)
	if write {
		kind = unix.F_WRLCK
	}
	return unix.FcntlFlock(f.Fd(), unix.F_OFD_SETLK,
		&unix.Flock_t{Type: kind, Whence: io.SeekStart, Start: 0, Len: 1})
}

// A reviewed remote handoff has already returned its durable receipt.
// Wait only for competing request-byte readers; never retry native work.
// The caller holds the existing maintenance lock, excluding upgrade writers.
func waitReviewedRequestGate(ctx context.Context, f *os.File) error {
	ctx, cancel := context.WithTimeout(ctx, 25*time.Second)
	defer cancel()
	tick := time.NewTicker(50 * time.Millisecond)
	defer tick.Stop()
	for {
		if err := ctx.Err(); err != nil {
			return err
		}
		err := forwardRequestLock(f, true)
		if err == nil {
			return nil
		}
		if !errors.Is(err, unix.EAGAIN) && !errors.Is(err, unix.EACCES) {
			return err
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-tick.C:
		}
	}
}

func AcquireForwardRequest() (func(), error) {
	if err := CheckScopedGuardDegraded(); err != nil {
		return nil, err
	}
	f, err := openForwardGate(false)
	if errors.Is(err, os.ErrNotExist) {
		exe, e := os.Readlink("/proc/self/exe")
		if e != nil || exe == "/usr/local/bin/boxweave" {
			return nil, errors.New("UPGRADE_COORDINATION_GATE_MISSING")
		}
		return func() {}, CheckForwardFence()
	}
	if err != nil {
		return nil, err
	}
	if err = forwardRequestLock(f, false); err != nil || CheckForwardFence() != nil {
		f.Close()
		return nil, errForwardBusy
	}
	return func() { _ = f.Close() }, nil
}

// Defer retention whenever an admission fence exists. A malformed fence is
// never permission to run normal startup recovery.
func ForwardStarting() bool {
	return CheckForwardFence() != nil
}

// The exact target must not deserialize a future migration body in order
// to start. Independently bind local scope, process bytes and target manifest.
func readForwardStartingAdmission() (forwardAdmissionV1, error) {
	var zero forwardAdmissionV1
	if forwardLayoutOriginalPresent() {
		return zero, errForwardBusy
	}
	e, err := readForwardAdmissionPath(forwardFencePath)
	if err != nil {
		return zero, err
	}
	h := e.Admission
	host, err := migrationHostDigest()
	if err != nil {
		return zero, err
	}
	exe, err := os.Readlink("/proc/self/exe")
	if err != nil || exe != "/usr/local/bin/boxweave" {
		return zero, errForwardBusy
	}
	self, err := sha("/proc/self/exe")
	if err != nil {
		return zero, err
	}
	p := Plan{User: "boxweave", Version: "maintenance", Project: h.Project,
		StateDir: hostlayout.V2StateDir, BinaryPath: "/usr/local/bin/boxweave",
		UnitPath: "/etc/systemd/system/boxweave.service", Socket: "/var/lib/incus/unix.socket.user"}
	uid, _, err := ServiceIdentity(p)
	if err != nil || p.Project != fmt.Sprintf("user-%d", uid) {
		return zero, errForwardBusy
	}
	manifest, _, err := diagnosticReadFile(manifestPath(p), uint32(uid), true, 65536)
	if err != nil || !h.permitsStartup(host, p.Project, self, diagnosticHash(manifest), ForwardStateSchema, hostlayout.LayoutV2) {
		return zero, errForwardBusy
	}
	return h, nil
}

// Even an exact target executable may only start the fixed installed service
// while the original activation is fenced; no alternate DB or listener.
func CheckForwardStartingServe(db, project, socket, listener string) error {
	if CheckForwardFence() == nil {
		return nil
	}
	h, err := readForwardStartingAdmission()
	if err != nil || db != hostlayout.V2Ledger ||
		project != h.Project || socket != "/var/lib/incus/unix.socket.user" ||
		listener != "127.0.0.1:18650" {
		return errForwardBusy
	}
	return nil
}
