package state

import (
	"context"
	"database/sql"
	"errors"
	"strings"
)

// readLifecycleRecoveryPin attaches the same durable static tuple required
// by ordinary lifecycle verification. Missing modern pins and inconsistent
// fences are not permission to fall back to a generic private NIC check.
func readLifecycleRecoveryPin(ctx context.Context, q credentialRowQuery, t RecoveryTarget) (VerifiedCreateBinding, string, error) {
	var pin VerifiedCreateBinding
	var bindings, fences, originals int
	e := q.QueryRowContext(ctx, `SELECT
	 (SELECT COUNT(*) FROM network_bindings WHERE project=? AND box_uuid=?),
	 (SELECT COUNT(*) FROM network_address_fences WHERE project=? AND box_uuid=?),
	 (SELECT COUNT(*) FROM operations WHERE layer=? AND action='box_create' AND box_uuid=? AND incarnation=?)`, t.Layer, t.UUID, t.Layer, t.UUID, t.Layer, t.UUID, t.Incarnation).Scan(&bindings, &fences, &originals)
	if e != nil {
		return pin, "", e
	}
	if originals > 1 {
		return pin, "CONFLICT", nil
	}
	modern := false
	var originalID, originalState, originalResource string
	if originals == 1 {
		var intent string
		var staged bool
		e = q.QueryRowContext(ctx, `SELECT o.id,o.state,o.resource_key,o.safe_intent,EXISTS(SELECT 1 FROM operation_resource_claims c WHERE c.operation_id=o.id AND c.resource_key LIKE 'create-pin:%') FROM operations o WHERE o.layer=? AND o.action='box_create' AND o.box_uuid=? AND o.incarnation=?`, t.Layer, t.UUID, t.Incarnation).Scan(&originalID, &originalState, &originalResource, &intent, &staged)
		if e != nil {
			return pin, "", e
		}
		if originalResource == "" {
			return pin, "CONFLICT", nil
		}
		requested := strings.TrimPrefix(t.Resource, "box:")
		if requested == "" || t.Resource != "box:"+requested {
			return pin, "CONFLICT", nil
		}
		ownedName := t.Name
		var currentName string
		e = q.QueryRowContext(ctx, `SELECT name FROM owned_boxes WHERE project=? AND uuid=? AND incarnation=? AND state='OWNED'`, t.Layer, t.UUID, t.Incarnation).Scan(&currentName)
		if errors.Is(e, sql.ErrNoRows) {
			return pin, "CONFLICT", nil
		}
		if e != nil {
			return pin, "", e
		}
		if currentName == "" || (ownedName != "" && ownedName != currentName) {
			return pin, "CONFLICT", nil
		}
		ok, _, e := createNameLineageOK(ctx, q, t.Layer, t.UUID, t.Incarnation, currentName)
		if e != nil {
			return pin, "", e
		}
		if !ok {
			return pin, "CONFLICT", nil
		}
		if requested != currentName {
			includes, includeErr := createNameLineageIncludes(ctx, q, t.Layer, t.UUID, t.Incarnation, currentName, requested)
			if includeErr != nil {
				return pin, "", includeErr
			}
			if !includes {
				return pin, "CONFLICT", nil
			}
		}
		modern = staged || requiresVerifiedCreateBinding(intent)
	}
	if bindings == 0 && fences == 0 {
		if modern {
			return pin, "MISSING", nil
		}
		return pin, "LEGACY_UNPINNED", nil
	}
	if bindings == 0 || fences < 2 {
		return pin, "MISSING", nil
	}
	if bindings != 1 || fences != 2 {
		return pin, "CONFLICT", nil
	}
	e = q.QueryRowContext(ctx, `SELECT bridge,acl,mac,ipv4,ipv6 FROM network_bindings WHERE project=? AND box_uuid=? AND incarnation=? AND nic='eth0' AND state='PINNED'`, t.Layer, t.UUID, t.Incarnation).Scan(&pin.Bridge, &pin.ACL, &pin.MAC, &pin.IPv4, &pin.IPv6)
	if errors.Is(e, sql.ErrNoRows) {
		return VerifiedCreateBinding{}, "CONFLICT", nil
	}
	if e != nil {
		return VerifiedCreateBinding{}, "", e
	}
	if !pin.valid() {
		return VerifiedCreateBinding{}, "CONFLICT", nil
	}
	var exact int
	e = q.QueryRowContext(ctx, `SELECT COUNT(*) FROM network_address_fences WHERE project=? AND box_uuid=? AND incarnation=? AND bridge=? AND state='RESERVED' AND ((family='ipv4' AND address=?) OR (family='ipv6' AND address=?))`, t.Layer, t.UUID, t.Incarnation, pin.Bridge, pin.IPv4, pin.IPv6).Scan(&exact)
	if e != nil {
		return VerifiedCreateBinding{}, "", e
	}
	if exact != 2 {
		return VerifiedCreateBinding{}, "CONFLICT", nil
	}
	if modern {
		if originalState != "SUCCEEDED" && originalState != "FAILED" {
			return VerifiedCreateBinding{}, "CONFLICT", nil
		}
		// Recovered Create requires its exact linked receipt and audit;
		// a native ACK or an edited state bit alone is not
		// provenance sufficient for native lifecycle or Delete.
		lineage, e := readOwnedCreateLineage(ctx, q, t.Layer, originalID, originalState)
		if e != nil {
			return VerifiedCreateBinding{}, "", e
		}
		if !lineage {
			return VerifiedCreateBinding{}, "CONFLICT", nil
		}
		var count int
		if e = q.QueryRowContext(ctx, "SELECT COUNT(*) FROM operation_resource_claims WHERE operation_id=? AND resource_key LIKE 'create-pin:%'", originalID).Scan(&count); e != nil {
			return VerifiedCreateBinding{}, "", e
		}
		if count != 4 {
			return VerifiedCreateBinding{}, "CONFLICT", nil
		}
		for _, key := range pin.reservationKeys() {
			if e = q.QueryRowContext(ctx, "SELECT COUNT(*) FROM operation_resource_claims WHERE operation_id=? AND layer=? AND resource_key=?", originalID, t.Layer, key).Scan(&count); e != nil {
				return VerifiedCreateBinding{}, "", e
			}
			if count != 1 {
				return VerifiedCreateBinding{}, "CONFLICT", nil
			}
		}
		if e = q.QueryRowContext(ctx, "SELECT COUNT(*) FROM network_address_fences WHERE project=? AND box_uuid=? AND incarnation=? AND operation_id=?", t.Layer, t.UUID, t.Incarnation, originalID).Scan(&count); e != nil {
			return VerifiedCreateBinding{}, "", e
		}
		if count != 2 {
			return VerifiedCreateBinding{}, "CONFLICT", nil
		}
	}
	return pin, "PINNED", nil
}
