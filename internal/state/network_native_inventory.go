package state

import (
	"context"
	"database/sql"
	"github.com/vanishs/boxweave/internal/networklimits"
)

// NativeNetworkBox is a read-only, project-scoped SQLite observation.
// Inconsistent rows never authorize native mutation or adoption.
type NativeNetworkBox struct {
	UUID, Incarnation, Name, OriginalID, OriginalState, OriginalResource string
	OriginalCount, BindingCount                                          int
	OriginalProof, NameLineageOK                                         bool
	NIC, Bridge, ACL, MAC, IPv4, IPv6, BindingState                      string
	FenceCount, FenceIPv4, FenceIPv6                                     int
}

// VerifiedCreateOwnership describes durable identity, not successful startup.
// OriginalProof is computed from the exact original event, recovery/audit
// lineage and static reservation; FAILED alone never qualifies.
func (b NativeNetworkBox) VerifiedCreateOwnership() bool {
	return b.OriginalCount == 1 && b.OriginalProof &&
		(b.OriginalState == "SUCCEEDED" || b.OriginalState == "FAILED")
}

type NativeNetworkLedger struct {
	Project                                 string
	Boxes                                   []NativeNetworkBox
	OrphanBindings, OrphanFences, Unsettled int
}

// ReadNativeNetworkLedger reads current owned Boxes, exact Create lineages,
// bindings and fences in one consistent bounded read-only transaction.
func (s *Store) ReadNativeNetworkLedger(ctx context.Context, project string) (NativeNetworkLedger, error) {
	var out NativeNetworkLedger
	if !auditName(project) || project == "default" {
		return out, ErrInvalid
	}
	tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return out, e
	}
	defer tx.Rollback()
	out, e = readNativeNetworkLedgerTx(ctx, tx, project)
	if e != nil {
		return out, e
	}
	return out, tx.Commit()
}
func readNativeNetworkLedgerTx(ctx context.Context, tx *sql.Tx, project string) (NativeNetworkLedger, error) {
	var out NativeNetworkLedger
	out.Project = project
	rows, e := tx.QueryContext(ctx, `SELECT uuid,incarnation,name FROM owned_boxes
 WHERE project=? AND state='OWNED' ORDER BY uuid LIMIT ?`, project, networklimits.MaxProjectBoxes+1)
	if e != nil {
		return NativeNetworkLedger{}, e
	}
	for rows.Next() {
		var v NativeNetworkBox
		if e = rows.Scan(&v.UUID, &v.Incarnation, &v.Name); e != nil {
			break
		}
		if len(out.Boxes) >= networklimits.MaxProjectBoxes {
			e = ErrResourceLocked
			break
		}
		out.Boxes = append(out.Boxes, v)
	}
	if e == nil {
		e = rows.Err()
	}
	if ce := rows.Close(); e == nil {
		e = ce
	}
	if e != nil {
		return NativeNetworkLedger{}, e
	}
	creates, e := loadNativeLedgerCreates(ctx, tx, project)
	if e != nil {
		return NativeNetworkLedger{}, e
	}
	bindings, e := loadNativeLedgerBindings(ctx, tx, project)
	if e != nil {
		return NativeNetworkLedger{}, e
	}
	fences, e := loadNativeLedgerFences(ctx, tx, project)
	if e != nil {
		return NativeNetworkLedger{}, e
	}
	for i := range out.Boxes {
		v := &out.Boxes[i]
		originals := creates[nativeLedgerCreateKey(v.UUID, v.Incarnation)]
		if len(originals) > 2 {
			originals = originals[:2]
		}
		for _, original := range originals {
			v.OriginalCount++
			if v.OriginalCount == 1 {
				v.OriginalID, v.OriginalState, v.OriginalResource = original.id, original.state, original.resource
			}
		}
		boxBindings := bindings[v.UUID]
		if len(boxBindings) > 2 {
			boxBindings = boxBindings[:2]
		}
		for _, binding := range boxBindings {
			v.BindingCount++
			if v.BindingCount == 1 {
				v.NIC, v.Bridge, v.ACL, v.MAC, v.IPv4, v.IPv6, v.BindingState = binding.nic, binding.bridge, binding.acl, binding.mac, binding.ipv4, binding.ipv6, binding.state
			}
		}
		boxFences := fences[v.UUID]
		if len(boxFences) > 4 {
			boxFences = boxFences[:4]
		}
		for _, fence := range boxFences {
			v.FenceCount++
			if fence.state == "RESERVED" && fence.operationID == v.OriginalID && fence.bridge == v.Bridge &&
				((fence.family == "ipv4" && fence.address == v.IPv4) || (fence.family == "ipv6" && fence.address == v.IPv6)) {
				if fence.family == "ipv4" {
					v.FenceIPv4++
				} else {
					v.FenceIPv6++
				}
			}
		}
		// Never claim a healthy original solely from a mutable SUCCEEDED bit.
		if v.OriginalCount == 1 && v.BindingCount == 1 {
			valid, e := readOwnedCreateLineage(ctx, tx, project, v.OriginalID, v.OriginalState)
			if e != nil {
				return NativeNetworkLedger{}, e
			}
			binding := VerifiedCreateBinding{v.Bridge, v.ACL, v.MAC, v.IPv4, v.IPv6}
			v.OriginalProof = valid && requireCreateBindingReservation(ctx, tx, v.OriginalID, project, binding) == nil
		}
		ok, e := nativeLedgerNameLineageOK(ctx, tx, project, v, creates[nativeLedgerCreateKey(v.UUID, v.Incarnation)])
		if e != nil {
			return NativeNetworkLedger{}, e
		}
		v.NameLineageOK = ok
	}
	e = tx.QueryRowContext(ctx, `SELECT COUNT(*) FROM network_bindings n WHERE n.project=? AND n.state!='RELEASED' AND
 NOT EXISTS(SELECT 1 FROM owned_boxes b WHERE b.project=n.project AND b.uuid=n.box_uuid AND
 b.incarnation=n.incarnation AND b.state='OWNED')`, project).Scan(&out.OrphanBindings)
	if e != nil {
		return NativeNetworkLedger{}, e
	}
	e = tx.QueryRowContext(ctx, `SELECT COUNT(*) FROM network_address_fences f WHERE f.project=? AND f.state!='RELEASED' AND
 NOT EXISTS(SELECT 1 FROM owned_boxes b WHERE b.project=f.project AND b.uuid=f.box_uuid AND
 f.incarnation=b.incarnation AND b.state='OWNED')`, project).Scan(&out.OrphanFences)
	if e != nil {
		return NativeNetworkLedger{}, e
	}
	e = tx.QueryRowContext(ctx, `SELECT COUNT(*) FROM operations WHERE layer=? AND
 state IN ('ADMITTED','DISPATCHING','RUNNING','VERIFYING','UNKNOWN','OBSERVING')`, project).Scan(&out.Unsettled)
	if e != nil {
		return NativeNetworkLedger{}, e
	}
	return out, nil
}

