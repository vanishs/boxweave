package install

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"runtime"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

// The old binary cannot negotiate a reverse reader contract or understand
// a new receipt. This explicit adapter is for the frozen, actually
// published v1.4.0 executable, not a generic version allowlist. Add a new
// compatibility adapter (or a negotiated contract) for a different target.
func schemaDowngradeTarget(t ForwardUpgradeIdentity) bool {
	if t.Build.Version != "1.4.0" || t.Build.Commit != "47f383dc0ad5bd5759fca607fd9d19a06ab4d146" ||
		t.Build.StateSchema != 8 || t.Build.ForwardBaseline != legacyForwardBaseline || !t.Build.ArtifactHostDelivery {
		return false
	}
	switch runtime.GOARCH {
	case "amd64":
		return t.SHA256 == "d3934380b50f9f64916730963120ff023cedc32361961f691add700e0f0cf504"
	case "arm64":
		return t.SHA256 == "00ece68130bd319b01c1696e0d3d2eb26f588bf2cdcf0d6f9c9735681b1aec75"
	default:
		return false
	}
}
func forwardCoordinatorDigest(from, to ForwardUpgradeIdentity) string {
	if from.Build.StateSchema > to.Build.StateSchema {
		return from.SHA256
	}
	return to.SHA256
}

const (
	forwardDowngradeSourcePath  = hostlayout.V1DowngradeSource
	forwardDowngradeHandoffPath = hostlayout.V1DowngradeHandoff
)

// The old reader must not see the v9-aware admission fence. Atomically
// move the cold COMPLETE receipt to an independent Root-owned handoff
// record, retaining the exact new source until old-reader startup succeeds.
// With no source coordinator the last handoff is historical, not a fence.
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

func readForwardCoordinatorReceipt() (ForwardUpgradeReceipt, bool, error) {
	r, err := readForwardReceipt()
	if !errors.Is(err, os.ErrNotExist) {
		return r, false, err
	}
	if _, e := os.Lstat(forwardDowngradeSourcePath); errors.Is(e, os.ErrNotExist) {
		return r, false, err
	} else if e != nil {
		return r, false, e
	}
	r, err = readForwardDowngradeHandoff()
	if err != nil {
		return r, false, errors.New("DOWNGRADE_ORIGINAL_HANDOFF_UNVERIFIED")
	}
	if err = verifyForwardDowngradeSource(r); err != nil {
		return r, false, err
	}
	return r, true, nil
}

func clearPriorForwardDowngradeHandoff() error {
	if _, err := readForwardDowngradeHandoff(); errors.Is(err, os.ErrNotExist) {
		return nil
	} else if err != nil {
		return err
	}
	if _, err := os.Lstat(forwardDowngradeSourcePath); !errors.Is(err, os.ErrNotExist) {
		return errors.New("DOWNGRADE_SOURCE_COORDINATOR_ORIGINAL_PRESENT")
	}
	if err := os.Remove(forwardDowngradeHandoffPath); err != nil {
		return err
	}
	return forwardSyncParent(forwardDowngradeHandoffPath)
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
		return errors.New("DOWNGRADE_COLD_HANDOFF_UNVERIFIED")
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

func finishForwardDowngradeStartup(ctx context.Context, p Plan, r ForwardUpgradeReceipt) error {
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
	// The original fence has been released. The target may already be
	// running and serving fresh work. Never replay or rebase migration or
	// claim the post-release ledger is the original cold witness.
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

// v1.4.0 cannot start against a v9-aware fence, and must never be taught
// a fabricated old receipt. Under both exclusive locks verify a coherent
// cold v8 installation and durably publish COMPLETE. Only then release
// the admission fence. After release normal old-reader startup owns the
// target; no rollback or migration retry is permitted. A cut before
// release resumes from the exact cold COMPLETE receipt.
func finishForwardDowngrade(ctx context.Context, p Plan, r *ForwardUpgradeReceipt, gate *os.File, attempt *ForwardNativeWitness) error {
	if r.Review.Transition != "DOWNGRADE" || gate == nil || (r.Phase != "ACTIVATING" && r.Phase != "COMPLETE") {
		return errors.New("DOWNGRADE_HANDOFF_PHASE_UNVERIFIED")
	}
	if err := verifyForwardSchemaWorkerGate(gate); err != nil {
		return err
	}
	if err := scopedRetirementInactive(ctx, serviceName, scopedLifecycleUnitName); err != nil {
		return err
	}
	target := forwardTargetManifest(*r)
	b, m, err := forwardArtifacts(p, *r)
	raw, e := forwardManifestBytes(target)
	if err != nil || e != nil || b != r.Review.Target.SHA256 || m != diagnosticHash(raw) {
		return errors.New("DOWNGRADE_TARGET_ARTIFACTS_UNVERIFIED")
	}
	if _, err = Status(p); err != nil {
		return err
	}
	l, ledger, err := forwardLedgerVersion(ctx, p, true, r.Review, r.Review.Target.Build.StateSchema)
	if err != nil || ledger != r.LedgerSHA256 {
		return errors.New("DOWNGRADE_TARGET_LEDGER_UNVERIFIED")
	}
	files, err := forwardFiles(ctx, p)
	if err != nil || files != r.FilesSHA256 {
		return errors.New("DOWNGRADE_TARGET_FILES_UNVERIFIED")
	}
	n, err := forwardNativeObservedProject(ctx, p, l, false, r.Review.Target.Build.StateSchema, nil, "target")
	if err != nil || r.NativeBefore == nil || !forwardNativeMatches(*r.NativeBefore, n) || attempt != nil && *attempt != n {
		return errors.New("DOWNGRADE_TARGET_NATIVE_UNVERIFIED")
	}
	if r.Phase == "COMPLETE" {
		if r.NativeAfter == nil || !forwardNativeMatches(*r.NativeAfter, n) {
			return errors.New("DOWNGRADE_COMPLETE_WITNESS_CHANGED")
		}
	} else {
		r.Phase, r.NativeAfter = "COMPLETE", &n
		if err = writeForwardReceipt(*r); err != nil {
			return err
		}
	}
	if err = releaseForwardDowngradeHandoff(*r); err != nil {
		return err
	}
	if err = gate.Close(); err != nil {
		return err
	}
	return finishForwardDowngradeStartup(ctx, p, *r)
}
