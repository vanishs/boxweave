package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"golang.org/x/sys/unix"
)

func forwardFixed(p Plan) error {
	if os.Geteuid() != 0 || !fixedMaintenancePlan(p, filepath.Join(p.StateDir, "ledger.sqlite")) {
		return errors.New("UPGRADE_ROOT_FIXED_SCOPE_REQUIRED")
	}
	uid, _, err := ServiceIdentity(p)
	if err != nil || p.Project != fmt.Sprintf("user-%d", uid) {
		return errors.New("UPGRADE_SERVICE_IDENTITY_UNVERIFIED")
	}
	return errors.Join(CheckScopedRetirementFence(), CheckScopedDrainFence(), CheckOfflineRetirementFence())
}

func ForwardUpgradeStatus(p Plan) (ForwardUpgradeReceipt, error) {
	if err := forwardFixed(p); err != nil {
		return ForwardUpgradeReceipt{}, err
	}
	r, handoff, err := readForwardCoordinatorReceipt()
	if errors.Is(err, os.ErrNotExist) {
		return ForwardUpgradeReceipt{Phase: "IDLE"}, nil
	}
	if err != nil {
		return ForwardUpgradeReceipt{}, err
	}
	if r.Review.Project != p.Project {
		return ForwardUpgradeReceipt{}, errors.New("UPGRADE_ORIGINAL_UNVERIFIED")
	}
	var present bool
	var stageErr error
	if r.Schema == forwardLayoutReceiptSchema {
		present, stageErr = forwardLayoutCandidateState(r)
	} else {
		present, stageErr = forwardStagedCandidateState(r.Review.Target.SHA256)
	}
	r.CandidateState, r.RecoveryHint = forwardStageStatus(r.Phase, present, stageErr)
	if handoff && stageErr == nil && !present {
		r.RecoveryHint = "RESUME_DOWNGRADE_TARGET_STARTUP"
	}
	return r, nil
}

func forwardStageStatus(phase string, present bool, err error) (string, string) {
	if err != nil {
		return "UNVERIFIED", "REVIEW_ORIGINAL_STAGED_CANDIDATE_LOCALLY"
	}
	if present {
		return "", ""
	}
	switch phase {
	case "DRAINING":
		return "MISSING", "RESUME_WITH_EXACT_ORIGINAL_CANDIDATE_OR_CANCEL"
	case "SEALED":
		return "MISSING", "CANCEL_WITH_EXACT_ORIGINAL_COORDINATOR"
	case "COMPLETE":
		return "NOT_REQUIRED", "RESUME_FINALIZATION"
	default:
		return "MISSING", "REVIEW_ORIGINAL_STAGED_CANDIDATE_LOCALLY"
	}
}

func verifyForwardLAN(ctx context.Context, r ForwardUpgradeReview) error {
	digest, err := forwardLANIdentity(ctx, r.Project)
	if err != nil {
		return err
	}
	return forwardLANMatches(r, digest)
}

func forwardOriginal(p Plan, r ForwardUpgradeReceipt, reviewed string) error {
	host, err := migrationHostDigest()
	if err != nil || host != r.Review.HostSHA256 || r.Review.Project != p.Project ||
		reviewed != r.Review.ReviewSHA256 || !validRetirementReviewSHA(reviewed) {
		return errors.New("UPGRADE_EXACT_ORIGINAL_REVIEW_REQUIRED")
	}
	self, err := sha("/proc/self/exe")
	if err != nil || self != forwardCoordinatorDigest(r.Review.Source, r.Review.Target) {
		return errors.New("UPGRADE_INVOKING_EXECUTABLE_NOT_ORIGINAL")
	}
	return nil
}

// Validate the exact approved source bytes and any existing immutable
// candidate before publishing the original receipt. A legacy orphan can
// only be reused when it is the exact reviewed target.
func forwardStageSource(p Plan, r ForwardUpgradeReview) ([]byte, bool, error) {
	if p.ExpectedDigest != r.Target.SHA256 || !filepath.IsAbs(p.SourceBinary) || filepath.Clean(p.SourceBinary) != p.SourceBinary {
		return nil, false, errors.New("UPGRADE_EXACT_ORIGINAL_CANDIDATE_REQUIRED")
	}
	raw, _, err := diagnosticReadFile(p.SourceBinary, 0, false, 128<<20)
	if err != nil || diagnosticHash(raw) != r.Target.SHA256 {
		return nil, false, errors.New("UPGRADE_CANDIDATE_CHANGED")
	}
	present, err := forwardStagedCandidateState(r.Target.SHA256)
	if err != nil {
		return nil, false, err
	}
	return raw, present, nil
}

