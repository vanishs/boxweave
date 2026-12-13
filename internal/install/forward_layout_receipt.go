package install

import (
	"errors"
	"strconv"
	"strings"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

func validateForwardLayoutReceipt(r ForwardUpgradeReceipt) error {
	review := r.Review
	m := r.SourceManifest
	direction, err := forwardUpgradeTransition(review.Source, review.Target)
	if r.Schema != forwardLayoutReceiptSchema || r.CandidateState != "" || r.RecoveryHint != "" ||
		err != nil || direction != "FORWARD" || !validForwardLayoutReview(review) ||
		review.Baseline != ForwardBaseline || review.ReviewSHA256 != forwardReviewDigest(review) ||
		!validRetirementReviewSHA(review.HostSHA256) || !validRetirementReviewSHA(review.ManifestSHA) ||
		(review.UnitOverlaySHA256 != "" && !validRetirementReviewSHA(review.UnitOverlaySHA256)) ||
		!forwardManifestSchemaMatches(m, review.Source.Build) || m.Schema != manifestSchema ||
		m.ScopedPeerMode != nativePeerFreshMode || m.Project != review.Project || m.ServiceUser != "boxweave" ||
		m.StateDir != hostlayout.V1StateDir || m.BinaryPath != "/usr/local/bin/boxweave" ||
		m.Socket != "/var/lib/incus/unix.socket.user" || m.Version != review.Source.Build.Version ||
		m.BuildCommit != review.Source.Build.Commit || m.BinarySHA256 != review.Source.SHA256 ||
		m.UnitSHA256 != review.UnitSHA256 || m.RestartRequired || m.RetirementUnitSHA256 != "" ||
		!forwardReceiptPhaseValid(r.Phase, true) {
		return errors.New("UPGRADE_LAYOUT_RECEIPT_IDENTITY_UNVERIFIED")
	}
	if !strings.HasPrefix(review.Project, "user-") {
		return errors.New("UPGRADE_LAYOUT_RECEIPT_PROJECT_UNVERIFIED")
	}
	uid, err := strconv.ParseUint(strings.TrimPrefix(review.Project, "user-"), 10, 32)
	if err != nil || uid == 0 || review.Project != "user-"+strconv.FormatUint(uid, 10) {
		return errors.New("UPGRADE_LAYOUT_RECEIPT_PROJECT_UNVERIFIED")
	}
	if r.NativeBefore != nil && !r.NativeBefore.valid() {
		return errors.New("UPGRADE_LAYOUT_NATIVE_WITNESS_INVALID")
	}
	if r.Phase == "DRAINING" {
		if r.LayoutMove != nil || r.LedgerSHA256 != "" || r.FilesSHA256 != "" || r.NativeAfter != nil {
			return errors.New("UPGRADE_LAYOUT_PREMATURE_COLD_INTENT")
		}
		return nil
	}
	if r.LayoutMove == nil || !r.LayoutMove.valid(uint32(uid), r.LayoutMove.State.GID) ||
		r.NativeBefore == nil || !validRetirementReviewSHA(r.LedgerSHA256) || !validRetirementReviewSHA(r.FilesSHA256) {
		return errors.New("UPGRADE_LAYOUT_COLD_INTENT_UNVERIFIED")
	}
	switch r.Phase {
	case "SEALED":
		if r.LayoutMove.Step != 0 {
			return errors.New("UPGRADE_LAYOUT_PREMATURE_MOVE")
		}
	case "MIGRATING":
	default:
		if r.LayoutMove.Step != forwardLayoutSequenceDone {
			return errors.New("UPGRADE_LAYOUT_MOVE_INCOMPLETE")
		}
	}
	if r.Phase == "COMPLETE" {
		if r.NativeAfter == nil || !forwardNativeMatches(*r.NativeBefore, *r.NativeAfter) {
			return errors.New("UPGRADE_LAYOUT_POSTFLIGHT_WITNESS_CHANGED")
		}
	} else if r.NativeAfter != nil {
		return errors.New("UPGRADE_LAYOUT_PREMATURE_POSTFLIGHT")
	}
	return nil
}
