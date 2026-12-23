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

func readinessActiveOrUnknown(stateName string) bool {
	switch stateName {
	case "ADMITTED", "DISPATCHING", "RUNNING", "VERIFYING", "UNKNOWN":
		return true
	default:
		return false
	}
}

func readinessPinnedBoxTx(ctx context.Context, tx *sql.Tx, project, uuid, inc, resource string) bool {
	if !ownedBoxResourceLineageTx(ctx, tx, project, uuid, inc, resource) {
		return false
	}
	peer, fwd, bind, fence, err := countDeleteDependencies(ctx, tx, project, uuid)
	if err != nil || peer+fwd != 0 || bind != 1 || fence != 2 {
		return false
	}
	pinned, err := verifyDeletePinned(ctx, tx, project, uuid, inc)
	if err != nil || !pinned || requireDeletePinLineage(ctx, tx, project, uuid, inc, resource) != nil {
		return false
	}
	var gc int
	if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM exec_output_gc WHERE project=? AND state IN ('DELETE_SENT','REVIEW_REQUIRED') AND (box_uuid=? OR 'box:'||name=?)", project, uuid, resource).Scan(&gc); err != nil || gc != 0 {
		return false
	}
	return true
}

func readinessNetworkDisjointTx(ctx context.Context, tx *sql.Tx, project, leftUUID, leftInc, rightUUID, rightInc string) bool {
	var disjoint int
	err := tx.QueryRowContext(ctx, `SELECT count(*) FROM network_bindings a JOIN network_bindings b ON a.project=b.project AND a.bridge=b.bridge
 WHERE a.project=? AND a.box_uuid=? AND a.incarnation=? AND b.box_uuid=? AND b.incarnation=?
 AND a.nic='eth0' AND b.nic='eth0' AND a.state='PINNED' AND b.state='PINNED'
 AND a.acl<>b.acl AND a.mac<>b.mac AND a.ipv4<>b.ipv4 AND a.ipv6<>b.ipv6`, project, leftUUID, leftInc, rightUUID, rightInc).Scan(&disjoint)
	return err == nil && disjoint == 1
}

func readinessClaimKeysTx(ctx context.Context, tx *sql.Tx, project, originalID string) ([]string, bool) {
	rows, err := tx.QueryContext(ctx, "SELECT resource_key FROM operation_resource_claims WHERE operation_id=? AND layer=?", originalID, project)
	if err != nil {
		return nil, false
	}
	defer rows.Close()
	var claims []string
	for rows.Next() {
		var key string
		if err = rows.Scan(&key); err != nil {
			return nil, false
		}
		claims = append(claims, key)
	}
	return claims, rows.Err() == nil && len(claims) > 0
}

func ownedBoxClaimAllowed(ctx context.Context, tx *sql.Tx, project, uuid, inc, extraName, key string) bool {
	if key == "box:"+uuid {
		return true
	}
	name, ok := strings.CutPrefix(key, "box:")
	if !ok || name == "" {
		return false
	}
	if extraName != "" && name == extraName {
		return true
	}
	var current string
	if err := tx.QueryRowContext(ctx, "SELECT name FROM owned_boxes WHERE project=? AND uuid=? AND incarnation=? AND state='OWNED'", project, uuid, inc).Scan(&current); err != nil || current == "" {
		return false
	}
	if name == current {
		return true
	}
	includes, err := createNameLineageIncludes(ctx, tx, project, uuid, inc, current, name)
	return err == nil && includes
}

