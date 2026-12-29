package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"os/exec"
	"os/user"
	"path/filepath"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"golang.org/x/sys/unix"
)

// The legacy fence and candidate remain the sole durable original
// throughout this route, including target STARTING. Never create a second
// v2 receipt or temporarily remove the old admission fence.
func forwardLayoutOriginalPresent() bool {
	_, err := os.Lstat(hostlayout.V1ForwardFence)
	return !errors.Is(err, os.ErrNotExist)
}

func forwardLegacyInstallationPresent() bool {
	_, err := os.Lstat(filepath.Join(hostlayout.V1StateDir, "install-manifest.json"))
	return !errors.Is(err, os.ErrNotExist)
}

func writeForwardLayoutReceipt(r ForwardUpgradeReceipt) error {
	if err := validateForwardLayoutReceipt(r); err != nil {
		return err
	}
	if _, err := os.Lstat(hostlayout.V2ForwardFence); !errors.Is(err, os.ErrNotExist) {
		return errForwardBusy
	}
	raw, err := json.MarshalIndent(r, "", "  ")
	if err != nil {
		return err
	}
	return forwardAtomicWrite(hostlayout.V1ForwardFence, append(raw, '\n'), 0644, 0, 0)
}

func forwardLayoutCandidateState(r ForwardUpgradeReceipt) (bool, error) {
	raw, st, err := diagnosticReadFile(hostlayout.V1ForwardCandidate, 0, false, 128<<20)
	if errors.Is(err, os.ErrNotExist) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	if st.Mode().Perm() != 0555 || diagnosticHash(raw) != r.Review.Target.SHA256 {
		return false, errors.New("UPGRADE_LAYOUT_ORIGINAL_CANDIDATE_UNVERIFIED")
	}
	return true, nil
}

func forwardLayoutStage(p Plan, r ForwardUpgradeReceipt) error {
	present, err := forwardLayoutCandidateState(r)
	if err != nil {
		return err
	}
	if present {
		if p.SourceBinary != "" || p.ExpectedDigest != "" {
			if p.ExpectedDigest != r.Review.Target.SHA256 {
				return errors.New("UPGRADE_EXACT_ORIGINAL_CANDIDATE_REQUIRED")
			}
			raw, _, e := diagnosticReadFile(p.SourceBinary, 0, false, 128<<20)
			if e != nil || diagnosticHash(raw) != r.Review.Target.SHA256 {
				return errors.New("UPGRADE_EXACT_ORIGINAL_CANDIDATE_REQUIRED")
			}
		}
		return nil
	}
	if r.Phase == "COMPLETE" {
		return nil
	}
	if r.Phase != "DRAINING" || p.ExpectedDigest != r.Review.Target.SHA256 ||
		!filepath.IsAbs(p.SourceBinary) || filepath.Clean(p.SourceBinary) != p.SourceBinary {
		return errors.New("UPGRADE_LAYOUT_ORIGINAL_CANDIDATE_MISSING")
	}
	raw, _, err := diagnosticReadFile(p.SourceBinary, 0, false, 128<<20)
	if err != nil || diagnosticHash(raw) != r.Review.Target.SHA256 {
		return errors.New("UPGRADE_EXACT_ORIGINAL_CANDIDATE_REQUIRED")
	}
	return forwardAtomicWrite(hostlayout.V1ForwardCandidate, raw, 0555, 0, 0)
}

func releaseForwardLayout(r ForwardUpgradeReceipt) error {
	if r.Phase != "COMPLETE" && !forwardCancellationAllowed(r) {
		return errors.New("UPGRADE_LAYOUT_FINALIZATION_UNVERIFIED")
	}
	present, err := forwardLayoutCandidateState(r)
	if err != nil {
		return err
	}
	if present {
		if err = os.Remove(hostlayout.V1ForwardCandidate); err != nil {
			return err
		}
		if err = forwardSyncParent(hostlayout.V1ForwardCandidate); err != nil {
			return err
		}
	}
	if err = os.Remove(hostlayout.V1ForwardFence); err != nil {
		return err
	}
	return forwardSyncParent(hostlayout.V1ForwardFence)
}

