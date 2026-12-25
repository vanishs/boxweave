package state

import (
	"context"
	"database/sql"
	"encoding/json"
)

// activityNameLineageOK loads Project Create and rename rows once, then
// returns the owned Box identities whose current name is reachable on the
// same rename graph the issues query previously walked once per Box.
// The same Create grouping is reused by binding and orphan diagnosis so
// those queries do not rescan Project operations. The result stays in
// memory so Doctor query-only snapshots can reuse it.
func activityNameLineageOK(ctx context.Context, tx *sql.Tx, q ActivityQuery, watermark int64) (string, string, error) {
	creates, renames, err := loadProjectNameLineageAt(ctx, tx, q.Layer, watermark, true)
	if err != nil {
		return "", "", err
	}
	createJSON, err := activityCreateGroupsJSON(creates)
	if err != nil {
		return "", "", err
	}
	query := `SELECT uuid,incarnation,name FROM owned_boxes WHERE project=? AND state='OWNED'`
	args := []any{q.Layer}
	if q.BoxUUID != "" {
		query += ` AND uuid=?`
		args = append(args, q.BoxUUID)
	}
	rows, err := tx.QueryContext(ctx, query, args...)
	if err != nil {
		return "", "", err
	}
	defer rows.Close()
	ok := make([][2]string, 0)
	for rows.Next() {
		var uuid, incarnation, name string
		if err = rows.Scan(&uuid, &incarnation, &name); err != nil {
			return "", "", err
		}
		item := creates[lineageKey(uuid, incarnation)]
		if item.count == 1 && issuesRenameChainReaches(item.resource, name, uuid, renames[lineageKey(uuid, incarnation)]) {
			ok = append(ok, [2]string{uuid, incarnation})
		}
	}
	if err = rows.Err(); err != nil {
		return "", "", err
	}
	raw, err := json.Marshal(ok)
	if err != nil {
		return "", "", err
	}
	return string(raw), createJSON, nil
}

func activityCreateGroupsJSON(creates map[string]projectCreateLineage) (string, error) {
	groups := make([][4]any, 0, len(creates))
	for key, item := range creates {
		uuid, incarnation, ok := splitLineageKey(key)
		if !ok {
			continue
		}
		id := ""
		if item.count == 1 {
			id = item.id
		}
		groups = append(groups, [4]any{uuid, incarnation, item.count, id})
	}
	raw, err := json.Marshal(groups)
	if err != nil {
		return "", err
	}
	return string(raw), nil
}

func splitLineageKey(key string) (string, string, bool) {
	for i := 0; i < len(key); i++ {
		if key[i] == 0 {
			return key[:i], key[i+1:], true
		}
	}
	return "", "", false
}

func issuesRenameChainReaches(createResource, currentName, uuid string, renames []projectRenameLineage) bool {
	start := ""
	if len(createResource) > 4 {
		start = createResource[4:]
	}
	if currentName == start {
		return true
	}
	seen := map[string]bool{}
	queue := []string{start}
	depth := map[string]int{start: 0}
	for len(queue) > 0 {
		name := queue[0]
		queue = queue[1:]
		if name == currentName {
			return true
		}
		if seen[name] {
			continue
		}
		seen[name] = true
		if depth[name] >= 64 {
			continue
		}
		for _, rn := range renames {
			var intent struct {
				Name  string `json:"name"`
				BoxID string `json:"box_id"`
			}
			if json.Unmarshal([]byte(rn.intent), &intent) != nil {
				continue
			}
			if rn.resource != "box:"+name || intent.BoxID != uuid {
				continue
			}
			if _, known := depth[intent.Name]; !known {
				depth[intent.Name] = depth[name] + 1
				queue = append(queue, intent.Name)
			}
		}
	}
	return false
}

