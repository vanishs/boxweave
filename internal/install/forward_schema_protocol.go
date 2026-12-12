package install

import (
	"context"
	"errors"

	"github.com/vanishs/boxweave/internal/state"
)

// The current candidate uses the integrated reviewed migration coordinator.
// Installed acceptance remains a separate release gate; this is not a
// configurable runtime setting.
const forwardSchemaCoordinatorIntegrated = true

func forwardKnownSchemaLineage(b BuildIdentity) bool {
	return (b.StateSchema == 8 && b.ForwardBaseline == legacyForwardBaseline) || (b.StateSchema == ForwardStateSchema && b.ForwardBaseline == ForwardBaseline)
}

func forwardManifestSchemaMatches(m Manifest, b BuildIdentity) bool {
	if !forwardKnownSchemaLineage(b) || m.ForwardBaseline != b.ForwardBaseline {
		return false
	}
	// Published v8 manifests did not have a state_schema member. Do not
	// reinterpret absence for any future lineage.
	if b.StateSchema == 8 {
		return m.StateSchema == 0 || m.StateSchema == 8
	}
	return m.StateSchema == b.StateSchema
}

func forwardSchemaRouteFor(from, to ForwardUpgradeIdentity) ([]state.ForwardSchemaStep, error) {
	if !forwardKnownSchemaLineage(from.Build) || !forwardKnownSchemaLineage(to.Build) {
		return nil, errors.New("UPGRADE_UNSUPPORTED_BASELINE: fresh compatible baseline required")
	}
	if from.Build.StateSchema == to.Build.StateSchema {
		return nil, nil
	}
	if from.Build.StateSchema > to.Build.StateSchema && !schemaDowngradeTarget(to) {
		return nil, errors.New("DOWNGRADE_TARGET_COMPATIBILITY_UNVERIFIED")
	}
	route, err := state.ForwardSchemaRoute(from.Build.StateSchema, to.Build.StateSchema)
	if err != nil || len(route) != 1 {
		return nil, errors.New("UPGRADE_UNSUPPORTED_SCHEMA_ROUTE")
	}
	return route, nil
}

func forwardReviewSchemaFor(route []state.ForwardSchemaStep, project ...bool) int {
	if len(route) != 0 || (len(project) == 1 && project[0]) {
		return 2
	}
	return 1
}
func forwardReceiptSchemaFor(route []state.ForwardSchemaStep, project ...bool) int {
	if len(route) != 0 || (len(project) == 1 && project[0]) {
		return forwardMigrationReceiptSchema
	}
	return forwardReceiptSchema
}
func forwardReceiptPhaseValid(phase string, migration bool) bool {
	switch phase {
	case "DRAINING", "SEALED", "ACTIVATING", "STARTING", "COMPLETE":
		return true
	case "MIGRATING":
		return migration
	default:
		return false
	}
}

// MIGRATING is durably published before the transaction. Only that phase
// can observe either exact endpoint, since commit acknowledgement may
// have been interrupted. Activation and startup require the target.
func forwardReceiptSchemaEndpoints(r ForwardUpgradeReceipt) []int {
	from, to := r.Review.Source.Build.StateSchema, r.Review.Target.Build.StateSchema
	if len(r.Review.SchemaRoute) == 0 {
		return []int{from}
	}
	switch r.Phase {
	case "DRAINING", "SEALED":
		return []int{from}
	case "MIGRATING":
		return []int{from, to}
	case "ACTIVATING", "STARTING", "COMPLETE":
		return []int{to}
	default:
		return nil
	}
}

func forwardReceiptLedger(ctx context.Context, p Plan, cold bool, r ForwardUpgradeReceipt) (state.MaintenanceLedger, string, int, error) {
	for _, v := range forwardReceiptSchemaEndpoints(r) {
		l, digest, err := forwardLedgerVersion(ctx, p, cold, r.Review, v)
		if err == nil {
			return l, digest, v, nil
		}
		if len(r.Review.SchemaRoute) == 0 {
			return l, digest, v, err
		}
	}
	return state.MaintenanceLedger{}, "", 0, errors.New("UPGRADE_SCHEMA_ENDPOINT_UNVERIFIED")
}

// A migration original becomes irreversible before dispatch, not after
// acknowledgement. A cancellation must never restart an old binary on v9.
func forwardCancellationAllowed(r ForwardUpgradeReceipt) bool {
	return r.Phase == "DRAINING" || r.Phase == "SEALED"
}

// The existing coordinator owns the exclusive request and lifetime locks.
// Persist MIGRATING before any worker dispatch. After uncertain commit,
// observe the exact endpoint before deciding whether any write is needed.
// The proof callback must independently match sealed ledger/files/native.
func advanceForwardSchemaActivation(r *ForwardUpgradeReceipt, observed int, persist func(ForwardUpgradeReceipt) error, migrate, verify func() error) error {
	if len(r.Review.SchemaRoute) != 0 || r.Review.ProjectEvolution != nil {
		source, target := r.Review.Source.Build.StateSchema, r.Review.Target.Build.StateSchema
		if r.Phase == "SEALED" {
			if observed != source {
				return errors.New("UPGRADE_SOURCE_SCHEMA_CHANGED")
			}
			next := *r
			next.Phase = "MIGRATING"
			if err := persist(next); err != nil {
				return err
			}
			*r = next
		}
		switch r.Phase {
		case "MIGRATING":
			switch observed {
			case source:
				if err := migrate(); err != nil {
					return err
				}
			case target:
				// Commit already observed. Never dispatch the worker again.
			default:
				return errors.New("UPGRADE_SCHEMA_ENDPOINT_UNVERIFIED")
			}
			if err := verify(); err != nil {
				return err
			}
		case "ACTIVATING":
			if observed != target {
				return errors.New("UPGRADE_TARGET_SCHEMA_UNVERIFIED")
			}
		default:
			return errors.New("UPGRADE_SCHEMA_PHASE_UNVERIFIED")
		}
	}
	next := *r
	next.Phase = "ACTIVATING"
	if err := persist(next); err != nil {
		return err
	}
	*r = next
	return nil
}