// The source artifacts are still original through SEALED. During
// MIGRATING the state path can be between endpoints, so check the unit and
// executable separately and observe the manifest after the fixed sequence.
func verifyForwardLayoutSourceArtifacts(ctx context.Context, p Plan, r ForwardUpgradeReceipt, manifest bool) error {
	raw, _, err := diagnosticReadFile(p.BinaryPath, 0, false, 128<<20)
	if err != nil || diagnosticHash(raw) != r.Review.Source.SHA256 {
		return errors.New("UPGRADE_LAYOUT_SOURCE_BINARY_CHANGED")
	}
	raw, _, err = diagnosticReadFile(p.UnitPath, 0, false, 65536)
	if err != nil || diagnosticHash(raw) != r.Review.UnitSHA256 {
		return errors.New("UPGRADE_LAYOUT_SOURCE_UNIT_CHANGED")
	}
	overlay, blockers := forwardEffectiveUnits(ctx, p)
	if len(blockers) != 0 || overlay != r.Review.UnitOverlaySHA256 {
		return errors.New("UPGRADE_LAYOUT_SOURCE_OVERLAY_CHANGED")
	}
	if manifest {
		uid, _, e := ServiceIdentity(p)
		if e != nil {
			return e
		}
		raw, _, e = diagnosticReadFile(manifestPath(forwardLegacyPlan(p)), uint32(uid), true, 65536)
		if e != nil || diagnosticHash(raw) != r.Review.ManifestSHA {
			return errors.New("UPGRADE_LAYOUT_SOURCE_MANIFEST_CHANGED")
		}
	}
	return nil
}

func forwardLayoutFiles(ctx context.Context, p Plan, layout int) (string, error) {
	uid, _, err := ServiceIdentity(p)
	if err != nil {
		return "", err
	}
	roots, err := forwardLayoutFileRoots(layout, hostlayout.LayoutV1, uint32(uid))
	if err != nil {
		return "", err
	}
	return forwardFilesAt(ctx, roots)
}

func observeForwardLayout(ctx context.Context, p Plan, r ForwardUpgradeReceipt, layout int, cold bool) (string, string, ForwardNativeWitness, error) {
	if layout == hostlayout.LayoutV1 {
		p = forwardLegacyPlan(p)
	}
	l, ledger, err := forwardLedgerVersion(ctx, p, cold, r.Review, ForwardStateSchema)
	if err != nil {
		return "", "", ForwardNativeWitness{}, err
	}
	required := "source"
	sharesDefault := r.Review.LayoutUpgrade.SharesDefault
	if sharesDefault != nil && layout == hostlayout.LayoutV2 {
		required = forwardProjectRequired(r.Phase)
	}
	native, err := forwardNativeObservedLayoutWithShares(ctx, p, l, false, ForwardStateSchema, nil, sharesDefault, required, layout)
	if err != nil {
		return "", "", native, err
	}
	// ServiceIdentity accepts only the fixed v2 plan; the witness labels
	// deliberately remain the original v1 paths in either observation.
	p.StateDir = hostlayout.V2StateDir
	files, err := forwardLayoutFiles(ctx, p, layout)
	return ledger, files, native, err
}

func matchForwardLayoutSeal(ctx context.Context, p Plan, r ForwardUpgradeReceipt, layout int, cold bool, attempt *ForwardNativeWitness) (ForwardNativeWitness, error) {
	ledger, files, native, err := observeForwardLayout(ctx, p, r, layout, cold)
	if err != nil {
		return native, err
	}
	if ledger != r.LedgerSHA256 || files != r.FilesSHA256 || r.NativeBefore == nil ||
		!forwardNativeMatches(*r.NativeBefore, native) || attempt != nil && *attempt != native {
		return native, errors.New("UPGRADE_LAYOUT_SEALED_STATE_CHANGED")
	}
	return native, nil
}

// The service UID/GID and group authority are not recreated. Only the
// existing account's home entry changes, after the original inode moved.
func activateForwardLayoutHome(ctx context.Context, p Plan) error {
	uid, gid, err := ServiceIdentity(p)
	if err != nil {
		return err
	}
	u, err := user.Lookup(p.User)
	if err != nil {
		return err
	}
	switch u.HomeDir {
	case hostlayout.V1HomeDir:
		cmd := exec.CommandContext(ctx, "/usr/sbin/usermod", "--home", hostlayout.V2HomeDir, p.User)
		cmd.Env = []string{"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LANG=C"}
		if err = cmd.Run(); err != nil {
			return fmt.Errorf("UPGRADE_LAYOUT_ACCOUNT_HOME: %w", err)
		}
	case hostlayout.V2HomeDir:
	default:
		return errors.New("UPGRADE_LAYOUT_ACCOUNT_HOME_CHANGED")
	}
	u, err = user.Lookup(p.User)
	a, b, e := ServiceIdentity(p)
	if err != nil || e != nil || u.HomeDir != hostlayout.V2HomeDir || a != uid || b != gid {
		return errors.New("UPGRADE_LAYOUT_ACCOUNT_IDENTITY_CHANGED")
	}
	return nil
}

