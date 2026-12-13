//go:build boxweave_lab

package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"io"
	"os"
	"os/exec"
	"reflect"
	"regexp"
	"strconv"
	"strings"
	"syscall"
	"time"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"github.com/vanishs/boxweave/internal/install"
	"github.com/vanishs/boxweave/internal/state"
	"golang.org/x/term"
)

const unknownLabEnabled = true

const labEnrollmentPath = "/run/boxweave-unknown-lab-v1.json"
const labReviewDuration = 2 * time.Minute

var labHex = regexp.MustCompile("^[0-9a-f]{64}$")
var labID = regexp.MustCompile("^[0-9a-f]{32}$")
var labReason = regexp.MustCompile("^[A-Za-z0-9_.-]{1,64}$")

type labIdentity struct {
	Host, Binary, Manifest, Unit string
	Device, Inode                uint64
	UID                          uint32
}
type labReview struct {
	Version                                 int
	Entry                                   string
	Identity                                labIdentity
	Scope                                   state.LabFixtureScope
	NativeSHA256, Action, KeySHA256, Reason string
	IssuedNS                                int64
	ReviewSHA256                            string
}
type labEnrollment struct {
	Review     labReview
	EnrolledNS int64
}
type labWorkerInput struct {
	Identity labIdentity
	Entry    string
	Input    state.LabUnknownInput
}

