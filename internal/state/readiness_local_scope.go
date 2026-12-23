package state

import (
	"context"
	"database/sql"
	"encoding/json"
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

// An exclusive guest file transfer claims only its source and destination
// Boxes. A distinct pinned Box can still prove readiness while that original
// remains unsettled. Same-Box claims, malformed intent and shared effects
// stay blocking. This is not recovery authority for the transfer.
func independentReadinessFileTransfer(ctx context.Context, tx *sql.Tx, project, uuid, inc, resource string, block AdmissionBlock) bool {
	if uuid != inc || !validActivityBoxID(uuid) || !validHexID(block.OriginalID) {
		return false
	}
	switch block.State {
	case "ADMITTED", "DISPATCHING", "RUNNING", "VERIFYING", "UNKNOWN":
	default:
		return false
	}
	var action, stateName, intent string
	if err := tx.QueryRowContext(ctx, "SELECT action,state,safe_intent FROM operations WHERE id=? AND layer=?", block.OriginalID, project).Scan(&action, &stateName, &intent); err != nil {
		return false
	}
	if action != "box_file_transfer" || stateName != block.State || !json.Valid([]byte(intent)) {
		return false
	}
	var saved transferOriginal
	if json.Unmarshal([]byte(intent), &saved) != nil || !saved.Request.valid() {
		return false
	}
	if saved.Destination.Project != project || saved.Destination.UUID == "" || saved.Destination.Incarnation != saved.Destination.UUID || saved.Destination.Name == "" {
		return false
	}
	if saved.Request.Mode != "chunk" && saved.Request.Mode != "commit" && saved.Request.Mode != "abort" &&
		saved.Destination.UUID != saved.Request.Destination.BoxID {
		return false
	}
	involved := []OwnedBox{saved.Destination}
	if saved.Request.Mode == "copy" || saved.Request.Mode == "copy_tree" {
		if saved.Source.Project != project || saved.Source.UUID == "" || saved.Source.Incarnation != saved.Source.UUID ||
			saved.Source.Name == "" || saved.Source.UUID != saved.Request.Source.BoxID {
			return false
		}
		involved = append(involved, saved.Source)
	}
	for _, box := range involved {
		if box.UUID == uuid || resource == "box:"+box.Name || resource == "box:"+box.UUID {
			return false
		}
	}
	claimRows, err := tx.QueryContext(ctx, "SELECT resource_key FROM operation_resource_claims WHERE operation_id=? AND layer=?", block.OriginalID, project)
	if err != nil {
		return false
	}
	var claims []string
	for claimRows.Next() {
		var key string
		if err = claimRows.Scan(&key); err != nil {
			claimRows.Close()
			return false
		}
		claims = append(claims, key)
	}
	if err = claimRows.Err(); err != nil {
		claimRows.Close()
		return false
	}
	if err = claimRows.Close(); err != nil || len(claims) == 0 {
		return false
	}
	allowed := map[string]bool{}
	for _, box := range involved {
		allowed["box:"+box.Name] = true
		allowed["box:"+box.UUID] = true
	}
	if saved.Request.Mode == "from_artifact" {
		allowed[artifactClaim(saved.Request.ArtifactID)] = true
	}
	if saved.Request.Mode == "chunk" || saved.Request.Mode == "commit" || saved.Request.Mode == "abort" {
		allowed["transfer:"+saved.Request.TransferID] = true
	}
	for _, key := range claims {
		if key == resource || key == "box:"+uuid || !allowed[key] {
			return false
		}
	}
	targets := []struct{ uuid, inc, resource string }{{uuid, inc, resource}}
	for _, box := range involved {
		targets = append(targets, struct{ uuid, inc, resource string }{box.UUID, box.Incarnation, "box:" + box.Name})
	}
	for _, box := range targets {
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
	for _, box := range involved {
		var disjoint int
		err = tx.QueryRowContext(ctx, `SELECT count(*) FROM network_bindings a JOIN network_bindings b ON a.project=b.project AND a.bridge=b.bridge
 WHERE a.project=? AND a.box_uuid=? AND a.incarnation=? AND b.box_uuid=? AND b.incarnation=?
 AND a.nic='eth0' AND b.nic='eth0' AND a.state='PINNED' AND b.state='PINNED'
 AND a.acl<>b.acl AND a.mac<>b.mac AND a.ipv4<>b.ipv4 AND a.ipv6<>b.ipv6`, project, box.UUID, box.Incarnation, uuid, inc).Scan(&disjoint)
		if err != nil || disjoint != 1 {
			return false
		}
	}
	return true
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
		if independentReadinessFileTransfer(ctx, tx, project, uuid, inc, resource, b) {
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