// All activation writes have exact source and target byte identities.
// The fixed order is account, unit, executable, manifest. A crash only
// exposes a prefix of this order and the legacy admission fence remains.
func activateForwardLayoutArtifacts(ctx context.Context, p Plan, r ForwardUpgradeReceipt) error {
	if r.Phase != "ACTIVATING" {
		return errors.New("UPGRADE_LAYOUT_ACTIVATION_PHASE_UNVERIFIED")
	}
	uid, gid, err := ServiceIdentity(p)
	if err != nil {
		return err
	}
	raw, _, err := diagnosticReadFile(p.UnitPath, 0, false, 65536)
	if err != nil {
		return err
	}
	unitSHA := diagnosticHash(raw)
	target := forwardTargetManifest(r)
	targetRaw, err := forwardManifestBytes(target)
	if err != nil {
		return err
	}
	bin, _, err := diagnosticReadFile(p.BinaryPath, 0, false, 128<<20)
	if err != nil {
		return err
	}
	binSHA := diagnosticHash(bin)
	manifest, _, err := diagnosticReadFile(manifestPath(p), uint32(uid), true, 65536)
	if err != nil {
		return err
	}
	manifestSHA := diagnosticHash(manifest)
	if unitSHA != r.Review.UnitSHA256 && unitSHA != target.UnitSHA256 ||
		binSHA != r.Review.Source.SHA256 && binSHA != target.BinarySHA256 ||
		manifestSHA != r.Review.ManifestSHA && manifestSHA != diagnosticHash(targetRaw) ||
		binSHA == target.BinarySHA256 && unitSHA != target.UnitSHA256 ||
		manifestSHA == diagnosticHash(targetRaw) && binSHA != target.BinarySHA256 {
		return errors.New("UPGRADE_LAYOUT_ACTIVATION_ARTIFACT_DRIFT")
	}
	overlay, blockers := forwardEffectiveUnitsSource(ctx, p, []byte(forwardLegacyUnit(p)), unitSHA == target.UnitSHA256)
	if len(blockers) != 0 || overlay != r.Review.UnitOverlaySHA256 {
		return errors.New("UPGRADE_LAYOUT_ACTIVATION_OVERLAY_DRIFT")
	}
	if err = activateForwardLayoutHome(ctx, p); err != nil {
		return err
	}
	if unitSHA == r.Review.UnitSHA256 {
		if err = forwardAtomicWrite(p.UnitPath, []byte(unit(p)), 0644, 0, 0); err != nil {
			return err
		}
	}
	if err = forwardSystemctl(ctx, "daemon-reload"); err != nil {
		return err
	}
	if err = verifyDeliveryUnitLoaded(ctx, p); err != nil {
		return err
	}
	if binSHA == r.Review.Source.SHA256 {
		candidate, st, e := diagnosticReadFile(hostlayout.V1ForwardCandidate, 0, false, 128<<20)
		if e != nil || st.Mode().Perm() != 0555 || diagnosticHash(candidate) != target.BinarySHA256 {
			return errors.New("UPGRADE_LAYOUT_ORIGINAL_CANDIDATE_UNVERIFIED")
		}
		if err = forwardAtomicWrite(p.BinaryPath, candidate, 0755, 0, 0); err != nil {
			return err
		}
	}
	if manifestSHA == r.Review.ManifestSHA {
		if err = forwardAtomicWrite(manifestPath(p), targetRaw, 0600, uid, gid); err != nil {
			return err
		}
	}
	_, err = Status(p)
	return err
}

