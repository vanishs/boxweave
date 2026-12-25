package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"strings"
)

const maxRenameLineage = 64

// HistoricalCreateName returns the create-time Box name from the original
// resource key. Current owned names may differ after a verified rename.
func HistoricalCreateName(originalResource string) string {
	name, ok := strings.CutPrefix(originalResource, "box:")
	if !ok {
		return ""
	}
	return name
}

func (b NativeNetworkBox) HistoricalCreateName() string {
	if name := HistoricalCreateName(b.OriginalResource); name != "" {
		return name
	}
	return b.Name
}

// CreateLineageCurrent reports whether the current owned name is the create
// name or the end of a verified successful rename chain. Tests that build a
// NativeNetworkBox without rename metadata still pass when names match.
func (b NativeNetworkBox) CreateLineageCurrent() bool {
	if b.NameLineageOK {
		return true
	}
	return b.OriginalCount == 1 && b.OriginalResource == "box:"+b.Name
}

func createIntentBoxName(raw string) (string, bool) {
	var in struct {
		Name string `json:"name"`
	}
	if json.Unmarshal([]byte(raw), &in) != nil || in.Name == "" {
		return "", false
	}
	return in.Name, true
}

func renameIntentNames(resource, raw, uuid string) (from, to string, ok bool) {
	from, cut := strings.CutPrefix(resource, "box:")
	if !cut || from == "" {
		return "", "", false
	}
	var in struct {
		BoxID string `json:"box_id"`
		Name  string `json:"name"`
	}
	if json.Unmarshal([]byte(raw), &in) != nil || in.BoxID != uuid || in.Name == "" || in.Name == from {
		return "", "", false
	}
	return from, in.Name, true
}

// createNameLineageOK verifies that currentName is the create-time name or
// the result of successful box_rename operations. Create resource keys stay
// historical; UUID remains the owned identity.
func createNameLineageOK(ctx context.Context, q credentialRowQuery, project, uuid, incarnation, currentName string) (bool, string, error) {
	if project == "" || uuid == "" || incarnation == "" || currentName == "" {
		return false, "", nil
	}
	var originals int
	if err := q.QueryRowContext(ctx, `SELECT COUNT(*) FROM operations WHERE layer=? AND action='box_create' AND box_uuid=? AND incarnation=?`, project, uuid, incarnation).Scan(&originals); err != nil {
		return false, "", err
	}
	if originals != 1 {
		return false, "", nil
	}
	var resource, intent string
	if err := q.QueryRowContext(ctx, `SELECT resource_key,safe_intent FROM operations WHERE layer=? AND action='box_create' AND box_uuid=? AND incarnation=?`, project, uuid, incarnation).Scan(&resource, &intent); err != nil {
		return false, "", err
	}
	createName, ok := createIntentBoxName(intent)
	if !ok || resource != "box:"+createName {
		return false, "", nil
	}
	if currentName == createName {
		return true, createName, nil
	}
	expected := createName
	for i := 0; i < maxRenameLineage; i++ {
		var renameResource, renameIntent string
		err := q.QueryRowContext(ctx, `SELECT resource_key,safe_intent FROM operations WHERE layer=? AND box_uuid=? AND incarnation=? AND action='box_rename' AND state='SUCCEEDED' ORDER BY created_at, rowid LIMIT 1 OFFSET ?`, project, uuid, incarnation, i).Scan(&renameResource, &renameIntent)
		if errors.Is(err, sql.ErrNoRows) {
			return false, createName, nil
		}
		if err != nil {
			return false, createName, err
		}
		from, to, valid := renameIntentNames(renameResource, renameIntent, uuid)
		if !valid || from != expected {
			return false, createName, nil
		}
		expected = to
		if expected == currentName {
			var extra int
			if err = q.QueryRowContext(ctx, `SELECT COUNT(*) FROM operations WHERE layer=? AND box_uuid=? AND incarnation=? AND action='box_rename' AND state='SUCCEEDED'`, project, uuid, incarnation).Scan(&extra); err != nil {
				return false, createName, err
			}
			return extra == i+1, createName, nil
		}
	}
	return false, createName, nil
}