func forwardStagedCandidateState(digest string) (bool, error) {
	b, st, e := diagnosticReadFile(forwardCandidatePath, 0, false, 128<<20)
	if errors.Is(e, os.ErrNotExist) {
		return false, nil
	}
	if e != nil {
		return false, e
	}
	if st.Mode().Perm() != 0555 || diagnosticHash(b) != digest {
		return false, errors.New("UPGRADE_ORPHAN_CANDIDATE_DIFFERS: review staged file locally")
	}
	return true, nil
}

// Original review must be durable before the first candidate publication.
// A failed publication is a resumable DRAINING original, not an orphan
// candidate with no lineage. A legacy exact orphan needs no new write.
func beginForwardStage(r ForwardUpgradeReceipt, raw []byte, present bool, persist func(ForwardUpgradeReceipt) error, publish func([]byte) error) error {
	if err := persist(r); err != nil {
		return err
	}
	if present {
		return nil
	}
	return publish(raw)
}
func publishForwardStage(raw []byte) error {
	return forwardAtomicWrite(forwardCandidatePath, raw, 0555, 0, 0)
}

func recoverForwardStage(p Plan, r ForwardUpgradeReceipt) error {
	supplied := p.SourceBinary != "" || p.ExpectedDigest != ""
	if r.Phase != "DRAINING" {
		if supplied {
			return errors.New("UPGRADE_CANDIDATE_RESTAGE_PHASE_UNSUPPORTED")
		}
		return nil
	}
	present, err := forwardStagedCandidateState(r.Review.Target.SHA256)
	if err != nil {
		return err
	}
	if present && !supplied {
		return nil
	}
	if !supplied {
		return errors.New("UPGRADE_ORIGINAL_STAGED_CANDIDATE_MISSING: resume with the exact original -source-binary and -expect-sha256, or cancel before activation")
	}
	b, m, e := forwardArtifacts(p, r)
	if e != nil || b != r.Review.Source.SHA256 || m != r.Review.ManifestSHA {
		return errors.New("UPGRADE_SOURCE_NOT_UNCHANGED")
	}
	raw, present, err := forwardStageSource(p, r.Review)
	if err != nil {
		return err
	}
	if present {
		return nil
	}
	return publishForwardStage(raw)
}

func forwardCandidateRaw(r ForwardUpgradeReceipt) ([]byte, error) {
	raw, st, err := diagnosticReadFile(forwardCandidatePath, 0, false, 128<<20)
	if err != nil || st.Mode().Perm() != 0555 || diagnosticHash(raw) != r.Review.Target.SHA256 {
		return nil, errors.New("UPGRADE_ORIGINAL_STAGED_CANDIDATE_UNVERIFIED")
	}
	return raw, nil
}

// Exact endpoint manifest bytes come from the reviewed target, not from
// whatever a partially activated installation reports. Keep this check
// independent from the physical layout or binary/manifest writes.
func forwardArtifactEndpoints(r ForwardUpgradeReceipt, target Manifest, binarySHA, manifestSHA string) error {
	raw, err := forwardManifestBytes(target)
	if err != nil {
		return err
	}
	if binarySHA != r.Review.Source.SHA256 && binarySHA != r.Review.Target.SHA256 ||
		manifestSHA != r.Review.ManifestSHA && manifestSHA != diagnosticHash(raw) ||
		binarySHA == r.Review.Source.SHA256 && manifestSHA != r.Review.ManifestSHA {
		return errors.New("UPGRADE_ARTIFACT_DRIFT")
	}
	return nil
}