func continueForwardLayout(ctx context.Context, p Plan, r *ForwardUpgradeReceipt) error {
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
		if r.Phase == "DRAINING" || r.Phase == "SEALED" {
			if err = verifyForwardLayoutSourceArtifacts(ctx, p, *r, true); err != nil {
				return err
			}
		}
		if r.Phase == "DRAINING" {
			_, _, native, e := observeForwardLayout(ctx, p, *r, hostlayout.LayoutV1, false)
			if e != nil {
				return e
			}
			if r.NativeBefore != nil && !forwardNativeMatches(*r.NativeBefore, native) {
				return errors.New("UPGRADE_LAYOUT_NATIVE_PREIMAGE_CHANGED")
			}
			if r.NativeBefore == nil {
				r.NativeBefore = &native
				if err = writeForwardLayoutReceipt(*r); err != nil {
					return err
				}
			}
			attempt = &native
			if err = forwardSystemctl(ctx, "stop", serviceName, scopedLifecycleUnitName); err != nil {
				return err
			}
		}
		if err = scopedRetirementInactive(ctx, serviceName, scopedLifecycleUnitName); err != nil {
			return err
		}
		if err = forwardWaitLock(ctx, func() error { return unix.Flock(int(f.Fd()), unix.LOCK_EX|unix.LOCK_NB) }); err != nil {
			return err
		}
		uid, gid, err := ServiceIdentity(p)
		if err != nil {
			return err
		}
		paths := installedForwardLayoutSequencePaths()
		if r.Phase == "DRAINING" {
			ledger, files, native, e := observeForwardLayout(ctx, p, *r, hostlayout.LayoutV1, true)
			if e != nil {
				return e
			}
			if attempt == nil || *attempt != native || !forwardNativeMatches(*r.NativeBefore, native) {
				return errors.New("UPGRADE_LAYOUT_COLD_NATIVE_CHANGED")
			}
			s, e := captureForwardLayoutSequence(paths, uint32(uid), uint32(gid), 0)
			if e != nil {
				return e
			}
			r.LayoutMove = &s
			r.LedgerSHA256, r.FilesSHA256, r.Phase = ledger, files, "SEALED"
			if err = writeForwardLayoutReceipt(*r); err != nil {
				return err
			}
		}
		if r.Phase == "SEALED" {
			native, e := matchForwardLayoutSeal(ctx, p, *r, hostlayout.LayoutV1, true, attempt)
			if e != nil {
				return e
			}
			attempt = &native
			r.Phase = "MIGRATING"
			if err = writeForwardLayoutReceipt(*r); err != nil {
				return err
			}
		}
		if r.Phase == "MIGRATING" {
			if err = verifyForwardLayoutSourceArtifacts(ctx, p, *r, false); err != nil {
				return err
			}
			s := *r.LayoutMove
			if err = advanceForwardLayoutSequence(paths, &s, uint32(uid), uint32(gid), 0, hostlayout.PrepareV2Root, func(next forwardLayoutSequence) error {
				candidate := *r
				candidate.LayoutMove = &next
				if e := writeForwardLayoutReceipt(candidate); e != nil {
					return e
				}
				*r = candidate
				return nil
			}); err != nil {
				return err
			}
			native, e := matchForwardLayoutSeal(ctx, p, *r, hostlayout.LayoutV2, true, attempt)
			if e != nil {
				return e
			}
			attempt = &native
			if err = applyForwardLayoutSharesDefault(ctx, p, *r); err != nil {
				return err
			}
			// Reobserve the exact reviewed target, projected into the
			// original continuity witness. The supplement and policy
			// must both exist before allowing activation.
			next := *r
			next.Phase = "ACTIVATING"
			native, e = matchForwardLayoutSeal(ctx, p, next, hostlayout.LayoutV2, true, attempt)
			if e != nil {
				return e
			}
			attempt = &native
			r.Phase = "ACTIVATING"
			if err = writeForwardLayoutReceipt(*r); err != nil {
				return err
			}
		}
		if r.Phase != "ACTIVATING" {
			return errors.New("UPGRADE_LAYOUT_ACTIVATION_PHASE_UNVERIFIED")
		}
		native, err := matchForwardLayoutSeal(ctx, p, *r, hostlayout.LayoutV2, true, attempt)
		if err != nil {
			return err
		}
		attempt = &native
		if err = activateForwardLayoutArtifacts(ctx, p, *r); err != nil {
			return err
		}
		r.Phase = "STARTING"
		if err = writeForwardLayoutReceipt(*r); err != nil {
			return err
		}
		if err = f.Close(); err != nil {
			return err
		}
	}
	if r.Phase != "STARTING" && r.Phase != "COMPLETE" {
		return errors.New("UPGRADE_LAYOUT_PHASE_UNSUPPORTED")
	}
	target := forwardTargetManifest(*r)
	m, err := Status(p)
	if err != nil || m.BinarySHA256 != target.BinarySHA256 || m.UnitSHA256 != target.UnitSHA256 || m.StateDir != target.StateDir {
		return errors.New("UPGRADE_LAYOUT_TARGET_NOT_COHERENT")
	}
	if attempt == nil {
		native, e := matchForwardLayoutSeal(ctx, p, *r, hostlayout.LayoutV2, false, nil)
		if e != nil {
			return e
		}
		attempt = &native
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
	native, err := matchForwardLayoutSeal(ctx, p, *r, hostlayout.LayoutV2, false, attempt)
	if err != nil {
		return err
	}
	r.Phase, r.NativeAfter = "COMPLETE", &native
	if err = writeForwardLayoutReceipt(*r); err != nil {
		return err
	}
	if err = releaseForwardLayout(*r); err != nil {
		return err
	}
	return waitInstalledHealthy(p, target)
}

