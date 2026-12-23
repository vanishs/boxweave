package control

import (
	"context"

	"github.com/vanishs/boxweave/internal/state"
)

func pausedBoxFailure() ToolFailure {
	return failure("BOX_PAUSED", "RESOURCE_PRECONDITION", "NOT_ADMITTED",
		"This Box is paused. Resume or stop it before guest work, files, update, wait_ready, start, restart, volume attach, delete or new forwards.",
		state.NextAction{Kind: "READ_STATUS", Tool: "box_get"})
}

func stoppedBoxFailure() ToolFailure {
	return failure("BOX_REQUIRES_STOPPED", "RESOURCE_PRECONDITION", "NOT_ADMITTED",
		"Stop this Box before rename or snapshot restore.",
		state.NextAction{Kind: "READ_STATUS", Tool: "box_get"})
}

// refusePausedBox rejects new guest work while Frozen. Exact original replay
// must run first so a later pause cannot hide an already admitted receipt.
func (s *Service) refusePausedBox(ctx context.Context, box state.OwnedBox) error {
	if box.Name == "" || box.UUID == "" {
		return state.ErrInvalid
	}
	observed, _, err := s.Native.GetExactBox(ctx, box.Name, box.UUID)
	if err != nil {
		return err
	}
	if observed.NativeState == "Frozen" {
		return pausedBoxFailure()
	}
	return nil
}

// refuseUnstoppedBox rejects rename and snapshot restore unless the Box is
// Stopped. Frozen is reported as BOX_PAUSED so callers resume or stop first.
func (s *Service) refuseUnstoppedBox(ctx context.Context, box state.OwnedBox) error {
	if box.Name == "" || box.UUID == "" {
		return state.ErrInvalid
	}
	observed, _, err := s.Native.GetExactBox(ctx, box.Name, box.UUID)
	if err != nil {
		return err
	}
	if observed.NativeState == "Frozen" {
		return pausedBoxFailure()
	}
	if observed.NativeState != "Stopped" {
		return stoppedBoxFailure()
	}
	return nil
}
