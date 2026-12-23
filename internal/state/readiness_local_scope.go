package state

import (
	"context"
	"database/sql"
	"strings"
)

// A local power/metadata/exec original cannot affect the probe of a distinct
// pinned Box when both claim and network dependency scopes are proved.
// This is conflict isolation only, not evidence of original outcome or
// permission to dispatch on the original Box.
func independentReadinessLocalOriginal(ctx context.Context, tx *sql.Tx, project, uuid, inc, resource string, block AdmissionBlock) bool {
	if block.State != "UNKNOWN" || uuid != inc || !validActivityBoxID(uuid) {
		return false
	}
	proof, err := readLocalOriginalScopeTx(ctx, tx, project, block.OriginalID, true)
	if err != nil || proof.Impact != ImpactBoxLocal {
		return false
	}
	t := proof.Original.Target
	if t.UUID == uuid || t.Resource == resource {
		return false
	}
	for _, box := range []struct{ uuid, inc, resource string }{{uuid, inc, resource}, {t.UUID, t.Incarnation, t.Resource}} {
		if !ownedBoxResourceLineageTx(ctx, tx, project, box.uuid, box.inc, box.resource) {
			return false
		}
		peer, fwd, bind, fence, err := countDeleteDependencies(ctx, tx, project, box.uuid)
		if err != nil || peer+fwd != 0 || bind != 1 || fence != 2 {
			return false
		}
		pinned, err := verifyDeletePinned(ctx, tx, project, box.uuid, box.inc)
		if err != nil || !pinned || requireDeletePinLineage(ctx, tx, project, box.uuid, box.inc, box.resource) != nil {
			return false
		}
		var gc int
		if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM exec_output_gc WHERE project=? AND state IN ('DELETE_SENT','REVIEW_REQUIRED') AND (box_uuid=? OR 'box:'||name=?)", project, box.uuid, box.resource).Scan(&gc); err != nil || gc != 0 {
			return false
		}
	}
	var disjoint int
	err = tx.QueryRowContext(ctx, `SELECT count(*) FROM network_bindings a JOIN network_bindings b ON a.project=b.project AND a.bridge=b.bridge
 WHERE a.project=? AND a.box_uuid=? AND a.incarnation=? AND b.box_uuid=? AND b.incarnation=?
 AND a.nic='eth0' AND b.nic='eth0' AND a.state='PINNED' AND b.state='PINNED'
 AND a.acl<>b.acl AND a.mac<>b.mac AND a.ipv4<>b.ipv4 AND a.ipv6<>b.ipv6`, project, t.UUID, t.Incarnation, uuid, inc).Scan(&disjoint)
	return err == nil && disjoint == 1
}

func ownedBoxResourceLineageTx(ctx context.Context, tx *sql.Tx, project, uuid, inc, resource string) bool {
	var name string
	if err := tx.QueryRowContext(ctx, "SELECT name FROM owned_boxes WHERE project=? AND uuid=? AND incarnation=? AND state='OWNED'", project, uuid, inc).Scan(&name); err != nil || name == "" {
		return false
	}
	if resource == "box:"+name {
		return true
	}
	from, ok := strings.CutPrefix(resource, "box:")
	if !ok || from == "" {
		return false
	}
	includes, err := createNameLineageIncludes(ctx, tx, project, uuid, inc, name, from)
	return err == nil && includes
}

// Read the complete bounded blocking set before consulting typed proofs.
// Never omit an active or shared original. Retain the existing single
// scoped-Create exception for the Exec readiness point-of-use path.
func readinessScopedBlocker(ctx context.Context, tx *sql.Tx, project, uuid, inc, resource string, allowCreate bool, query string, args ...any) error {
	rows, err := tx.QueryContext(ctx, query+" ORDER BY (o.state='UNKNOWN') DESC,o.created_at,o.id LIMIT 129", args...)
	if err != nil {
		return err
	}
	var blockers []AdmissionBlock
	for rows.Next() {
		var b AdmissionBlock
		if err = rows.Scan(&b.OriginalID, &b.State); err != nil {
			rows.Close()
			return err
		}
		if !validHexID(b.OriginalID) || !validOperationState(b.State) {
			rows.Close()
			return ErrResourceLocked
		}
		blockers = append(blockers, b)
	}
	err = rows.Err()
	closeErr := rows.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	if len(blockers) > 128 {
		return blockers[0]
	}
	for _, b := range blockers {
		if independentReadinessLocalOriginal(ctx, tx, project, uuid, inc, resource, b) {
			continue
		}
		if allowCreate && independentUnknownCreateForBox(ctx, tx, b, project, uuid, inc, resource) {
			allowCreate = false
			continue
		}
		return b
	}
	return nil
}
