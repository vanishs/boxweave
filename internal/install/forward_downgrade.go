package install

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

func forwardCoordinatorDigest(from, to ForwardUpgradeIdentity) string {
	direction, err := forwardSoftwareDirection(from, to)
	if err != nil {
		return ""
	}
	if direction == "DOWNGRADE" {
		return from.SHA256
	}
	return to.SHA256
}

const (
	forwardDowngradeSourcePath  = hostlayout.V2DowngradeSource
	forwardDowngradeHandoffPath = hostlayout.V2DowngradeHandoff
)

// After fenced target health and continuity are verified, move COMPLETE
// to an independent root-owned cleanup record before dropping the retained
// coordinator. With no coordinator the last handoff is historical.
func readForwardDowngradeHandoff() (ForwardUpgradeReceipt, error) {
	r, err := readForwardReceiptPath(forwardDowngradeHandoffPath)
	if err != nil {
		return r, err
	}
	if r.Phase != "COMPLETE" || r.Review.Transition != "DOWNGRADE" {
		return r, errors.New("DOWNGRADE_HANDOFF_RECEIPT_UNVERIFIED")
	}
	return r, nil
}

// Reject an older executable before decoding a future transaction body.
// Both status and mutating recovery use the stable header to select the
// exact original coordinator, not the installed executable by default.
func readExactForwardCoordinatorReceipt(path string) (ForwardUpgradeReceipt, error) {
	e, err := readForwardAdmissionPath(path)
	if err != nil {
		return ForwardUpgradeReceipt{}, err
	}
	self, err := sha("/proc/self/exe")
	if err != nil || self != e.Admission.CoordinatorSHA256 {
		return ForwardUpgradeReceipt{}, errors.New("UPGRADE_EXACT_COORDINATOR_REQUIRED")
	}
	host, err := migrationHostDigest()
	if err != nil || host != e.Admission.HostSHA256 {
		return ForwardUpgradeReceipt{}, errors.New("UPGRADE_EXACT_ORIGINAL_REVIEW_REQUIRED")
	}
	return decodeForwardReceiptBody(e)
}

func readForwardCoordinatorReceipt() (ForwardUpgradeReceipt, bool, error) {
	if forwardLayoutOriginalPresent() {
		return ForwardUpgradeReceipt{}, false, errors.New("UPGRADE_UNSUPPORTED_BASELINE: preserve original")
	}
	r, err := readExactForwardCoordinatorReceipt(forwardFencePath)
	if !errors.Is(err, os.ErrNotExist) {
		return r, false, err
	}
	if _, e := os.Lstat(forwardDowngradeSourcePath); errors.Is(e, os.ErrNotExist) {
		return r, false, err
	} else if e != nil {
		return r, false, e
	}
	r, err = readExactForwardCoordinatorReceipt(forwardDowngradeHandoffPath)
	if err != nil {
		return r, false, err
	}
	if r.Phase != "COMPLETE" || r.Review.Transition != "DOWNGRADE" {
		return r, false, errors.New("DOWNGRADE_ORIGINAL_HANDOFF_UNVERIFIED")
	}
	if err = verifyForwardDowngradeSource(r); err != nil {
		return r, false, err
	}
	return r, true, nil
}

func clearPriorForwardDowngradeHandoff(review ForwardUpgradeReview) error {
	if err := hostlayout.RequireV2Root(); err != nil {
		return err
	}
	host, err := migrationHostDigest()
	if err != nil || host != review.HostSHA256 {
		return errors.New("DOWNGRADE_HANDOFF_RECEIPT_UNVERIFIED")
	}
	return clearCompletedForwardHandoffAt(forwardFencePath, forwardDowngradeSourcePath, forwardDowngradeHandoffPath, host, review)
}

// Caller holds the root maintenance lock and has revalidated the next
// original's source binary and manifest. A complete historical handoff can
// be retired without decoding a possibly newer body, but only when its
// exact target is that reviewed source and no active original remains.
func clearCompletedForwardHandoffAt(fence, retained, handoff, host string, review ForwardUpgradeReview) error {
	if _, err := os.Lstat(fence); !errors.Is(err, os.ErrNotExist) {
		return errors.New("DOWNGRADE_ACTIVE_ORIGINAL_PRESENT")
	}
	if _, err := os.Lstat(retained); !errors.Is(err, os.ErrNotExist) {
		return errors.New("DOWNGRADE_SOURCE_COORDINATOR_ORIGINAL_PRESENT")
	}
	e, err := readForwardAdmissionFile(handoff)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	h := e.Admission
	if h.Phase != "COMPLETE" || h.CoordinatorSHA256 != h.SourceSHA256 ||
		!h.permitsStartup(host, review.Project, review.Source.SHA256, review.ManifestSHA, review.Source.Build.StateSchema, review.Source.Build.FilesystemLayout) {
		return errors.New("DOWNGRADE_HANDOFF_RECEIPT_UNVERIFIED")
	}
	if err := os.Remove(handoff); err != nil {
		return err
	}
	return forwardSyncParent(handoff)
}