type projectCreateLineage struct {
	count                int
	id, resource, intent string
}

type projectRenameLineage struct {
	resource, intent string
}

func lineageKey(uuid, incarnation string) string {
	return uuid + "\x00" + incarnation
}

// loadProjectNameLineage reads the Project Create and successful rename rows
// once so a ledger scan does not repeat a Layer operations search per Box.
type lineageQuery interface {
	QueryContext(context.Context, string, ...any) (*sql.Rows, error)
}

func loadProjectNameLineage(ctx context.Context, q lineageQuery, project string) (map[string]projectCreateLineage, map[string][]projectRenameLineage, error) {
	return loadProjectNameLineageAt(ctx, q, project, 0, false)
}

// loadProjectNameLineageAt optionally bounds Create and rename rows to a
// signed Activity watermark so issues diagnosis can reuse one Project scan.
func loadProjectNameLineageAt(ctx context.Context, q lineageQuery, project string, watermark int64, bounded bool) (map[string]projectCreateLineage, map[string][]projectRenameLineage, error) {
	creates := map[string]projectCreateLineage{}
	createSQL := `SELECT id,box_uuid,incarnation,resource_key,safe_intent FROM operations WHERE layer=? AND action='box_create'`
	createArgs := []any{project}
	if bounded {
		createSQL += ` AND rowid<=?`
		createArgs = append(createArgs, watermark)
	}
	rows, err := q.QueryContext(ctx, createSQL, createArgs...)
	if err != nil {
		return nil, nil, err
	}
	for rows.Next() {
		var id, uuid, incarnation, resource, intent string
		if err = rows.Scan(&id, &uuid, &incarnation, &resource, &intent); err != nil {
			rows.Close()
			return nil, nil, err
		}
		key := lineageKey(uuid, incarnation)
		item := creates[key]
		item.count++
		if item.count == 1 {
			item.id, item.resource, item.intent = id, resource, intent
		} else if id < item.id {
			item.id = id
		}
		creates[key] = item
	}
	if err = rows.Err(); err != nil {
		rows.Close()
		return nil, nil, err
	}
	if err = rows.Close(); err != nil {
		return nil, nil, err
	}
	renames := map[string][]projectRenameLineage{}
	renameSQL := `SELECT box_uuid,incarnation,resource_key,safe_intent FROM operations WHERE layer=? AND action='box_rename' AND state='SUCCEEDED'`
	renameArgs := []any{project}
	if bounded {
		renameSQL += ` AND rowid<=?`
		renameArgs = append(renameArgs, watermark)
	}
	renameSQL += ` ORDER BY created_at, rowid`
	rows, err = q.QueryContext(ctx, renameSQL, renameArgs...)
	if err != nil {
		return nil, nil, err
	}
	for rows.Next() {
		var uuid, incarnation, resource, intent string
		if err = rows.Scan(&uuid, &incarnation, &resource, &intent); err != nil {
			rows.Close()
			return nil, nil, err
		}
		key := lineageKey(uuid, incarnation)
		renames[key] = append(renames[key], projectRenameLineage{resource, intent})
	}
	if err = rows.Err(); err != nil {
		rows.Close()
		return nil, nil, err
	}
	if err = rows.Close(); err != nil {
		return nil, nil, err
	}
	return creates, renames, nil
}

func createNameLineageFromProject(creates map[string]projectCreateLineage, renames map[string][]projectRenameLineage, uuid, incarnation, currentName string) (bool, string) {
	if uuid == "" || incarnation == "" || currentName == "" {
		return false, ""
	}
	item := creates[lineageKey(uuid, incarnation)]
	if item.count != 1 {
		return false, ""
	}
	createName, ok := createIntentBoxName(item.intent)
	if !ok || item.resource != "box:"+createName {
		return false, ""
	}
	if currentName == createName {
		return true, createName
	}
	expected := createName
	chain := renames[lineageKey(uuid, incarnation)]
	for i := 0; i < maxRenameLineage; i++ {
		if i >= len(chain) {
			return false, createName
		}
		from, to, valid := renameIntentNames(chain[i].resource, chain[i].intent, uuid)
		if !valid || from != expected {
			return false, createName
		}
		expected = to
		if expected == currentName {
			return len(chain) == i+1, createName
		}
	}
	return false, createName
}

