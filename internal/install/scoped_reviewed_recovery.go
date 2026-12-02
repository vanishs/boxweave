package install

import (
	"context"
	"errors"

	"github.com/vanishs/boxweave/internal/state"
)

// The wire carries only current actor credentials and a fixed review selector.
// No caller-selected project, path, settings, native command or effect.
func nativeScopedReviewedPlan(ctx context.Context, db *state.Store, project string, req NativePeerRootRequest) (NativePeerRootResponse, error) {
	var zero NativePeerRootResponse
	if req.ReviewMode == "" || nativePeerRootValidateRequest(req) != nil {
		return zero, state.ErrInvalid
	}
	if err := db.RequireReviewedRecoveryActor(ctx, req.ActorID, req.TokenID); err != nil {
		return zero, err
	}
	p := Plan{User: "boxweave", StateDir: "/var/lib/boxweave", BinaryPath: "/usr/local/bin/boxweave", UnitPath: "/etc/systemd/system/boxweave.service", Project: project, Socket: "/var/lib/incus/unix.socket.user"}
	m, e := Status(p)
	if e != nil {
		return zero, errors.New("REVIEW_INSTALLED_SCOPE_UNVERIFIED")
	}
	p.Version = m.Version
	out := NativePeerRootResponse{Status: "REVIEW_OBSERVED"}
	switch req.ReviewMode {
	case "project_repair_plan":
		r := ReviewProjectPolicy(ctx, p)
		out.ProjectPolicy = &r
	case "discard_create_plan":
		t, e := db.ReadRecoveryTarget(ctx, project, req.OperationID)
		if e != nil {
			return zero, e
		}
		if t.Action != "box_create" || t.State != "UNKNOWN" || !t.ScopedLifecycle {
			return zero, state.ErrInvalid
		}
		r := ReviewDiscardCreate(ctx, p, req.OperationID)
		out.DiscardCreate = &r
	default:
		return zero, state.ErrInvalid
	}
	if e = db.RequireReviewedRecoveryActor(ctx, req.ActorID, req.TokenID); e != nil {
		return zero, e
	}
	return out, nil
}

func NativeScopedReviewedPlanCall(ctx context.Context, mode, id, actor, token string) (*ProjectPolicyReview, *DiscardCreateReview, error) {
	if mode != "project_repair_plan" && mode != "discard_create_plan" {
		return nil, nil, state.ErrInvalid
	}
	out, e := nativeScopedRootCall(ctx, NativePeerRootRequest{OperationID: id, ReviewMode: mode, ActorID: actor, TokenID: token})
	if e != nil {
		return nil, nil, e
	}
	if out.Error != "" || out.Status != "REVIEW_OBSERVED" || out.ScopedPeer != nil || out.ScopedLifecycle != nil || out.ScopedLifecycleRecovery != nil {
		return nil, nil, errors.New("REVIEW_ROOT_OBSERVATION_UNVERIFIED")
	}
	if mode == "project_repair_plan" && out.ProjectPolicy != nil && out.DiscardCreate == nil {
		return out.ProjectPolicy, nil, nil
	}
	if mode == "discard_create_plan" && out.DiscardCreate != nil && out.ProjectPolicy == nil && out.DiscardCreate.OriginalID == id {
		return nil, out.DiscardCreate, nil
	}
	return nil, nil, errors.New("REVIEW_ROOT_REPLY_MISMATCH")
}
