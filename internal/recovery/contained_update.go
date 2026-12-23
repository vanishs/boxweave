package recovery

import (
	"context"
	"github.com/vanishs/boxweave/internal/state"
)

// Only the explicit local plan/apply path invokes this observer. Ordinary
// operation_recover and automatic recovery continue to refuse expired
// receipt settlement; a digest never gives remote claim-release authority.
func (s Service) observeLocalReviewed(ctx context.Context, t state.RecoveryTarget) (View, state.RecoveryProof) {
	v, p := s.observe(ctx, t, "")
	if p.Kind == state.RecoveryApproval &&
		(p.Reason == "ORIGINAL_NATIVE_ACK_MISSING" || p.Reason == "ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE") &&
		t.State == "UNKNOWN" && !t.Released && !t.DependentDelete && t.LifecyclePinStatus == "PINNED" &&
		t.OwnedState == "OWNED" && t.UUID != "" && t.Incarnation == t.UUID && state.IsContainedLocalIntent(t) {
		switch t.Action {
		case "box_start", "box_stop", "box_restart", "box_pause", "box_resume", "box_update":
			if n, ok := s.Native.(interface {
				ObserveContainedLocal(context.Context, string, string, string, string, string, string, string, string) (string, error)
			}); ok {
				b := t.LifecycleBinding
				f, err := n.ObserveContainedLocal(ctx, t.Name, t.UUID, t.NativeID, b.Bridge, b.ACL, b.MAC, b.IPv4, b.IPv6)
				if err == nil && len(f) == 64 {
					v.Disposition, v.Reason = state.RecoveryCloseLocal, state.ContainedLocalClosureReason
					v.NativeObservation = "STOPPED_PINNED_IDLE_PROJECT_OUTCOME_UNPROVED"
					v.ProposedAction = state.RecoveryCloseLocal
					return v, state.RecoveryProof{Kind: state.RecoveryCloseLocal, Reason: v.Reason, UUID: t.UUID, NativeID: t.NativeID, Fingerprint: f, LifecycleBinding: b}
				}
			}
		}
	}
	if p.Kind != state.RecoveryApproval || p.Reason != "ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE" || t.Action != "box_update" ||
		t.State != "UNKNOWN" || t.Released || t.DependentDelete || t.LifecyclePinStatus != "PINNED" || t.OwnedState != "OWNED" || t.UUID == "" || t.Incarnation != t.UUID || t.NativeID == "" {
		return v, p
	}
	n, ok := s.Native.(interface {
		ObserveContainedUpdate(context.Context, string, string, string, string, string, string, string, string) (string, error)
	})
	if !ok {
		return v, p
	}
	b := t.LifecycleBinding
	f, e := n.ObserveContainedUpdate(ctx, t.Name, t.UUID, t.NativeID, b.Bridge, b.ACL, b.MAC, b.IPv4, b.IPv6)
	if e != nil || f == "" {
		return v, p
	}
	v.Disposition, v.Reason = state.RecoveryReleaseUpdate, state.ContainedUpdateReleaseReason
	v.NativeObservation = "EXPIRED_RECEIPT_IDLE_STOPPED_PINNED_BOX"
	v.ProposedAction = state.RecoveryReleaseUpdate
	p = state.RecoveryProof{Kind: state.RecoveryReleaseUpdate, Reason: v.Reason, UUID: t.UUID, NativeID: t.NativeID, Fingerprint: f, LifecycleBinding: b}
	return v, p
}