func labHash(raw []byte) string { h := sha256.Sum256(raw); return hex.EncodeToString(h[:]) }
func labReviewDigest(r labReview) string {
	r.ReviewSHA256 = ""
	b, _ := json.Marshal(r)
	return labHash(b)
}
func validLabReview(r labReview, now int64) bool {
	return r.Version == 1 && labHex.MatchString(r.ReviewSHA256) &&
		r.ReviewSHA256 == labReviewDigest(r) && r.IssuedNS > 0 && r.IssuedNS <= now &&
		now-r.IssuedNS < int64(labReviewDuration)
}
func labIdentityFor(r maintenanceReport, uid int) (labIdentity, error) {
	var out labIdentity
	i, n := r.Installation, r.Native
	if r.Coverage != "BOUNDED_SOURCES_OBSERVED" || r.Database.State != "OBSERVED" ||
		r.Ledger == nil || r.Ledger.Project != r.Scope || i.Mode != "SCOPED_V2" ||
		i.Adapter != "EXACT_RUNNING_OBSERVER_BINARY" || i.Identity.StaticContract != "VERIFIED" ||
		i.Identity.RootProof != "VERIFIED" || i.Identity.ServiceUnit != "INACTIVE" ||
		i.Identity.GuardUnit != "ACTIVE" || i.Identity.LifecycleUnit != "ACTIVE" ||
		i.InstalledSHA256 != maintenanceSelfSHA() || i.InstalledCommit != commit || !regexp.MustCompile("^[0-9a-f]{40}$").MatchString(commit) ||
		n.Evidence.State != "OBSERVED" || n.OwnershipComparison != "OBSERVED" ||
		n.Unowned != 0 || len(n.OwnedUnverified) != 0 || n.ActiveOperations != 0 ||
		len(n.OwnedMatched) != len(r.Ledger.Boxes) || n.NativeCount != len(r.Ledger.Boxes) ||
		n.BoxACLReferences != "OBSERVED" || n.ForwardReferences != "OBSERVED" ||
		n.BridgeConfig != "RECORDED_PREIMAGE_MATCH" || n.BaseACLConfig != "RECORDED_PREIMAGE_MATCH" ||
		n.BridgeConsumers != "OWNED_REFERENCES_ONLY" {
		return out, errors.New("UNKNOWN_LAB_SCOPE_UNVERIFIED")
	}
	for _, b := range r.Ledger.Boxes {
		if n.OwnedPower[b.UUID] != "Stopped" {
			return out, errors.New("UNKNOWN_LAB_BOX_NOT_STOPPED")
		}
	}
	for _, v := range []string{i.InstalledSHA256, i.ManifestSHA256, i.UnitSHA256, r.LedgerSHA256, n.Evidence.SHA256} {
		if !labHex.MatchString(v) {
			return out, state.ErrInvalid
		}
	}
	m, e := os.ReadFile("/etc/machine-id")
	machine := strings.TrimSpace(string(m))
	if e != nil || !labID.MatchString(machine) {
		return out, state.ErrInvalid
	}
	var st syscall.Stat_t
	if e = syscall.Lstat(installedLedgerPath, &st); e != nil {
		return out, e
	}
	if st.Mode&syscall.S_IFMT != syscall.S_IFREG || st.Uid != uint32(uid) || st.Nlink != 1 || st.Mode&0777 != 0600 {
		return out, state.ErrInvalid
	}
	return labIdentity{labHash([]byte(machine)), i.InstalledSHA256, i.ManifestSHA256, i.UnitSHA256, uint64(st.Dev), st.Ino, st.Uid}, nil
}
func readLabEnrollment() (labEnrollment, string, error) {
	var v labEnrollment
	fd, e := syscall.Open(labEnrollmentPath, syscall.O_RDONLY|syscall.O_CLOEXEC|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if e != nil {
		return v, "", e
	}
	f := os.NewFile(uintptr(fd), labEnrollmentPath)
	defer f.Close()
	var st syscall.Stat_t
	if e = syscall.Fstat(fd, &st); e != nil {
		return v, "", e
	}
	if st.Uid != 0 || st.Nlink != 1 || st.Mode&syscall.S_IFMT != syscall.S_IFREG || st.Mode&0777 != 0600 || st.Size <= 0 || st.Size > reviewedInputMax {
		return v, "", state.ErrInvalid
	}
	raw, e := io.ReadAll(io.LimitReader(f, reviewedInputMax+1))
	if e != nil || int64(len(raw)) != st.Size || json.Unmarshal(raw, &v) != nil {
		return v, "", state.ErrInvalid
	}
	now := time.Now().UnixNano()
	if v.Review.Entry != "lab-unknown-enroll" || !validLabReview(v.Review, v.EnrolledNS) ||
		v.EnrolledNS > now || now-v.EnrolledNS >= int64(time.Hour) ||
		v.Review.Scope.EnrolledNS != 0 || v.Review.Scope.EnrollmentSHA256 != "" {
		return v, "", errors.New("UNKNOWN_LAB_ENROLLMENT_EXPIRED_OR_INVALID")
	}
	return v, labHash(raw), nil
}
func writeLabEnrollment(r labReview) error {
	v := labEnrollment{Review: r, EnrolledNS: time.Now().UnixNano()}
	if !validLabReview(r, v.EnrolledNS) {
		return state.ErrConflict
	}
	raw, e := json.Marshal(v)
	if e != nil {
		return e
	}
	f, e := os.OpenFile(labEnrollmentPath, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if e != nil {
		return e
	}
	defer f.Close()
	if _, e = f.Write(raw); e != nil {
		return e
	}
	if e = f.Sync(); e != nil {
		return e
	}
	dir, e := os.Open("/run")
	if e != nil {
		return e
	}
	defer dir.Close()
	return dir.Sync()
}
func labReviewFor(ctx context.Context, entry, project, actor, box, action, key, reason string, issued int64, uid int) (labReview, error) {
	var r labReview
	obs := collectMaintenance(ctx, fixedRecoveryArgs(project))
	identity, e := labIdentityFor(obs, uid)
	if e != nil {
		return r, e
	}
	scope := state.LabFixtureScope{Project: project, ActorID: actor, TokenID: actor, LedgerSHA256: obs.LedgerSHA256, BoxUUID: box}
	empty := entry == "lab-unknown-enroll"
	if empty {
		if _, e = os.Lstat(labEnrollmentPath); !errors.Is(e, os.ErrNotExist) {
			return r, errors.New("UNKNOWN_LAB_ENROLLMENT_ALREADY_EXISTS")
		}
	} else {
		enrollment, salt, e := readLabEnrollment()
		if e != nil {
			return r, e
		}
		if enrollment.Review.Identity != identity || enrollment.Review.Scope.Project != project || enrollment.Review.Scope.ActorID != actor {
			return r, state.ErrConflict
		}
		scope.EnrolledNS = enrollment.EnrolledNS
		scope.EnrollmentSHA256 = salt
		for _, b := range obs.Ledger.Boxes {
			if b.UUID == box {
				scope.CreateID = b.CreateOriginal
			}
		}
		if scope.CreateID == "" {
			return r, state.ErrNotFound
		}
	}
	snap, e := state.OpenDiagnosticSnapshot(ctx, installedLedgerPath)
	if e != nil {
		return r, e
	}
	e = snap.ReviewLabFixture(ctx, scope, empty)
	ce := snap.Close()
	if e != nil || ce != nil {
		return r, errors.Join(e, ce)
	}
	r = labReview{Version: 1, Entry: entry, Identity: identity, Scope: scope, NativeSHA256: obs.Native.Evidence.SHA256, Action: action, Reason: reason, IssuedNS: issued}
	if !empty {
		r.KeySHA256 = labHash([]byte(key))
	}
	r.ReviewSHA256 = labReviewDigest(r)
	return r, nil
}
func unknownLabCommand(command string, args []string) (bool, error) {
	switch command {
	case "lab-unknown-worker":
		if len(args) != 0 {
			return true, state.ErrInvalid
		}
		return true, labUnknownWorker()
	case "lab-unknown-enroll", "lab-unknown-inject", "lab-unknown-developer":
		return true, runLabUnknown(command, args)
	default:
		return false, nil
	}
}
func runLabUnknown(entry string, args []string) error {
	f := flag.NewFlagSet(entry, flag.ContinueOnError)
	plan := f.Bool("plan", false, "read-only exact fixture review")
	apply := f.Bool("apply", false, "apply the saved local review")
	approved := f.Bool("approve-local", false, "explicit local lab authorization")
	confirm := f.String("confirm-review-sha256", "", "exact saved review digest")
	project := f.String("project", "", "exact installed lab Project")
	actor := f.String("actor", "", "existing direct authorized lab actor ID")
	box := f.String("box", "", "exact enrolled Box UUID")
	action := f.String("action", "", "box_start, box_stop or box_restart (synthetic only)")
	key := f.String("key", "", "separate stable fixture idempotency key")
	reason := f.String("reason", "", "bounded safe synthetic reason code")
	if e := f.Parse(args); e != nil {
		return e
	}
	if os.Geteuid() != 0 || f.NArg() != 0 || *plan == *apply || !state.SafeDiagnosticProject(*project) ||
		!labID.MatchString(*actor) || (*apply && (!*approved || !labHex.MatchString(*confirm))) ||
		(*plan && (*approved || *confirm != "")) {
		return state.ErrInvalid
	}
	// Only the distinct developer adapter accepts this invocation-local
	// reason environment. Ordinary CLI/server operation is unaffected.
	if entry == "lab-unknown-developer" {
		if env := os.Getenv("UNKNOWN_REASON"); env != "" {
			if *reason != "" && *reason != env {
				return state.ErrConflict
			}
			*reason = env
		}
	}
	if entry == "lab-unknown-enroll" {
		if *box != "" || *action != "" || *key != "" || *reason != "" {
			return state.ErrInvalid
		}
	} else {
		if !labReason.MatchString(*reason) || len(*key) < 16 || len(*key) > 128 ||
			(*action != "box_start" && *action != "box_stop" && *action != "box_restart") {
			return state.ErrInvalid
		}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 100*time.Second)
	defer cancel()
	p := doctorInstallPlan(fixedRecoveryArgs(*project))
	uid, gid, e := install.ServiceIdentity(p)
	if e != nil || uid <= 0 || *project != "user-"+strconv.Itoa(uid) {
		return state.ErrInvalid
	}
	release, e := acquireMaintenanceLock()
	if e != nil {
		return e
	}
	defer release()
	if e = gcRecoveryFences(); e != nil {
		return e
	}
	ctx, releaseCold, e := install.EnterOfflineUnknownLab(ctx, p)
	if e != nil {
		return e
	}
	defer releaseCold()
	issued := time.Now().UnixNano()
	var saved labReview
	if *apply {
		if term.IsTerminal(int(os.Stdin.Fd())) {
			return state.ErrInvalid
		}
		if e = decodeReviewedInput(os.Stdin, &saved); e != nil {
			return e
		}
		if !validLabReview(saved, issued) || saved.ReviewSHA256 != *confirm || saved.Entry != entry {
			return state.ErrConflict
		}
		issued = saved.IssuedNS
	}
	fresh, e := labReviewFor(ctx, entry, *project, *actor, *box, *action, *key, *reason, issued, uid)
	if e != nil {
		return e
	}
	if *plan {
		return json.NewEncoder(os.Stdout).Encode(fresh)
	}
	if !reflect.DeepEqual(saved, fresh) || !validLabReview(saved, time.Now().UnixNano()) {
		return state.ErrConflict
	}
	if entry == "lab-unknown-enroll" {
		if e = writeLabEnrollment(fresh); e != nil {
			return e
		}
		return json.NewEncoder(os.Stdout).Encode(map[string]any{"verdict": "DISPOSABLE_LAB_ENROLLED", "project": *project, "review_sha256": fresh.ReviewSHA256})
	}
	rec, e := spawnLabUnknownWorker(ctx, uid, gid, labWorkerInput{Identity: fresh.Identity, Entry: entry, Input: state.LabUnknownInput{Scope: fresh.Scope, Action: *action, Key: *key, Reason: *reason}})
	if e != nil {
		return e
	}
	if rec.State != "UNKNOWN" || rec.NativeOperationID != "" || rec.ErrorClass != "SYNTHETIC_UNKNOWN_NO_DISPATCH" || rec.BoxUUID != *box {
		return state.ErrConflict
	}
	return json.NewEncoder(os.Stdout).Encode(map[string]any{"verdict": "SYNTHETIC_UNKNOWN_RECORDED", "operation": rec, "review_sha256": fresh.ReviewSHA256, "native_dispatched": false})
}
func spawnLabUnknownWorker(ctx context.Context, uid, gid int, q labWorkerInput) (state.Receipt, error) {
	var out state.Receipt
	pair, e := syscall.Socketpair(syscall.AF_UNIX, syscall.SOCK_STREAM|syscall.SOCK_CLOEXEC, 0)
	if e != nil {
		return out, e
	}
	parent := os.NewFile(uintptr(pair[0]), "unknown-lab-root")
	child := os.NewFile(uintptr(pair[1]), "unknown-lab-worker")
	defer parent.Close()
	defer child.Close()
	cmd := exec.CommandContext(ctx, "/proc/self/exe", "lab-unknown-worker")
	cmd.SysProcAttr = &syscall.SysProcAttr{Pdeathsig: syscall.SIGKILL, Credential: &syscall.Credential{Uid: uint32(uid), Gid: uint32(gid), Groups: []uint32{uint32(gid)}}}
	cmd.ExtraFiles = []*os.File{child}
	cmd.Env = []string{"PATH=/usr/bin:/bin", "HOME=" + hostlayout.V1HomeDir, "LANG=C"}
	cmd.Stderr = os.Stderr
	stdout, e := cmd.StdoutPipe()
	if e != nil {
		return out, e
	}
	if e = cmd.Start(); e != nil {
		return out, e
	}
	child.Close()
	if e = json.NewEncoder(parent).Encode(q); e != nil {
		cmd.Process.Kill()
		cmd.Wait()
		return out, e
	}
	_ = syscall.Shutdown(pair[0], syscall.SHUT_WR)
	if e = decodeReviewedInput(stdout, &out); e != nil {
		cmd.Process.Kill()
		cmd.Wait()
		return out, e
	}
	if e = cmd.Wait(); e != nil {
		return out, e
	}
	return out, nil
}
func labUnknownWorker() error {
	if os.Geteuid() == 0 {
		return state.ErrInvalid
	}
	peer, e := syscall.GetsockoptUcred(3, syscall.SOL_SOCKET, syscall.SO_PEERCRED)
	if e != nil || peer.Uid != 0 || peer.Pid <= 0 {
		return state.ErrInvalid
	}
	f := os.NewFile(3, "unknown-lab-root")
	if f == nil {
		return state.ErrInvalid
	}
	defer f.Close()
	var q labWorkerInput
	if e = decodeReviewedInput(f, &q); e != nil {
		return e
	}
	if q.Entry != "lab-unknown-inject" && q.Entry != "lab-unknown-developer" {
		return state.ErrInvalid
	}
	project := "user-" + strconv.Itoa(os.Geteuid())
	p := doctorInstallPlan(fixedRecoveryArgs(project))
	uid, _, e := install.ServiceIdentity(p)
	if e != nil || uid != os.Geteuid() || q.Input.Scope.Project != project {
		return state.ErrInvalid
	}
	if e = gcRecoveryFences(); e != nil {
		return e
	}
	if e = install.CheckForwardFence(); e != nil {
		return e
	}
	// Root's enrolled installed ledger inode remains the worker's exact
	// target. The state writer also repeats the reviewed ledger digest.
	sameLedger := func() bool {
		var st syscall.Stat_t
		return syscall.Lstat(installedLedgerPath, &st) == nil &&
			st.Mode&syscall.S_IFMT == syscall.S_IFREG && st.Mode&0777 == 0600 &&
			st.Nlink == 1 && st.Uid == q.Identity.UID && st.Uid == uint32(uid) &&
			uint64(st.Dev) == q.Identity.Device && st.Ino == q.Identity.Inode &&
			maintenanceSelfSHA() == q.Identity.Binary
	}
	if !sameLedger() {
		return state.ErrConflict
	}
	s, e := state.OpenExistingRecovery(installedLedgerPath)
	if e != nil {
		return e
	}
	defer s.Close()
	if !sameLedger() {
		return state.ErrConflict
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	var rec state.Receipt
	if q.Entry == "lab-unknown-developer" {
		rec, e = s.InjectLabDeveloperUnknown(ctx, q.Input)
	} else {
		rec, e = s.InjectLabCLIUnknown(ctx, q.Input)
	}
	if e != nil {
		return e
	}
	return json.NewEncoder(os.Stdout).Encode(rec)
}
