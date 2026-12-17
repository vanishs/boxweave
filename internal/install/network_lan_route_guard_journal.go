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
	"strings"
	"syscall"

	"golang.org/x/sys/unix"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

// Proposed root-only stage journal for LAN route guard writes. Not wired to
// MCP, installer or the installed Root Helper.
const nativeLANRouteGuardRootJournalDir = hostlayout.V2NativeLANRouteGuard

type nativeLANRouteGuardJournalScope struct {
	OriginalID      string                     `json:"original_id"`
	Project         string                     `json:"project"`
	Bridge          string                     `json:"bridge"`
	PolicyIdentity  nativeEgressPolicyIdentity `json:"policy_identity"`
	InventoryDigest string                     `json:"inventory_digest"`
	ReviewDigest    string                     `json:"review_digest"`
	FenceSHA256     string                     `json:"fence_sha256"`
	GuardSHA256     string                     `json:"guard_sha256"`
}

type nativeLANRouteGuardWriteOutcome struct {
	Attempted     bool   `json:"attempted"`
	FenceVerified bool   `json:"fence_verified"`
	GuardVerified bool   `json:"guard_verified"`
	FencePlanSHA  string `json:"fence_plan_sha"`
	GuardPlanSHA  string `json:"guard_plan_sha"`
}

type nativeLANRouteGuardJournal struct {
	Schema  int                             `json:"schema"`
	Status  string                          `json:"status"`
	Scope   nativeLANRouteGuardJournalScope `json:"scope"`
	Outcome nativeLANRouteGuardWriteOutcome `json:"outcome"`
}

type nativeLANRouteGuardJournalReceipt struct {
	Status            string
	OriginalID        string
	GuardStepVerified bool
	NativeAttempted   bool
	FenceSHA256       string
	GuardSHA256       string
}

func nativeLANRouteGuardOriginalIDValid(original string) error {
	if len(original) != 32 {
		return errors.New("LAN route guard requires exact 32-character original ID")
	}
	for _, c := range original {
		if (c < '0' || c > '9') && (c < 'a' || c > 'f') {
			return errors.New("LAN route guard original ID is not canonical lowercase hex")
		}
	}
	return nil
}

func nativeLANRouteGuardScopeValid(s nativeLANRouteGuardJournalScope) error {
	if err := nativeLANRouteGuardOriginalIDValid(s.OriginalID); err != nil {
		return err
	}
	if !strings.HasPrefix(s.Project, "user-") ||
		!safePrereqName.MatchString(s.Project) ||
		!safePrereqName.MatchString(s.Bridge) ||
		s.PolicyIdentity != nativeEgressPolicyTopologyLANV1 {
		return errors.New("unsafe LAN route guard project/bridge or policy identity")
	}
	for _, digest := range []string{s.InventoryDigest, s.ReviewDigest, s.FenceSHA256, s.GuardSHA256} {
		if !nativePeerGuardSHA256Valid(digest) {
			return errors.New("missing or untrusted LAN route guard digest")
		}
	}
	if s.FenceSHA256 == s.GuardSHA256 {
		return errors.New("LAN route guard original has no fence-to-guard digest delta")
	}
	return nil
}

func nativeLANRouteGuardJournalPathAt(dir, original string) (string, error) {
	if err := nativeLANRouteGuardOriginalIDValid(original); err != nil {
		return "", err
	}
	return filepath.Join(dir, original+".json"), nil
}

func nativeLANRouteGuardJournalPrepareAt(dir string, uid uint32) error {
	if dir == "" || !filepath.IsAbs(dir) || filepath.Clean(dir) != dir {
		return errors.New("unsafe LAN route guard journal directory")
	}
	if err := os.Mkdir(dir, 0700); err != nil && !errors.Is(err, os.ErrExist) {
		return err
	}
	st, err := os.Lstat(dir)
	if err != nil || !st.IsDir() || st.Mode().Perm() != 0700 || st.Mode()&os.ModeSymlink != 0 {
		return errors.New("LAN route guard journal directory not exclusive and private")
	}
	stat, ok := st.Sys().(*syscall.Stat_t)
	if !ok || stat.Uid != uid {
		return errors.New("LAN route guard journal directory ownership mismatch")
	}
	p, err := os.Open(filepath.Dir(dir))
	if err != nil {
		return err
	}
	defer p.Close()
	return p.Sync()
}

func nativeLANRouteGuardJournalIntentAt(dir string, uid uint32, j nativeLANRouteGuardJournal) error {
	if j.Schema != 1 || j.Status != "DISPATCH_UNKNOWN" ||
		nativeLANRouteGuardScopeValid(j.Scope) != nil ||
		j.Outcome.Attempted || j.Outcome.FenceVerified || j.Outcome.GuardVerified {
		return errors.New("invalid exact LAN route guard original intent")
	}
	if err := nativeLANRouteGuardJournalPrepareAt(dir, uid); err != nil {
		return err
	}
	path, err := nativeLANRouteGuardJournalPathAt(dir, j.Scope.OriginalID)
	if err != nil {
		return err
	}
	content, err := json.Marshal(j)
	if err != nil {
		return err
	}
	content = append(content, '\n')
	fd, err := unix.Open(path, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0600)
	if err != nil {
		return fmt.Errorf("LAN route guard original already used or inaccessible: %w", err)
	}
	f := os.NewFile(uintptr(fd), path)
	_, err = f.Write(content)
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
	return d.Sync()
}