// Compare the persisted representation, including omitted empty fields.
func sameForwardDowngradeReceipt(a, b ForwardUpgradeReceipt) bool {
	x, e := json.Marshal(a)
	y, f := json.Marshal(b)
	return e == nil && f == nil && bytes.Equal(x, y)
}

func releaseForwardDowngradeHandoff(r ForwardUpgradeReceipt) error {
	original, err := readForwardReceipt()
	if err != nil || r.Phase != "COMPLETE" || r.Review.Transition != "DOWNGRADE" || !sameForwardDowngradeReceipt(original, r) {
		return errors.New("DOWNGRADE_COMPLETE_HANDOFF_UNVERIFIED")
	}
	if err := verifyForwardDowngradeSource(r); err != nil {
		return err
	}
	if _, err := os.Lstat(forwardDowngradeHandoffPath); !errors.Is(err, os.ErrNotExist) {
		return errors.New("DOWNGRADE_ORIGINAL_HANDOFF_PRESENT")
	}
	if err := forwardRemoveStage(r); err != nil {
		return err
	}
	if err := os.Rename(forwardFencePath, forwardDowngradeHandoffPath); err != nil {
		return err
	}
	return forwardSyncParent(forwardDowngradeHandoffPath)
}

func finishForwardDowngradeCleanup(ctx context.Context, p Plan, r ForwardUpgradeReceipt) error {
	if _, err := os.Lstat(forwardFencePath); !errors.Is(err, os.ErrNotExist) {
		return errors.New("DOWNGRADE_HANDOFF_FENCE_NOT_RELEASED")
	}
	if _, err := os.Lstat(forwardCandidatePath); !errors.Is(err, os.ErrNotExist) {
		return errors.New("DOWNGRADE_HANDOFF_STAGE_PRESENT")
	}
	handoff, err := readForwardDowngradeHandoff()
	if err != nil || !sameForwardDowngradeReceipt(handoff, r) {
		return errors.New("DOWNGRADE_ORIGINAL_HANDOFF_UNVERIFIED")
	}
	if err = verifyForwardDowngradeSource(r); err != nil {
		return err
	}
	target := forwardTargetManifest(r)
	b, m, err := forwardArtifacts(p, r)
	raw, e := forwardManifestBytes(target)
	if err != nil || e != nil || b != r.Review.Target.SHA256 || m != diagnosticHash(raw) {
		return errors.New("DOWNGRADE_TARGET_ARTIFACTS_UNVERIFIED")
	}
	// The target was verified healthy before release and may have served
	// fresh work. Never replay conversion or compare a now-live ledger
	// to the original cold witness.
	if err = forwardSystemctl(ctx, "start", scopedLifecycleUnitName, serviceName); err != nil {
		return err
	}
	if err = waitInstalledHealthy(p, target); err != nil {
		return err
	}
	if err = forwardHelperIdentity(ctx, target.BinarySHA256); err != nil {
		return err
	}
	return removeForwardDowngradeSource(r)
}

func verifyForwardDowngradeSource(r ForwardUpgradeReceipt) error {
	raw, st, e := diagnosticReadFile(forwardDowngradeSourcePath, 0, false, 128<<20)
	if e != nil || st.Mode().Perm() != 0555 || diagnosticHash(raw) != r.Review.Source.SHA256 {
		return errors.New("DOWNGRADE_EXACT_SOURCE_COORDINATOR_UNVERIFIED")
	}
	return nil
}
func ensureForwardDowngradeSource(p Plan, r ForwardUpgradeReceipt) error {
	if _, e := os.Lstat(forwardDowngradeSourcePath); e == nil {
		return verifyForwardDowngradeSource(r)
	} else if !errors.Is(e, os.ErrNotExist) {
		return e
	}
	if r.Phase != "DRAINING" && r.Phase != "SEALED" {
		return errors.New("DOWNGRADE_EXACT_SOURCE_COORDINATOR_MISSING")
	}
	raw, _, e := diagnosticReadFile(p.BinaryPath, 0, false, 128<<20)
	if e != nil || diagnosticHash(raw) != r.Review.Source.SHA256 {
		return errors.New("DOWNGRADE_EXACT_SOURCE_COORDINATOR_UNVERIFIED")
	}
	return forwardAtomicWrite(forwardDowngradeSourcePath, raw, 0555, 0, 0)
}
func removeForwardDowngradeSource(r ForwardUpgradeReceipt) error {
	if e := verifyForwardDowngradeSource(r); e != nil {
		return e
	}
	if e := os.Remove(forwardDowngradeSourcePath); e != nil {
		return e
	}
	return forwardSyncParent(forwardDowngradeSourcePath)
}