// Both artifact states are independently observed. The only supported partial
// activation is new binary with original manifest, never a restored old binary.
func forwardArtifacts(p Plan, r ForwardUpgradeReceipt) (string, string, error) {
	uid, _, err := ServiceIdentity(p)
	if err != nil {
		return "", "", err
	}
	bin, _, err := diagnosticReadFile(p.BinaryPath, 0, false, 128<<20)
	if err != nil {
		return "", "", err
	}
	raw, _, err := diagnosticReadFile(manifestPath(p), uint32(uid), true, 65536)
	if err != nil {
		return "", "", err
	}
	b, m := diagnosticHash(bin), diagnosticHash(raw)
	if err := forwardArtifactEndpoints(r, forwardTargetManifest(r), b, m); err != nil {
		return "", "", err
	}
	u, _, err := diagnosticReadFile(p.UnitPath, 0, false, 65536)
	if err != nil {
		return "", "", errors.New("UPGRADE_UNIT_DRIFT")
	}
	unitSHA := diagnosticHash(u)
	var sourceFragment []byte
	allowReload := false
	if r.Review.DeliveryUnitSHA256 != "" {
		owned, e := forwardReadOwnedUnitFragment(p.UnitPath)
		if !deliveryUnitTransitionValid(p, r.Review) || e != nil || diagnosticHash(owned) != unitSHA {
			return "", "", errors.New("UPGRADE_UNIT_DRIFT")
		}
		atTarget, e := forwardUnitArtifactEndpoint(r.Phase, unitSHA, r.Review.UnitSHA256, r.Review.DeliveryUnitSHA256, b == r.Review.Source.SHA256 && m == r.Review.ManifestSHA)
		if e != nil {
			return "", "", e
		}
		if atTarget {
			sourceFragment = []byte(legacyDeliveryUnit(p))
			allowReload = r.Phase == "ACTIVATING"
		}
	} else if unitSHA != r.Review.UnitSHA256 {
		return "", "", errors.New("UPGRADE_UNIT_DRIFT")
	}
	if err = verifyScopedInstalled(r.SourceManifest); err != nil {
		return "", "", err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	overlay, blockers := forwardEffectiveUnitsSource(ctx, p, sourceFragment, allowReload)
	cancel()
	if len(blockers) != 0 || overlay != r.Review.UnitOverlaySHA256 {
		return "", "", errors.New("UPGRADE_EFFECTIVE_UNIT_CHANGED")
	}
	return b, m, nil
}

func forwardSystemctl(ctx context.Context, verb string, units ...string) error {
	args := append([]string{verb}, units...)
	cmd := exec.CommandContext(ctx, "/usr/bin/systemctl", args...)
	cmd.Env = []string{"PATH=/usr/bin:/bin", "LANG=C"}
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("UPGRADE_SYSTEMD_%s: %w", verb, err)
	}
	return nil
}

func forwardWaitLock(ctx context.Context, try func() error) error {
	deadline := time.Now().Add(30 * time.Second)
	for {
		if err := try(); err == nil {
			return nil
		}
		if time.Now().After(deadline) {
			return errors.New("UPGRADE_WRITERS_BUSY: preserve original and resume")
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(200 * time.Millisecond):
		}
	}
}

func forwardRemoveStage(r ForwardUpgradeReceipt) error {
	if _, err := os.Lstat(forwardCandidatePath); errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if _, err := forwardCandidateRaw(r); err != nil {
		return err
	}
	if err := os.Remove(forwardCandidatePath); err != nil {
		return err
	}
	return forwardSyncParent(forwardCandidatePath)
}

func forwardRelease(r ForwardUpgradeReceipt) error {
	if err := forwardRemoveStage(r); err != nil {
		return err
	}
	// Reverse completion uses an atomic postflight cleanup handoff.
	// This path is for forward completion or preactivation cancellation.
	if r.Review.Transition == "DOWNGRADE" {
		if !forwardCancellationAllowed(r) {
			return errors.New("DOWNGRADE_COMPLETE_HANDOFF_REQUIRED")
		}
		if err := removeForwardDowngradeSource(r); err != nil {
			return err
		}
	}
	if err := os.Remove(forwardFencePath); err != nil {
		return err
	}
	return forwardSyncParent(forwardFencePath)
}