func executeForwardLayoutUpgrade(ctx context.Context, p Plan, command, reviewed string, approve bool) (ForwardUpgradeReceipt, error) {
	var r ForwardUpgradeReceipt
	if !approve {
		return r, errors.New("UPGRADE_EXPLICIT_LOCAL_APPROVAL_REQUIRED")
	}
	if err := forwardFixed(p); err != nil {
		return r, err
	}
	if command == "upgrade-apply" {
		if CheckForwardFence() != nil {
			return r, errForwardBusy
		}
		review, err := reviewForwardLayoutUpgrade(ctx, p)
		if err != nil {
			return r, err
		}
		if review.ReviewSHA256 != reviewed {
			return r, errors.New("UPGRADE_REVIEW_CHANGED_OR_BLOCKED")
		}
		uid, _, err := ServiceIdentity(p)
		if err != nil {
			return r, err
		}
		raw, _, err := diagnosticReadFile(manifestPath(forwardLegacyPlan(p)), uint32(uid), true, 65536)
		r = ForwardUpgradeReceipt{Schema: forwardLayoutReceiptSchema, Phase: "DRAINING", Review: review}
		if err != nil || diagnosticHash(raw) != review.ManifestSHA || json.Unmarshal(raw, &r.SourceManifest) != nil {
			return r, errors.New("UPGRADE_SOURCE_MANIFEST_CHANGED")
		}
		if err = forwardOriginal(p, r, reviewed); err != nil {
			return r, err
		}
		if err = writeForwardLayoutReceipt(r); err != nil {
			return r, err
		}
	} else {
		var err error
		r, err = readForwardReceipt()
		if err != nil || r.Schema != forwardLayoutReceiptSchema {
			return r, errors.New("UPGRADE_LAYOUT_ORIGINAL_UNVERIFIED")
		}
		if err = forwardOriginal(p, r, reviewed); err != nil {
			return r, err
		}
	}
	self, err := sha("/proc/self/exe")
	if err != nil || self != r.Review.Target.SHA256 {
		return r, errors.New("UPGRADE_LAYOUT_EXACT_TARGET_COORDINATOR_REQUIRED")
	}
	if command == "upgrade-cancel-before-activation" {
		if !forwardCancellationAllowed(r) {
			return r, errors.New("UPGRADE_ACTIVATION_STARTED")
		}
		if err = verifyForwardLayoutSourceArtifacts(ctx, p, r, true); err != nil {
			return r, err
		}
		if r.Phase == "SEALED" {
			if _, err = matchForwardLayoutSeal(ctx, p, r, hostlayout.LayoutV1, true, nil); err != nil {
				return r, err
			}
		}
		if err = releaseForwardLayout(r); err != nil {
			return r, err
		}
		if err = forwardSystemctl(ctx, "start", scopedLifecycleUnitName, serviceName); err != nil {
			return r, err
		}
		if err = waitInstalledHealthy(forwardLegacyPlan(p), r.SourceManifest); err != nil {
			return r, err
		}
		r.Phase = "CANCELLED_BEFORE_ACTIVATION"
		return r, nil
	}
	if command != "upgrade-apply" && command != "upgrade-resume" {
		return r, errors.New("UPGRADE_UNKNOWN_COMMAND")
	}
	if err = forwardLayoutStage(p, r); err != nil {
		return r, err
	}
	if err = continueForwardLayout(ctx, p, &r); err != nil {
		return r, fmt.Errorf("UPGRADE_LAYOUT_PHASE_%s: %w (review upgrade-status; preserve original)", r.Phase, err)
	}
	return r, nil
}
