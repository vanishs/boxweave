package state

import (
	"context"
	"database/sql"

	"github.com/vanishs/boxweave/internal/endpoint"
)

// Retain the old exact-forward history oracle without the retired IPv4
// allocation tables. A revoked bit alone is not proof of settlement.
// Unlock does not rewrite a leftover UNKNOWN forward; that history is not
// a live fence once the original has a protection-release witness.
// Later Create or Box Delete may then mark that leftover REVOKED so the
// listener slot can be reused. The original stays UNKNOWN.
// The caller separately verifies complete native retirement.
func scopedRetiredForwardInvalidSQL(released string) string {
	return `(
 f.incarnation!=b.incarnation OR (f.state!='REVOKED' AND NOT (` + unlockedUnknownForwardAliasSQL(released, "f") + `))
 OR length(f.forward_id)!=32 OR f.forward_id GLOB '*[^0-9a-f]*'
 OR f.native_device!='bwpf-'||substr(f.forward_id,1,16)
 OR NOT EXISTS (SELECT 1 FROM operations c WHERE c.id=f.forward_id AND c.layer=f.project AND c.box_uuid=f.box_uuid AND c.incarnation=f.incarnation
  AND c.action='endpoint_forward_create' AND substr(c.resource_key,1,4)='box:'
  AND json_valid(c.safe_intent) AND json_extract(c.safe_intent,'$.box_id')=f.box_uuid
  AND ((c.state IN ('FAILED','CANCELLED') AND c.native_operation_id='' AND f.operation_id=c.id)
       OR (c.state='SUCCEEDED' AND c.native_operation_id!=''
          AND EXISTS (SELECT 1 FROM operations d WHERE d.id=f.operation_id AND d.layer=f.project AND d.box_uuid=f.box_uuid AND d.incarnation=f.incarnation
           AND d.action='endpoint_forward_delete' AND d.state='SUCCEEDED' AND d.native_operation_id!=''
           AND substr(d.resource_key,1,4)='box:' AND json_valid(d.safe_intent) AND json_extract(d.safe_intent,'$.forward_id')=f.forward_id))
       OR (f.state IN ('UNKNOWN','PENDING','REVOKED') AND EXISTS (SELECT 1 FROM operations o WHERE o.id=f.operation_id AND (` + released + `)))))
 )`
}

// Check all retained claims within the same read-only retirement snapshot.
// An orphan or foreign incarnation is never accepted as historical proof.
func checkScopedRetiredForwardHistory(ctx context.Context, tx *sql.Tx, project string) error {
	return checkScopedForwardHistory(ctx, tx, project, false)
}

// Exceptional archive observation also retains exact revoked Forward
// history of still-owned Boxes. The ordinary retired-only gate is unchanged.
func checkScopedOfflineForwardHistory(ctx context.Context, tx *sql.Tx, project string) error {
	return checkScopedForwardHistory(ctx, tx, project, true)
}

func checkScopedForwardHistory(ctx context.Context, tx *sql.Tx, project string, allowOwned bool) error {
	ownerState := "b.state!='DELETED'"
	if allowOwned {
		ownerState = "b.state NOT IN ('DELETED','OWNED')"
	}
	released, err := effectiveClaimReleasedPredicate(ctx, tx)
	if err != nil {
		return err
	}
	var n int
	err = tx.QueryRowContext(ctx, `SELECT count(*) FROM forward_claims f
 LEFT JOIN owned_boxes b ON b.project=f.project AND b.uuid=f.box_uuid AND b.incarnation=f.incarnation
 WHERE f.project=? AND (b.uuid IS NULL OR `+ownerState+` OR `+scopedRetiredForwardInvalidSQL(released)+`)`, project).Scan(&n)
	if err != nil {
		return err
	}
	if n != 0 {
		return ErrResourceLocked
	}
	rows, err := tx.QueryContext(ctx, "SELECT "+forwardColumns+" FROM forward_claims WHERE project=?", project)
	if err != nil {
		return err
	}
	defer rows.Close()
	for rows.Next() {
		f, e := scanForward(rows)
		if e != nil {
			return e
		}
		var raw, originalState string
		if !validHexID(f.OperationID) || tx.QueryRowContext(ctx, "SELECT safe_intent,state FROM operations WHERE id=?", f.ForwardID).Scan(&raw, &originalState) != nil || !matchesForwardCreateIntent(raw, f) {
			return ErrResourceLocked
		}
		if f.State == "UNKNOWN" || f.State == "PENDING" || (f.State == "REVOKED" && originalState == "UNKNOWN") {
			var unlocked int
			if tx.QueryRowContext(ctx, "SELECT CASE WHEN EXISTS(SELECT 1 FROM operations o WHERE o.id=? AND ("+released+")) THEN 1 ELSE 0 END", f.OperationID).Scan(&unlocked) != nil || unlocked != 1 {
				return ErrResourceLocked
			}
			continue
		}
		if f.Endpoints.Listen.Type == endpoint.Unix {
			v := f.SocketEvidence
			if originalState == "SUCCEEDED" {
				if !sameOriginalSocket(v.Created, v.DeleteBefore) || !validSocketObservation(v.Deleted, false) || !v.DeleteBefore.SameDirectory(v.Deleted) {
					return ErrResourceLocked
				}
			} else if v.Created.Present || v.DeleteBefore.Present || v.Deleted.Directory.Inode != 0 {
				return ErrResourceLocked
			}
		}
	}
	return rows.Err()
}
