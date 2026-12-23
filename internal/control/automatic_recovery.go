package control

import (
	"context"
	"errors"
	"log/slog"
	"time"

	"github.com/vanishs/boxweave/internal/install"
	"github.com/vanishs/boxweave/internal/state"
)

const automaticRecoveryInterval = time.Minute
const automaticRecoveryGrace = 2 * time.Minute
const attachedRestartWatch = 90 * time.Second
const attachedRestartPoll = 2 * time.Second

// Incus terminal receipts are transient. Make one bounded, read-only
// attempt after the worker has returned from its native effect/verifier;
// the durable periodic scan is a fallback, not a replay of that worker.
func (s *Service) reconcileRecentOriginal(id string) {
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	t, e := s.Store.ReadRecoveryTarget(ctx, s.Native.Project, id)
	if e != nil || !state.AutomaticRecoveryEligible(t) {
		return
	}
	switch t.Action {
	case "box_exec", "box_start", "box_restart", "box_stop", "box_pause", "box_resume", "box_update", "box_rename":
	default:
		return // complete Root journals are handled by the slower scan
	}
	release, e := install.AcquireForwardRequest()
	if e != nil {
		return
	}
	defer release()
	if install.CheckOfflineRetirementFence() != nil || install.CheckScopedRetirementFence() != nil {
		return
	}
	settled, e := s.recoveryObserver(s.Native.Project).AutomaticReconcile(ctx, id)
	if e == nil && settled {
		slog.InfoContext(ctx, "automatic_recovery_settled", "operation_id", id)
	}
}

// Capture attached Exec terminal evidence while the Incus receipt still
// exists after a controller restart. Inspect remains read-only; this
// writer path only records the already-observed guest exit.
func (s *Service) persistRestartedAttachedExecEvidence() {
	if s.Store == nil || s.Native.Project == "" {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	ids, err := s.Store.UnknownAttachedExecIDs(ctx, s.Native.Project, 32)
	if err != nil {
		return
	}
	observer := s.recoveryObserver(s.Native.Project)
	for _, id := range ids {
		if ctx.Err() != nil {
			return
		}
		t, e := s.Store.ReadRecoveryTarget(ctx, s.Native.Project, id)
		if e != nil {
			continue
		}
		observer.PersistAttachedTerminalIfPresent(ctx, t)
		attempt, stop := context.WithTimeout(ctx, 8*time.Second)
		settled, e := observer.AutomaticReconcile(attempt, id)
		stop()
		if e == nil && settled {
			slog.InfoContext(ctx, "automatic_recovery_settled", "operation_id", id)
		}
	}
}

// Restart can mark attached Exec UNKNOWN before the guest command ends.
// Incus receipts often expire well before the 2-minute automatic grace,
// so keep capturing a still-present terminal exit for a short window.
func (s *Service) watchRestartedAttachedExecEvidence(ctx context.Context) {
	if s.Store == nil || s.Native.Project == "" {
		return
	}
	deadline := time.Now().Add(attachedRestartWatch)
	ticker := time.NewTicker(attachedRestartPoll)
	defer ticker.Stop()
	for {
		s.persistRestartedAttachedExecEvidence()
		ids, err := s.Store.UnknownAttachedExecIDs(ctx, s.Native.Project, 32)
		if err == nil && len(ids) == 0 {
			return
		}
		if time.Now().After(deadline) {
			return
		}
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
	}
}

func (s *Service) automaticRecoveryLoop(ctx context.Context) {
	ticker := time.NewTicker(automaticRecoveryInterval)
	defer ticker.Stop()
	cursor := ""
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			// Same maintenance admission gate as HTTP and retention. No
			// independent host scheduler, native dispatch, or recovery approval.
			func() {
				release, e := install.AcquireForwardRequest()
				if e != nil {
					return
				}
				defer release()
				if install.CheckOfflineRetirementFence() != nil || install.CheckScopedRetirementFence() != nil {
					return
				}
				s.persistRestartedAttachedExecEvidence()
				work, cancel := context.WithTimeout(ctx, 40*time.Second)
				defer cancel()
				ids, e := s.Store.AutomaticRecoveryCandidates(work, s.Native.Project, cursor, time.Now().Add(-automaticRecoveryGrace), 8)
				if e != nil {
					return
				}
				if len(ids) == 0 {
					cursor = ""
					return
				}
				observer := s.recoveryObserver(s.Native.Project)
				for _, id := range ids {
					if work.Err() != nil {
						return
					}
					attempt, stop := context.WithTimeout(work, 12*time.Second)
					settled, e := observer.AutomaticReconcile(attempt, id)
					stop()
					cursor = id
					if e != nil {
						if !errors.Is(e, state.ErrResourceLocked) && !errors.Is(e, state.ErrConflict) && !errors.Is(e, state.ErrNotFound) && work.Err() == nil {
							slog.DebugContext(work, "automatic_recovery_deferred", "operation_id", id)
						}
						continue
					}
					if settled {
						slog.InfoContext(work, "automatic_recovery_settled", "operation_id", id)
					}
				}
				if len(ids) < 8 {
					cursor = ""
				}
			}()
		}
	}
}