// Rename and root snapshot create claim only one Box. A distinct pinned Box
// can still prove readiness while that original remains unsettled. This is
// conflict isolation only, not recovery authority.
func independentReadinessBoxMutation(ctx context.Context, tx *sql.Tx, project, uuid, inc, resource string, block AdmissionBlock) bool {
	if uuid != inc || !validActivityBoxID(uuid) || !validHexID(block.OriginalID) || !readinessActiveOrUnknown(block.State) {
		return false
	}
	var action, stateName, origUUID, origInc, origResource, intent string
	if err := tx.QueryRowContext(ctx, "SELECT action,state,box_uuid,incarnation,resource_key,safe_intent FROM operations WHERE id=? AND layer=?", block.OriginalID, project).Scan(&action, &stateName, &origUUID, &origInc, &origResource, &intent); err != nil {
		return false
	}
	if stateName != block.State || origUUID == "" || origUUID == uuid || origInc != origUUID || !validActivityBoxID(origUUID) || !json.Valid([]byte(intent)) {
		return false
	}
	extraName := ""
	switch action {
	case "box_rename":
		var in struct {
			BoxID string `json:"box_id"`
			Name  string `json:"name"`
		}
		if json.Unmarshal([]byte(intent), &in) != nil || in.BoxID != origUUID || in.Name == "" {
			return false
		}
		extraName = in.Name
	case "snapshot_create":
		var in ArchiveChildIntent
		if json.Unmarshal([]byte(intent), &in) != nil || !in.Valid(action) || in.BoxID != origUUID {
			return false
		}
	default:
		return false
	}
	claims, ok := readinessClaimKeysTx(ctx, tx, project, block.OriginalID)
	if !ok {
		return false
	}
	for _, key := range claims {
		if key == resource || key == "box:"+uuid || !ownedBoxClaimAllowed(ctx, tx, project, origUUID, origInc, extraName, key) {
			return false
		}
	}
	if !readinessPinnedBoxTx(ctx, tx, project, uuid, inc, resource) || !readinessPinnedBoxTx(ctx, tx, project, origUUID, origInc, origResource) {
		return false
	}
	return readinessNetworkDisjointTx(ctx, tx, project, origUUID, origInc, uuid, inc)
}

// Volume tree copy and snapshot_copy claim volumes and at most one Box.
// An unrelated pinned Box can still prove readiness. Same-Box claims stay
// blocking. This is not recovery authority for the original.
func independentReadinessVolumeMutation(ctx context.Context, tx *sql.Tx, project, uuid, inc, resource string, block AdmissionBlock) bool {
	if uuid != inc || !validActivityBoxID(uuid) || !validHexID(block.OriginalID) || !readinessActiveOrUnknown(block.State) {
		return false
	}
	var action, stateName, intent string
	if err := tx.QueryRowContext(ctx, "SELECT action,state,safe_intent FROM operations WHERE id=? AND layer=?", block.OriginalID, project).Scan(&action, &stateName, &intent); err != nil {
		return false
	}
	if stateName != block.State || !json.Valid([]byte(intent)) {
		return false
	}
	var in VolumeIntent
	if json.Unmarshal([]byte(intent), &in) != nil {
		return false
	}
	allowed := map[string]bool{}
	involvedBox := OwnedBox{}
	switch action {
	case "volume_file_tree_import", "volume_file_tree_export":
		if !validHexID(in.VolumeID) || !validActivityBoxID(in.BoxID) {
			return false
		}
		box, err := readEnvironmentBox(ctx, tx, project, in.BoxID)
		if err != nil || box.State != "OWNED" || box.Incarnation != box.UUID {
			return false
		}
		involvedBox = box
		allowed[volumeClaim(in.VolumeID)] = true
		allowed["box:"+box.Name] = true
		allowed["box:"+box.UUID] = true
	case "volume_file_tree_copy":
		if !validHexID(in.VolumeID) || !validHexID(in.SourceVolumeID) {
			return false
		}
		allowed[volumeClaim(in.VolumeID)] = true
		allowed[volumeClaim(in.SourceVolumeID)] = true
	case "volume_snapshot_copy":
		if in.Name == "" || !validHexID(in.VolumeID) || !validHexID(in.SnapshotID) {
			return false
		}
		allowed[volumeNameClaim(in.Name)] = true
		allowed[volumeClaim(in.VolumeID)] = true
	default:
		return false
	}
	if involvedBox.UUID == uuid {
		return false
	}
	claims, ok := readinessClaimKeysTx(ctx, tx, project, block.OriginalID)
	if !ok {
		return false
	}
	for _, key := range claims {
		if key == resource || key == "box:"+uuid || !allowed[key] && !(involvedBox.UUID != "" && ownedBoxClaimAllowed(ctx, tx, project, involvedBox.UUID, involvedBox.Incarnation, "", key)) {
			return false
		}
	}
	if !readinessPinnedBoxTx(ctx, tx, project, uuid, inc, resource) {
		return false
	}
	if involvedBox.UUID != "" {
		if !readinessPinnedBoxTx(ctx, tx, project, involvedBox.UUID, involvedBox.Incarnation, "box:"+involvedBox.Name) {
			return false
		}
		if !readinessNetworkDisjointTx(ctx, tx, project, involvedBox.UUID, involvedBox.Incarnation, uuid, inc) {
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
		if independentReadinessBoxMutation(ctx, tx, project, uuid, inc, resource, b) {
			continue
		}
		if independentReadinessVolumeMutation(ctx, tx, project, uuid, inc, resource, b) {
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