// ExecuteForwardUpgrade is serialized by the caller's fixed root maintenance
// flock. Only the exact reviewed Project policy may evolve; it never
// restarts guests, modifies other native resources or restores old bytes.
func ExecuteForwardUpgrade(ctx context.Context, p Plan, command, reviewed string, approve bool) (ForwardUpgradeReceipt, error) {
	var zero ForwardUpgradeReceipt
	if err := CheckScopedGuardDegraded(); err != nil {
		return zero, err
	}
	if !approve {
		return zero, errors.New("UPGRADE_EXPLICIT_LOCAL_APPROVAL_REQUIRED")
	}
	if forwardLayoutOriginalPresent() || forwardLegacyInstallationPresent() {
		return zero, errors.New("UPGRADE_UNSUPPORTED_BASELINE: fresh compatible baseline required")
	}
	if err := forwardFixed(p); err != nil {
		return zero, err
	}
	if err := forwardResumeLANOverride(command, p); err != nil {
		return zero, err
	}
	r, handoff, err := readForwardCoordinatorReceipt()
	if command == "upgrade-apply" {
		if !errors.Is(err, os.ErrNotExist) {
			return zero, errForwardBusy
		}
		review, e := ReviewForwardUpgrade(ctx, p)
		if e != nil {
			return zero, e
		}
		if !review.Ready {
			return zero, fmt.Errorf("UPGRADE_REVIEW_CHANGED_OR_BLOCKED: %s", strings.Join(review.Blockers, "; "))
		}
		if review.ReviewSHA256 != reviewed {
			return zero, errors.New("UPGRADE_REVIEW_CHANGED_OR_BLOCKED")
		}
		if review.Transition == "EXACT_NOOP" {
			return ForwardUpgradeReceipt{Phase: "EXACT_NOOP", Review: review}, nil
		}
		uid, _, e := ServiceIdentity(p)
		if e != nil {
			return zero, e
		}
		raw, _, e := diagnosticReadFile(manifestPath(p), uint32(uid), true, 65536)
		r = ForwardUpgradeReceipt{Schema: forwardReceiptSchemaFor(review.SchemaRoute, review.ProjectEvolution != nil), Phase: "DRAINING", Review: review}
		if e != nil || diagnosticHash(raw) != review.ManifestSHA || json.Unmarshal(raw, &r.SourceManifest) != nil {
			return zero, errors.New("UPGRADE_SOURCE_MANIFEST_CHANGED")
		}
		if e = forwardOriginal(p, r, reviewed); e != nil {
			return zero, e
		}
		candidate, present, e := forwardStageSource(p, review)
		if e != nil {
			return zero, e
		}
		if e = clearPriorForwardDowngradeHandoff(r.Review); e != nil {
			return zero, e
		}
		if e = beginForwardStage(r, candidate, present, writeForwardReceipt, publishForwardStage); e != nil {
			return r, fmt.Errorf("UPGRADE_STAGE_ORIGINAL_REVIEW: %w; inspect upgrade-status before any retry", e)
		}
	} else if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return zero, errors.New("UPGRADE_ORIGINAL_NOT_AVAILABLE")
		}
		return zero, err
	}
	if err = forwardOriginal(p, r, reviewed); err != nil {
		return r, err
	}
	if ctx, err = migrationContext(ctx, r.Review, r.Phase); err != nil {
		return r, err
	}
	p.legacyLANProbe = is171(r.Review.Target.Build)
	if handoff {
		if command != "upgrade-resume" || p.SourceBinary != "" || p.ExpectedDigest != "" {
			return r, errors.New("DOWNGRADE_EXACT_HANDOFF_RESUME_REQUIRED")
		}
		if err := finishForwardDowngradeCleanup(ctx, p, r); err != nil {
			return r, fmt.Errorf("DOWNGRADE_TARGET_STARTUP_PENDING: %w; preserve exact handoff and resume", err)
		}
		return r, nil
	}
	if r.Review.Transition == "DOWNGRADE" {
		if err := ensureForwardDowngradeSource(p, r); err != nil {
			return r, err
		}
	}
	if command == "upgrade-cancel-before-activation" {
		if !forwardCancellationAllowed(r) {
			return r, errors.New("UPGRADE_ACTIVATION_STARTED: cancellation is not a version rollback")
		}
		b, m, e := forwardArtifacts(p, r)
		if e != nil || b != r.Review.Source.SHA256 || m != r.Review.ManifestSHA {
			return r, errors.New("UPGRADE_SOURCE_NOT_UNCHANGED")
		}
		if len(r.Review.SchemaRoute) != 0 || r.Review.ProjectEvolution != nil {
			// DRAINING can still be live; SEALED is cold and must match
			// its original. In either phase a v9 database cannot cancel.
			l, ledger, e := forwardLedger(ctx, p, r.Phase == "SEALED", r.Review)
			if e != nil || (r.Phase == "SEALED" && ledger != r.LedgerSHA256) {
				return r, errors.New("UPGRADE_SOURCE_SCHEMA_NOT_UNCHANGED")
			}
			if r.Review.ProjectEvolution != nil {
				if _, e = forwardNativeObservedProject(ctx, p, l, false, r.Review.Source.Build.StateSchema, r.Review.ProjectEvolution, "source"); e != nil {
					return r, e
				}
			}
		}
		if e = forwardRelease(r); e != nil {
			return r, e
		}
		r.Phase = "CANCELLED_BEFORE_ACTIVATION"
		if e = forwardSystemctl(ctx, "start", scopedLifecycleUnitName, serviceName); e != nil {
			return r, fmt.Errorf("UPGRADE_CANCELLED_SOURCE_START_PENDING: %w; verify unchanged installed source and service health; do not replay upgrade", e)
		}
		if e = waitInstalledHealthy(p, r.SourceManifest); e != nil {
			return r, fmt.Errorf("UPGRADE_CANCELLED_SOURCE_HEALTH_PENDING: %w; verify unchanged installed source and service health; do not replay upgrade", e)
		}
		return r, nil
	}
	if command != "upgrade-apply" && command != "upgrade-resume" {
		return r, errors.New("UPGRADE_UNKNOWN_COMMAND")
	}
	if command == "upgrade-resume" {
		if err = recoverForwardStage(p, r); err != nil {
			return r, err
		}
	}
	if err = continueForward(ctx, p, &r); err != nil {
		if CheckForwardFence() == nil {
			return r, fmt.Errorf("UPGRADE_FINALIZATION_AFTER_FENCE_RELEASE: %w; inspect installed status", err)
		}
		return r, fmt.Errorf("UPGRADE_PHASE_%s: %w (review upgrade-status; original retained)", r.Phase, err)
	}
	return r, nil
}