type nativeLedgerCreate struct {
	id, state, resource, intent string
}

type nativeLedgerBinding struct {
	nic, bridge, acl, mac, ipv4, ipv6, state string
}

type nativeLedgerFence struct {
	family, address, bridge, state, operationID string
}

func nativeLedgerCreateKey(uuid, incarnation string) string {
	return uuid + "\x00" + incarnation
}

func loadNativeLedgerCreates(ctx context.Context, tx *sql.Tx, project string) (map[string][]nativeLedgerCreate, error) {
	rows, e := tx.QueryContext(ctx, `SELECT id,state,resource_key,safe_intent,box_uuid,incarnation FROM operations
 WHERE layer=? AND action='box_create'`, project)
	if e != nil {
		return nil, e
	}
	defer rows.Close()
	out := map[string][]nativeLedgerCreate{}
	for rows.Next() {
		var row nativeLedgerCreate
		var uuid, incarnation string
		if e = rows.Scan(&row.id, &row.state, &row.resource, &row.intent, &uuid, &incarnation); e != nil {
			return nil, e
		}
		key := nativeLedgerCreateKey(uuid, incarnation)
		out[key] = append(out[key], row)
	}
	return out, rows.Err()
}

func loadNativeLedgerBindings(ctx context.Context, tx *sql.Tx, project string) (map[string][]nativeLedgerBinding, error) {
	rows, e := tx.QueryContext(ctx, `SELECT box_uuid,nic,bridge,acl,mac,ipv4,ipv6,state
 FROM network_bindings WHERE project=? AND state!='RELEASED'`, project)
	if e != nil {
		return nil, e
	}
	defer rows.Close()
	out := map[string][]nativeLedgerBinding{}
	for rows.Next() {
		var uuid string
		var row nativeLedgerBinding
		if e = rows.Scan(&uuid, &row.nic, &row.bridge, &row.acl, &row.mac, &row.ipv4, &row.ipv6, &row.state); e != nil {
			return nil, e
		}
		out[uuid] = append(out[uuid], row)
	}
	return out, rows.Err()
}

func loadNativeLedgerFences(ctx context.Context, tx *sql.Tx, project string) (map[string][]nativeLedgerFence, error) {
	rows, e := tx.QueryContext(ctx, `SELECT box_uuid,family,address,bridge,state,operation_id
 FROM network_address_fences WHERE project=? AND state!='RELEASED'`, project)
	if e != nil {
		return nil, e
	}
	defer rows.Close()
	out := map[string][]nativeLedgerFence{}
	for rows.Next() {
		var uuid string
		var row nativeLedgerFence
		if e = rows.Scan(&uuid, &row.family, &row.address, &row.bridge, &row.state, &row.operationID); e != nil {
			return nil, e
		}
		out[uuid] = append(out[uuid], row)
	}
	return out, rows.Err()
}

// nativeLedgerNameLineageOK keeps the same create-name checks as
// createNameLineageOK, using the already loaded Create rows. Rename chains
// still go through the original verifier.
func nativeLedgerNameLineageOK(ctx context.Context, tx *sql.Tx, project string, box *NativeNetworkBox, originals []nativeLedgerCreate) (bool, error) {
	if project == "" || box.UUID == "" || box.Incarnation == "" || box.Name == "" {
		return false, nil
	}
	if len(originals) != 1 {
		return false, nil
	}
	createName, ok := createIntentBoxName(originals[0].intent)
	if !ok || originals[0].resource != "box:"+createName {
		return false, nil
	}
	if box.Name == createName {
		return true, nil
	}
	ok, _, e := createNameLineageOK(ctx, tx, project, box.UUID, box.Incarnation, box.Name)
	return ok, e
}