func nativeLANRouteGuardJournalLoadAt(dir string, uid uint32, original string) (nativeLANRouteGuardJournal, error) {
	var j nativeLANRouteGuardJournal
	path, err := nativeLANRouteGuardJournalPathAt(dir, original)
	if err != nil {
		return j, err
	}
	st, err := os.Lstat(path)
	if err != nil {
		return j, err
	}
	stat, ok := st.Sys().(*syscall.Stat_t)
	if !ok || !st.Mode().IsRegular() || st.Mode().Perm() != 0600 ||
		st.Mode()&os.ModeSymlink != 0 || stat.Uid != uid || stat.Nlink != 1 {
		return j, errors.New("LAN route guard journal inode owner/mode/links unverified")
	}
	f, err := os.Open(path)
	if err != nil {
		return j, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(data) > 65536 {
		return j, errors.New("LAN route guard journal content untrusted or oversized")
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&j); err != nil {
		return j, err
	}
	var extra any
	if err := decoder.Decode(&extra); err != io.EOF {
		return j, errors.New("LAN route guard journal contains trailing data")
	}
	if j.Schema != 1 || j.Scope.OriginalID != original ||
		nativeLANRouteGuardScopeValid(j.Scope) != nil ||
		(j.Status != "DISPATCH_UNKNOWN" && j.Status != "GUARD_STEP_KERNEL_VERIFIED") {
		return j, errors.New("unrecognized or mismatched LAN route guard journal")
	}
	if j.Status == "DISPATCH_UNKNOWN" {
		if j.Outcome.Attempted || j.Outcome.FenceVerified || j.Outcome.GuardVerified {
			return j, errors.New("unexpected claimed complete effect in UNKNOWN LAN intent")
		}
	} else if !j.Outcome.Attempted || !j.Outcome.FenceVerified || !j.Outcome.GuardVerified ||
		j.Outcome.FencePlanSHA != j.Scope.FenceSHA256 ||
		j.Outcome.GuardPlanSHA != j.Scope.GuardSHA256 {
		return j, errors.New("LAN route guard journal claims incomplete kernel step")
	}
	return j, nil
}

func nativeLANRouteGuardJournalCommitAt(dir string, uid uint32,
	initial nativeLANRouteGuardJournal, outcome nativeLANRouteGuardWriteOutcome) error {
	previous, err := nativeLANRouteGuardJournalLoadAt(dir, uid, initial.Scope.OriginalID)
	if err != nil {
		return err
	}
	if !reflect.DeepEqual(previous, initial) || previous.Status != "DISPATCH_UNKNOWN" ||
		!outcome.Attempted || !outcome.FenceVerified || !outcome.GuardVerified ||
		outcome.FencePlanSHA != initial.Scope.FenceSHA256 ||
		outcome.GuardPlanSHA != initial.Scope.GuardSHA256 {
		return errors.New("LAN route guard kernel step or original preimage unverified")
	}
	verified := initial
	verified.Status = "GUARD_STEP_KERNEL_VERIFIED"
	verified.Outcome = outcome
	data, err := json.Marshal(verified)
	if err != nil {
		return err
	}
	data = append(data, '\n')
	path, err := nativeLANRouteGuardJournalPathAt(dir, initial.Scope.OriginalID)
	if err != nil {
		return err
	}
	if err := atomicWrite(path, data, 0600); err != nil {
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
	actual, err := nativeLANRouteGuardJournalLoadAt(dir, uid, initial.Scope.OriginalID)
	if err != nil || !reflect.DeepEqual(actual, verified) {
		return errors.New("LAN route guard completed step durable readback mismatch")
	}
	return nil
}

func nativeLANRouteGuardJournalOnce(ctx context.Context, dir string, uid uint32,
	s nativeLANRouteGuardJournalScope, effect func(context.Context) (nativeLANRouteGuardWriteOutcome, error),
	beforeCommit func() error) (nativeLANRouteGuardJournalReceipt, error) {
	receipt := nativeLANRouteGuardJournalReceipt{
		Status: "NOT_DISPATCHED", OriginalID: s.OriginalID,
		FenceSHA256: s.FenceSHA256, GuardSHA256: s.GuardSHA256,
	}
	if effect == nil || nativeLANRouteGuardScopeValid(s) != nil {
		return receipt, errors.New("unapproved LAN route guard journal original or missing bounded effect")
	}
	if err := ctx.Err(); err != nil {
		return receipt, err
	}
	initial := nativeLANRouteGuardJournal{Schema: 1, Status: "DISPATCH_UNKNOWN", Scope: s}
	if err := nativeLANRouteGuardJournalIntentAt(dir, uid, initial); err != nil {
		return receipt, err
	}
	receipt.Status = "DISPATCH_UNKNOWN"
	if err := ctx.Err(); err != nil {
		return receipt, fmt.Errorf("LAN route guard original UNKNOWN after intent sync: %w", err)
	}
	outcome, err := effect(ctx)
	receipt.NativeAttempted = outcome.Attempted
	if err != nil {
		return receipt, fmt.Errorf("LAN route guard original effect UNKNOWN, never replay: %w", err)
	}
	if !outcome.Attempted || !outcome.FenceVerified || !outcome.GuardVerified ||
		outcome.FencePlanSHA != s.FenceSHA256 || outcome.GuardPlanSHA != s.GuardSHA256 {
		return receipt, errors.New("LAN route guard original kernel poststate missing; UNKNOWN")
	}
	if beforeCommit != nil {
		if err := beforeCommit(); err != nil {
			return receipt, fmt.Errorf("LAN route guard original commit fault; UNKNOWN: %w", err)
		}
	}
	if err := nativeLANRouteGuardJournalCommitAt(dir, uid, initial, outcome); err != nil {
		return receipt, fmt.Errorf("LAN route guard original completion not durable; UNKNOWN: %w", err)
	}
	receipt.Status = "GUARD_STEP_KERNEL_VERIFIED"
	receipt.GuardStepVerified = true
	return receipt, nil
}