func continueForward(ctx context.Context, p Plan, r *ForwardUpgradeReceipt) error {
	ctx = withForwardDeviceReview(ctx, r.Review)
	// Across a reviewed resume, a reboot can explain runtime changes only.
	// Within this invocation, retain the strict same-epoch witness through
	// activation and postflight; never rebase the original receipt.
	var attempt *ForwardNativeWitness
	if r.Phase == "DRAINING" || r.Phase == "SEALED" || r.Phase == "MIGRATING" || r.Phase == "ACTIVATING" {
		f, err := openForwardGate(true)
		if err != nil {
			return err
		}
		defer f.Close()
		if err = forwardWaitLock(ctx, func() error { return forwardRequestLock(f, true) }); err != nil {
			return err
		}
		b, m, err := forwardArtifacts(p, *r)
		if err != nil {
			return err
		}
		if r.Phase != "ACTIVATING" && (b != r.Review.Source.SHA256 || m != r.Review.ManifestSHA) {
			return errors.New("UPGRADE_SOURCE_DRIFT")
		}
		candidate, err := forwardCandidateRaw(*r)
		if err != nil {
			return err
		}
		if r.Phase == "DRAINING" {
			l, _, e := forwardLedger(ctx, p, false, r.Review)
			if e != nil {
				return e
			}
			n, e := forwardNativeObservedProject(ctx, p, l, false, r.Review.Source.Build.StateSchema, r.Review.ProjectEvolution, "source")
			if e != nil {
				return fmt.Errorf("UPGRADE_NATIVE_PREIMAGE_UNVERIFIED: %w", e)
			}
			if r.Review.DeviceStructureSHA != "" && r.Review.DeviceStructureSHA != n.StructureSHA256 {
				return errors.New("UPGRADE_DEVICE_STRUCTURE_CHANGED")
			}
			if r.NativeBefore != nil && !forwardNativeMatches(*r.NativeBefore, n) {
				return errors.New("UPGRADE_NATIVE_PREIMAGE_CHANGED")
			}
			attempt = &n
			if r.NativeBefore == nil {
				r.NativeBefore = &n
				if e = writeForwardReceipt(*r); e != nil {
					return e
				}
			}
			// HTTP/retention requests drained; no active original, except
			// an explicitly reviewed, independently contained UNKNOWN original.
			// Stop only the owned controller and Root helper.
			if e = forwardSystemctl(ctx, "stop", serviceName, scopedLifecycleUnitName); e != nil {
				return e
			}
		}
		if err = scopedRetirementInactive(ctx, serviceName, scopedLifecycleUnitName); err != nil {
			return err
		}
		if err = forwardWaitLock(ctx, func() error { return unix.Flock(int(f.Fd()), unix.LOCK_EX|unix.LOCK_NB) }); err != nil {
			return err
		}
		l, ledger, observedSchema, err := forwardReceiptLedger(ctx, p, true, *r)
		if err != nil {
			return err
		}
		native, err := forwardNativeObservedProject(ctx, p, l, false, observedSchema, r.Review.ProjectEvolution, forwardProjectRequired(r.Phase))
		if err != nil {
			return fmt.Errorf("UPGRADE_NATIVE_CONTINUITY_UNVERIFIED: %w", err)
		}
		if r.NativeBefore == nil || !forwardNativeMatches(*r.NativeBefore, native) ||
			attempt != nil && *attempt != native {
			return errors.New("UPGRADE_NATIVE_CONTINUITY_UNVERIFIED")
		}
		attempt = &native
		files, err := forwardFiles(ctx, p)
		if err != nil {
			return err
		}
		if r.Phase == "DRAINING" {
			r.LedgerSHA256, r.FilesSHA256, r.Phase = ledger, files, "SEALED"
			if err = writeForwardReceipt(*r); err != nil {
				return err
			}
		} else if ledger != r.LedgerSHA256 || files != r.FilesSHA256 {
			return errors.New("UPGRADE_SEALED_STATE_CHANGED")
		}
		if err := advanceForwardSchemaActivation(r, observedSchema, writeForwardReceipt, func() error {
			if len(r.Review.SchemaRoute) == 0 {
				return nil
			}
			return runForwardSchemaWorker(ctx, p, *r, f)
		}, func() error {
			// Independently reobserve the exact target under the same
			// locks before activation. Never rebase the sealed witness.
			l, d, e := forwardLedgerVersion(ctx, p, true, r.Review, r.Review.Target.Build.StateSchema)
			if e != nil || d != r.LedgerSHA256 {
				return errors.New("UPGRADE_MIGRATED_LEDGER_CHANGED")
			}
			files, e := forwardFiles(ctx, p)
			if e != nil || files != r.FilesSHA256 {
				return errors.New("UPGRADE_MIGRATED_EXTERNAL_STATE_CHANGED")
			}
			n, e := forwardNativeObservedProject(ctx, p, l, false, r.Review.Target.Build.StateSchema, r.Review.ProjectEvolution, "either")
			if e != nil || attempt == nil || *attempt != n {
				return errors.New("UPGRADE_MIGRATED_NATIVE_CHANGED")
			}
			if r.Review.ProjectEvolution != nil {
				if e = applyForwardProjectEvolution(ctx, p, *r); e != nil {
					return e
				}
				n, e = forwardNativeObservedProject(ctx, p, l, false, r.Review.Target.Build.StateSchema, r.Review.ProjectEvolution, "target")
			}
			if e != nil || attempt == nil || *attempt != n {
				return errors.New("UPGRADE_MIGRATED_NATIVE_CHANGED")
			}
			return scopedRetirementInactive(ctx, serviceName, scopedLifecycleUnitName)
		}); err != nil {
			return err
		}
		if err = activateDeliveryUnit(ctx, p, *r); err != nil {
			return err
		}
		migration := lanConversion(ctx)
		if migration != nil {
			migration.phase = "ACTIVATING"
			if migration.down {
				err = migration.convert(ctx)
			} else {
				err = migration.install(ctx)
			}
			if err != nil {
				return err
			}
		}
		if b == r.Review.Source.SHA256 {
			if err = forwardAtomicWrite(p.BinaryPath, candidate, 0755, 0, 0); err != nil {
				return err
			}
		}
		if migration != nil {
			if migration.down {
				err = migration.remove(ctx)
			} else {
				err = migration.convert(ctx)
			}
			if err != nil {
				return err
			}
			migration.phase = "STARTING"
			if err = migration.endpoint(ctx, true); err != nil {
				return err
			}
			after, e := forwardNativeObservedProject(ctx, p, l, false, observedSchema, nil, "target")
			if e != nil || after != *attempt {
				return errors.New("LAN_MIGRATION_TARGET_CHANGED")
			}
		}
		target := forwardTargetManifest(*r)
		raw, err := forwardManifestBytes(target)
		if err != nil {
			return err
		}
		if m == r.Review.ManifestSHA {
			uid, gid, e := ServiceIdentity(p)
			if e != nil {
				return e
			}
			if e = forwardAtomicWrite(manifestPath(p), raw, 0600, uid, gid); e != nil {
				return e
			}
		}
		if _, err = Status(p); err != nil {
			return err
		}
		r.Phase = "STARTING"
		if err = writeForwardReceipt(*r); err != nil {
			return err
		}
		// Target processes take shared lifetime locks; release exclusive
		// locks but retain the root-owned admission fence until postflight.
		if err = f.Close(); err != nil {
			return err
		}
	}
	if r.Phase != "STARTING" && r.Phase != "COMPLETE" {
		return errors.New("UPGRADE_UNSUPPORTED_PHASE")
	}
	b, m, err := forwardArtifacts(p, *r)
	target := forwardTargetManifest(*r)
	raw, e := forwardManifestBytes(target)
	if err != nil || e != nil || b != r.Review.Target.SHA256 || m != diagnosticHash(raw) {
		return errors.New("UPGRADE_TARGET_NOT_COHERENT")
	}
	if attempt == nil {
		l, ledger, e := forwardLedgerVersion(ctx, p, false, r.Review, r.Review.Target.Build.StateSchema)
		if e != nil || ledger != r.LedgerSHA256 {
			return errors.New("UPGRADE_PRESTART_LEDGER_CHANGED")
		}
		n, e := forwardNativeObservedProject(ctx, p, l, false, r.Review.Target.Build.StateSchema, r.Review.ProjectEvolution, "target")
		if e != nil {
			return fmt.Errorf("UPGRADE_PRESTART_NATIVE_UNVERIFIED: %w", e)
		}
		if r.NativeBefore == nil || !forwardNativeMatches(*r.NativeBefore, n) {
			return errors.New("UPGRADE_PRESTART_NATIVE_CHANGED")
		}
		attempt = &n
	}
	if r.Review.Target.Build.ArtifactHostDelivery {
		if err = installedDeliveryRoot(p, false); err != nil {
			return err
		}
		if err = verifyDeliveryUnitLoaded(ctx, p); err != nil {
			return err
		}
	}
	if err = forwardSystemctl(ctx, "start", scopedLifecycleUnitName, serviceName); err != nil {
		return err
	}
	if err = waitInstalledHealthyExpected(p, target, http.StatusServiceUnavailable); err != nil {
		return err
	}
	if err = forwardHelperIdentity(ctx, target.BinarySHA256); err != nil {
		return err
	}
	l, ledger, err := forwardLedgerVersion(ctx, p, false, r.Review, r.Review.Target.Build.StateSchema)
	if err != nil || ledger != r.LedgerSHA256 {
		return errors.New("UPGRADE_POSTFLIGHT_LEDGER_CHANGED")
	}
	files, err := forwardFiles(ctx, p)
	if err != nil || files != r.FilesSHA256 {
		return errors.New("UPGRADE_POSTFLIGHT_EXTERNAL_STATE_CHANGED")
	}
	n, err := forwardNativeObservedProject(ctx, p, l, false, r.Review.Target.Build.StateSchema, r.Review.ProjectEvolution, "target")
	if err != nil {
		return fmt.Errorf("UPGRADE_POSTFLIGHT_NATIVE_UNVERIFIED: %w", err)
	}
	if attempt == nil || *attempt != n || r.NativeBefore == nil || !forwardNativeMatches(*r.NativeBefore, n) {
		return errors.New("UPGRADE_POSTFLIGHT_NATIVE_CHANGED")
	}
	if _, err = migrationContext(ctx, r.Review, "COMPLETE"); err != nil {
		return err
	}
	r.Phase, r.NativeAfter = "COMPLETE", &n
	if err = writeForwardReceipt(*r); err != nil {
		return err
	}
	if r.Review.Transition == "DOWNGRADE" {
		// Both directions have passed the same fenced STARTING
		// postflight. Preserve the exact newer executable across cleanup.
		if err = releaseForwardDowngradeHandoff(*r); err != nil {
			return err
		}
		return finishForwardDowngradeCleanup(ctx, p, *r)
	}
	if err = forwardRelease(*r); err != nil {
		return err
	}
	return waitInstalledHealthy(p, target)
}

func forwardResumeLANOverride(command string, p Plan) error {
	if command == "upgrade-resume" && (p.LANUplink != "" || p.LANProtected != "") {
		return errors.New("UPGRADE_RESUME_LAN_OVERRIDE_REFUSED")
	}
	return nil
}