// CreateNameLineageAccepts reports whether currentName is reachable from the
// historical create name through successful rename operations.
func (s *Store) CreateNameLineageAccepts(ctx context.Context, project, uuid, incarnation, currentName, createName string) (bool, error) {
	if s == nil || s.db == nil {
		return false, ErrInvalid
	}
	ok, historical, err := createNameLineageOK(ctx, s.db, project, uuid, incarnation, currentName)
	if err != nil || !ok {
		return false, err
	}
	return historical == createName, nil
}

// CreateNameLineageIncludes reports whether historicalName is the create name
// or a later successful rename target on the verified chain that ends at
// currentName. Clone originals keep the source name from clone time.
func (s *Store) CreateNameLineageIncludes(ctx context.Context, project, uuid, incarnation, currentName, historicalName string) (bool, error) {
	if s == nil || s.db == nil {
		return false, ErrInvalid
	}
	return createNameLineageIncludes(ctx, s.db, project, uuid, incarnation, currentName, historicalName)
}

func createNameLineageIncludes(ctx context.Context, q credentialRowQuery, project, uuid, incarnation, currentName, historicalName string) (bool, error) {
	if historicalName == "" {
		return false, nil
	}
	ok, createName, err := createNameLineageOK(ctx, q, project, uuid, incarnation, currentName)
	if err != nil || !ok {
		return false, err
	}
	if historicalName == currentName || historicalName == createName {
		return true, nil
	}
	expected := createName
	for i := 0; i < maxRenameLineage; i++ {
		var renameResource, renameIntent string
		err := q.QueryRowContext(ctx, `SELECT resource_key,safe_intent FROM operations WHERE layer=? AND box_uuid=? AND incarnation=? AND action='box_rename' AND state='SUCCEEDED' ORDER BY created_at, rowid LIMIT 1 OFFSET ?`, project, uuid, incarnation, i).Scan(&renameResource, &renameIntent)
		if errors.Is(err, sql.ErrNoRows) {
			return false, nil
		}
		if err != nil {
			return false, err
		}
		from, to, valid := renameIntentNames(renameResource, renameIntent, uuid)
		if !valid || from != expected {
			return false, nil
		}
		expected = to
		if expected == historicalName {
			return true, nil
		}
		if expected == currentName {
			return false, nil
		}
	}
	return false, nil
}

// OriginalActorIntent returns the durable action and safe intent for an
// Actor/key original. Missing originals are not an error.
func (s *Store) OriginalActorIntent(ctx context.Context, layer, actor, key string) (string, []byte, bool, error) {
	if s == nil || s.db == nil || layer == "" || actor == "" || len(key) < 16 || len(key) > 128 {
		return "", nil, false, ErrInvalid
	}
	var action string
	var raw []byte
	err := s.db.QueryRowContext(ctx, `SELECT action,safe_intent FROM operations WHERE layer=? AND actor_id=? AND key_digest=?`, layer, actor, digest(key)).Scan(&action, &raw)
	if errors.Is(err, sql.ErrNoRows) {
		return "", nil, false, nil
	}
	if err != nil {
		return "", nil, false, err
	}
	return action, raw, true, nil
}

func ownedBoxCreateLineageOK(ctx context.Context, q credentialRowQuery, project, uuid string) (bool, error) {
	var name, incarnation, state string
	err := q.QueryRowContext(ctx, `SELECT name,incarnation,state FROM owned_boxes WHERE project=? AND uuid=?`, project, uuid).Scan(&name, &incarnation, &state)
	if errors.Is(err, sql.ErrNoRows) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	if state != "OWNED" && state != "DELETED" {
		return false, nil
	}
	ok, _, err := createNameLineageOK(ctx, q, project, uuid, incarnation, name)
	return ok, err
}
