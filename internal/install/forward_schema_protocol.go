package install

import (
	"context"
	"errors"

	"github.com/vanishs/boxweave/internal/state"
)

// Temporary source-development gate. Remove only in the commit that wires
// the exact original's exclusive fence and service-identity writer into
// continueForward, including interruption and cancellation tests. It is
// not a configurable runtime setting or alternate authorization.
const forwardSchemaCoordinatorIntegrated = false

func forwardKnownSchemaLineage(b BuildIdentity) bool {
	return b.StateSchema == 8 && b.ForwardBaseline == legacyForwardBaseline ||
		b.StateSchema == 9 && b.ForwardBaseline == schema9ForwardBaseline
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
	if from.Build.StateSchema != 8 || to.Build.StateSchema != 9 {
		return nil, errors.New("UPGRADE_UNSUPPORTED_SCHEMA_ROUTE")
	}
	route, err := state.ForwardSchemaRoute(from.Build.StateSchema, to.Build.StateSchema)
	if err != nil || len(route) != 1 {
		return nil, errors.New("UPGRADE_UNSUPPORTED_SCHEMA_ROUTE")
	}
	return route, nil
}

func forwardReviewSchemaFor(route []state.ForwardSchemaStep) int {
	if len(route) != 0 {
		return 2
	}
	return 1
}
func forwardReceiptSchemaFor(route []state.ForwardSchemaStep) int {
	if len(route) != 0 {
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