// activityNetworkBindingIssues describes local ledger inconsistencies, not
// native proof or permission to reconstruct a row. Link only a unique exact
// original Create; never infer attribution from a name or an IP alone.
func activityNetworkBindingIssues(q ActivityQuery, lineageOK, createJSON string, labelWhere string, labelArgs []any) (string, []any) {
	query := `SELECT reason,original,box_uuid,resource,state,at_ns FROM (
	 SELECT CASE
	   WHEN COALESCE(cr.n,0)>1
	     OR (o.id IS NOT NULL AND (o.state!='SUCCEEDED' OR (o.resource_key!='box:'||b.name AND NOT EXISTS (
	       SELECT 1 FROM json_each(?) ln WHERE json_extract(ln.value,'$[0]')=b.uuid AND json_extract(ln.value,'$[1]')=b.incarnation
	     ))))
	     THEN 'NETWORK_CREATE_LINEAGE_MISMATCH'
	   WHEN n.box_uuid IS NULL AND EXISTS(SELECT 1 FROM network_bindings x WHERE x.project=b.project AND x.box_uuid=b.uuid)
	     THEN 'NETWORK_BINDING_IDENTITY_MISMATCH'
	   WHEN n.box_uuid IS NULL THEN 'NETWORK_BINDING_MISSING'
	   WHEN n.state!='PINNED' THEN 'NETWORK_BINDING_NOT_PINNED'
	   WHEN n.bridge='' OR n.acl='' OR n.mac='' OR n.ipv4='' OR n.ipv6=''
	     OR EXISTS(SELECT 1 FROM network_bindings x WHERE x.project=b.project AND x.box_uuid=b.uuid AND (x.incarnation!=b.incarnation OR x.nic!='eth0'))
	     THEN 'NETWORK_BINDING_IDENTITY_MISMATCH'
	   WHEN EXISTS(SELECT 1 FROM network_address_fences f WHERE f.project=b.project AND f.box_uuid=b.uuid AND
	     (f.incarnation!=b.incarnation OR f.bridge!=n.bridge OR f.state!='RESERVED' OR
         (o.id IS NOT NULL AND EXISTS(SELECT 1 FROM operation_resource_claims c WHERE c.operation_id=o.id AND c.resource_key LIKE 'create-pin:%') AND f.operation_id!=o.id) OR
	      NOT ((f.family='ipv4' AND f.address=n.ipv4) OR (f.family='ipv6' AND f.address=n.ipv6))))
	     OR EXISTS(SELECT 1 FROM network_address_fences f WHERE f.bridge=n.bridge AND
	     ((f.family='ipv4' AND f.address=n.ipv4) OR (f.family='ipv6' AND f.address=n.ipv6)) AND
	     (f.project!=b.project OR f.box_uuid!=b.uuid OR f.incarnation!=b.incarnation OR f.state!='RESERVED'))
	     THEN 'NETWORK_ADDRESS_FENCE_MISMATCH'
	   WHEN NOT EXISTS(SELECT 1 FROM network_address_fences f WHERE f.bridge=n.bridge AND f.family='ipv4' AND f.address=n.ipv4 AND f.project=b.project AND f.box_uuid=b.uuid AND f.incarnation=b.incarnation AND f.state='RESERVED')
	     OR NOT EXISTS(SELECT 1 FROM network_address_fences f WHERE f.bridge=n.bridge AND f.family='ipv6' AND f.address=n.ipv6 AND f.project=b.project AND f.box_uuid=b.uuid AND f.incarnation=b.incarnation AND f.state='RESERVED')
	     THEN 'NETWORK_ADDRESS_FENCE_MISSING'
	   ELSE '' END AS reason,
	   COALESCE(o.id,'') AS original,b.uuid AS box_uuid,
	   'network-binding:'||b.uuid||'/'||b.incarnation AS resource,
	   COALESCE(o.state,'UNVERIFIED') AS state,b.created_at AS at_ns
	 FROM owned_boxes b
	 LEFT JOIN network_bindings n ON n.project=b.project AND n.box_uuid=b.uuid AND n.incarnation=b.incarnation AND n.nic='eth0'
	 LEFT JOIN (
	   SELECT json_extract(ln.value,'$[0]') AS box_uuid,
	          json_extract(ln.value,'$[1]') AS incarnation,
	          json_extract(ln.value,'$[2]') AS n,
	          CASE WHEN json_extract(ln.value,'$[2]')=1 THEN json_extract(ln.value,'$[3]') ELSE NULL END AS create_id
	   FROM json_each(?) ln
	 ) cr ON cr.box_uuid=b.uuid AND cr.incarnation=b.incarnation
	 LEFT JOIN operations o ON o.id=cr.create_id
	 WHERE b.project=? AND b.state='OWNED'`
	args := []any{lineageOK, createJSON, q.Layer}
	if q.BoxUUID != "" {
		query += " AND b.uuid=?"
		args = append(args, q.BoxUUID)
	}
	query += labelWhere + ") WHERE reason!=''"
	args = append(args, labelArgs...)
	return query, args
}

// An unarchived current PINNED row without its exact OWNED incarnation is
// not a legitimate historical tombstone. Read-only diagnosis can identify
// that orphan without adopting a foreign Box or fabricating native causality.
// The exact scoped Create is linked only when unique in the signed watermark.
func activityOrphanNetworkBindings(q ActivityQuery, createJSON string, labelWhere string, labelArgs []any) (string, []any) {
	query := `SELECT 'NETWORK_ORPHAN_BINDING',COALESCE(o.id,''),n.box_uuid,
	 'network-binding:'||n.box_uuid||'/'||n.incarnation,n.state,n.observed_at
	 FROM network_bindings n
	 LEFT JOIN (
	   SELECT json_extract(ln.value,'$[0]') AS box_uuid,
	          json_extract(ln.value,'$[1]') AS incarnation,
	          CASE WHEN json_extract(ln.value,'$[2]')=1 THEN json_extract(ln.value,'$[3]') ELSE NULL END AS create_id
	   FROM json_each(?) ln
	 ) cr ON cr.box_uuid=n.box_uuid AND cr.incarnation=n.incarnation
	 LEFT JOIN operations o ON o.id=cr.create_id
	 WHERE n.project=? AND n.state='PINNED'
	  AND NOT EXISTS(SELECT 1 FROM owned_boxes b WHERE b.project=n.project AND b.uuid=n.box_uuid AND b.incarnation=n.incarnation AND b.state='OWNED')`
	args := []any{createJSON, q.Layer}
	if q.BoxUUID != "" {
		query += " AND n.box_uuid=?"
		args = append(args, q.BoxUUID)
	}
	query += labelWhere
	args = append(args, labelArgs...)
	return query, args
}
