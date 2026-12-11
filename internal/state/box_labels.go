package state

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"sort"
	"strings"
	"unicode"
	"unicode/utf8"
)

// Labels are descriptive metadata for an owned Box UUID, never an
// authorization claim, native setting, guest property, or actor identity.
const (
	MaxBoxLabels          = 32
	MaxBoxLabelKeyBytes   = 64
	MaxBoxLabelValueBytes = 256
	MaxBoxLabelFilters    = 16
)

type BoxLabel struct {
	Key   string `json:"key" jsonschema:"Exact nonempty label key; 1..64 UTF-8 bytes."`
	Value string `json:"value" jsonschema:"Exact nonempty label value; 1..256 UTF-8 bytes."`
}

type BoxLabelFilter struct {
	Key   string  `json:"key" jsonschema:"Exact label key."`
	Value *string `json:"value,omitempty" jsonschema:"Omit for any value of this key; otherwise match the exact value."`
}

type BoxLabelPatch struct {
	Add    []BoxLabel `json:"add,omitempty"`
	Remove []BoxLabel `json:"remove,omitempty"`
}

func validBoxLabelText(s string, maximum int) bool {
	if len(s) == 0 || len(s) > maximum || !utf8.ValidString(s) {
		return false
	}
	for _, r := range s {
		if unicode.IsControl(r) {
			return false
		}
	}
	return true
}

// CanonicalBoxLabels rejects duplicate pairs and invalid UTF-8 before a
// native intent or metadata receipt is admitted. Omitted/empty input is
// canonical nil, preserving the prior no-label Create intent encoding.
func CanonicalBoxLabels(labels []BoxLabel) ([]BoxLabel, error) {
	if len(labels) > MaxBoxLabels {
		return nil, ErrInvalid
	}
	if len(labels) == 0 {
		return nil, nil
	}
	out := append([]BoxLabel(nil), labels...)
	for _, pair := range out {
		if !validBoxLabelText(pair.Key, MaxBoxLabelKeyBytes) || !validBoxLabelText(pair.Value, MaxBoxLabelValueBytes) {
			return nil, ErrInvalid
		}
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].Key != out[j].Key {
			return out[i].Key < out[j].Key
		}
		return out[i].Value < out[j].Value
	})
	for i := 1; i < len(out); i++ {
		if out[i] == out[i-1] {
			return nil, ErrInvalid
		}
	}
	return out, nil
}

func CanonicalBoxLabelPatch(patch BoxLabelPatch) (BoxLabelPatch, error) {
	var out BoxLabelPatch
	var err error
	if out.Add, err = CanonicalBoxLabels(patch.Add); err != nil {
		return BoxLabelPatch{}, err
	}
	if out.Remove, err = CanonicalBoxLabels(patch.Remove); err != nil || len(out.Add)+len(out.Remove) == 0 {
		return BoxLabelPatch{}, ErrInvalid
	}
	removed := make(map[BoxLabel]bool, len(out.Remove))
	for _, pair := range out.Remove {
		removed[pair] = true
	}
	for _, pair := range out.Add {
		if removed[pair] {
			return BoxLabelPatch{}, ErrInvalid
		}
	}
	return out, nil
}

func CanonicalBoxLabelFilters(filters []BoxLabelFilter) ([]BoxLabelFilter, error) {
	if len(filters) > MaxBoxLabelFilters {
		return nil, ErrInvalid
	}
	if len(filters) == 0 {
		return nil, nil
	}
	out := make([]BoxLabelFilter, len(filters))
	for i, filter := range filters {
		if !validBoxLabelText(filter.Key, MaxBoxLabelKeyBytes) {
			return nil, ErrInvalid
		}
		out[i].Key = filter.Key
		if filter.Value != nil {
			if !validBoxLabelText(*filter.Value, MaxBoxLabelValueBytes) {
				return nil, ErrInvalid
			}
			value := *filter.Value
			out[i].Value = &value
		}
	}
	sort.Slice(out, func(i, j int) bool {
		a, b := out[i], out[j]
		if a.Key != b.Key {
			return a.Key < b.Key
		}
		if a.Value == nil || b.Value == nil {
			return a.Value == nil && b.Value != nil
		}
		return *a.Value < *b.Value
	})
	for i := 1; i < len(out); i++ {
		a, b := out[i-1], out[i]
		if a.Key == b.Key && ((a.Value == nil && b.Value == nil) ||
			(a.Value != nil && b.Value != nil && *a.Value == *b.Value)) {
			return nil, ErrInvalid
		}
	}
	return out, nil
}

// labelQuery takes only validated exact predicates, not caller SQL.
// Each predicate is conjunctive and correlated to the already scoped
// owned_boxes row, so selection can happen before keyset pagination.
func labelQuery(filters []BoxLabelFilter) (string, []any, error) {
	ordered, err := CanonicalBoxLabelFilters(filters)
	if err != nil {
		return "", nil, err
	}
	var predicate strings.Builder
	args := make([]any, 0, len(ordered)*2)
	for _, filter := range ordered {
		predicate.WriteString(" AND EXISTS (SELECT 1 FROM box_labels l WHERE l.box_uuid=owned_boxes.uuid AND l.key=?")
		args = append(args, filter.Key)
		if filter.Value != nil {
			predicate.WriteString(" AND l.value=?")
			args = append(args, *filter.Value)
		}
		predicate.WriteByte(')')
	}
	return predicate.String(), args, nil
}

type boxLabelsQuerier interface {
	QueryContext(context.Context, string, ...any) (*sql.Rows, error)
	QueryRowContext(context.Context, string, ...any) *sql.Row
}

// A left join distinguishes an owned Box with no labels from an absent,
// foreign or tombstoned UUID, in a single SQLite read snapshot.
func readBoxLabels(ctx context.Context, q boxLabelsQuerier, project, uuid, incarnation string) ([]BoxLabel, error) {
	if project == "" || uuid == "" || incarnation == "" {
		return nil, ErrInvalid
	}
	rows, err := q.QueryContext(ctx, `SELECT l.key,l.value FROM owned_boxes b
		LEFT JOIN box_labels l ON l.box_uuid=b.uuid
		WHERE b.project=? AND b.uuid=? AND b.incarnation=? AND b.state='OWNED'
		ORDER BY l.key,l.value LIMIT ?`, project, uuid, incarnation, MaxBoxLabels+1)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	found := false
	out := make([]BoxLabel, 0)
	for rows.Next() {
		found = true
		var k, v sql.NullString
		if err := rows.Scan(&k, &v); err != nil {
			return nil, err
		}
		if k.Valid != v.Valid {
			return nil, ErrState
		}
		if k.Valid {
			out = append(out, BoxLabel{Key: k.String, Value: v.String})
		}
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}
	if !found {
		return nil, ErrNotFound
	}
	if _, err := CanonicalBoxLabels(out); err != nil {
		return nil, ErrState
	}
	return out, nil
}

func insertInitialBoxLabelsTx(ctx context.Context, tx *sql.Tx, uuid string, labels []BoxLabel) error {
	ordered, err := CanonicalBoxLabels(labels)
	if err != nil {
		return err
	}
	for _, label := range ordered {
		if _, err := tx.ExecContext(ctx, "INSERT INTO box_labels(box_uuid,key,value) VALUES(?,?,?)", uuid, label.Key, label.Value); err != nil {
			return err
		}
	}
	return nil
}

// applyBoxLabelPatchTx is intentionally private. Its caller must
// bind the exact authenticated admission and terminal receipt in this
// SAME transaction; this helper does not grant authority or settle a
// native operation. Existing pairs/absent removals are set no-ops.
func applyBoxLabelPatchTx(ctx context.Context, tx *sql.Tx, box OwnedBox, patch BoxLabelPatch) error {
	patch, err := CanonicalBoxLabelPatch(patch)
	if err != nil {
		return err
	}
	current, err := readBoxLabels(ctx, tx, box.Project, box.UUID, box.Incarnation)
	if err != nil {
		return err
	}
	next := make(map[BoxLabel]bool, len(current))
	for _, pair := range current {
		next[pair] = true
	}
	for _, pair := range patch.Remove {
		delete(next, pair)
	}
	for _, pair := range patch.Add {
		next[pair] = true
	}
	if len(next) > MaxBoxLabels {
		return ErrInvalid
	}
	for _, pair := range patch.Remove {
		if _, err := tx.ExecContext(ctx, "DELETE FROM box_labels WHERE box_uuid=? AND key=? AND value=?", box.UUID, pair.Key, pair.Value); err != nil {
			return err
		}
	}
	for _, pair := range patch.Add {
		if _, err := tx.ExecContext(ctx, "INSERT INTO box_labels(box_uuid,key,value) VALUES(?,?,?) ON CONFLICT(box_uuid,key,value) DO NOTHING", box.UUID, pair.Key, pair.Value); err != nil {
			return err
		}
	}
	return nil
}

func deleteBoxLabelsTx(ctx context.Context, tx *sql.Tx, box OwnedBox) error {
	if box.UUID == "" || box.Project == "" || box.Incarnation == "" {
		return ErrInvalid
	}
	if _, err := readBoxLabels(ctx, tx, box.Project, box.UUID, box.Incarnation); err != nil {
		if errors.Is(err, ErrNotFound) {
			return ErrState
		}
		return err
	}
	_, err := tx.ExecContext(ctx, "DELETE FROM box_labels WHERE box_uuid=?", box.UUID)
	return err
}

// BoxLabelUpdateIntent produces the same secret-free canonical projection
// for admission and replay. Native box_update retains its historical encoding.
func BoxLabelUpdateIntent(uuid string, patch BoxLabelPatch) ([]byte, error) {
	if uuid == "" || len(uuid) > 128 {
		return nil, ErrInvalid
	}
	ordered, err := CanonicalBoxLabelPatch(patch)
	if err != nil {
		return nil, err
	}
	return json.Marshal(struct {
		BoxID string        `json:"box_id"`
		Patch BoxLabelPatch `json:"label_patch"`
	}{uuid, ordered})
}

// AdmitBoxLabelUpdate is controller-local metadata work. It uses the same
// authenticated actor/key, Project and Box claim admission as native updates,
// but never creates an executable native operation. The receipt and set change
// are committed atomically; replay never reapplies a patch.
func (s *Store) AdmitBoxLabelUpdate(ctx context.Context, a Admission, patch BoxLabelPatch) (Receipt, error) {
	if a.Action != "box_update" || a.BoxUUID == "" || a.Incarnation == "" ||
		len(a.ResourceKeys) != 0 || a.Transfer != nil || a.ForwardCreate != nil ||
		a.ForwardDeleteID != "" || a.CleanupDependencies {
		return Receipt{}, ErrInvalid
	}
	ordered, err := CanonicalBoxLabelPatch(patch)
	if err != nil {
		return Receipt{}, err
	}
	intent, err := BoxLabelUpdateIntent(a.BoxUUID, ordered)
	if err != nil {
		return Receipt{}, err
	}
	if len(a.SafeIntent) != 0 && !bytes.Equal(a.SafeIntent, intent) {
		return Receipt{}, ErrInvalid
	}
	a.SafeIntent = intent
	a.boxLabelPatch = &ordered
	return s.AdmitScoped(ctx, a)
}

// Generic native admission must not create an executable operation from
// the metadata-only intent. Replay is still handled by the ordinary digest.
func hasBoxLabelUpdateIntent(raw []byte) bool {
	var fields map[string]json.RawMessage
	if json.Unmarshal(raw, &fields) != nil {
		return false
	}
	_, ok := fields["label_patch"]
	return ok
}

// A fresh label mutation must use the exact current owned name and incarnation
// in this writer transaction, not merely a previous native or ledger read.
func admitBoxLabelUpdateTx(ctx context.Context, tx *sql.Tx, a Admission) error {
	var box OwnedBox
	err := tx.QueryRowContext(ctx, `SELECT uuid,project,name,incarnation,state
		FROM owned_boxes WHERE uuid=? AND project=? AND incarnation=? AND state='OWNED'`,
		a.BoxUUID, a.Layer, a.Incarnation).Scan(&box.UUID, &box.Project, &box.Name, &box.Incarnation, &box.State)
	if errors.Is(err, sql.ErrNoRows) {
		return ErrNotFound
	}
	if err != nil {
		return err
	}
	if a.ResourceKey != "box:"+box.Name || a.boxLabelPatch == nil {
		return ErrInvalid
	}
	return applyBoxLabelPatchTx(ctx, tx, box, *a.boxLabelPatch)
}

// Initial labels are taken exclusively from the original admitted intent.
// An empty set is omitted to preserve the previous Create intent digest.
func initialBoxLabelsFromIntent(raw []byte) ([]BoxLabel, error) {
	var in struct {
		Labels json.RawMessage `json:"labels"`
	}
	if json.Unmarshal(raw, &in) != nil {
		return nil, ErrInvalid
	}
	if len(in.Labels) == 0 {
		return nil, nil
	}
	var labels []BoxLabel
	if json.Unmarshal(in.Labels, &labels) != nil {
		return nil, ErrInvalid
	}
	ordered, err := CanonicalBoxLabels(labels)
	if err != nil || len(ordered) == 0 {
		return nil, ErrInvalid
	}
	canonical, err := json.Marshal(ordered)
	if err != nil || !bytes.Equal(canonical, in.Labels) {
		return nil, ErrInvalid
	}
	return ordered, nil
}

// Only independently verified successful Create/Clone/Import finalizers
// call this. Failed/UNKNOWN residue registration does not publish labels.
func insertOriginalBoxLabelsTx(ctx context.Context, tx *sql.Tx, operationID, uuid string) error {
	var raw []byte
	if err := tx.QueryRowContext(ctx, "SELECT safe_intent FROM operations WHERE id=? AND action='box_create'", operationID).Scan(&raw); err != nil {
		return err
	}
	labels, err := initialBoxLabelsFromIntent(raw)
	if err != nil {
		return err
	}
	return insertInitialBoxLabelsTx(ctx, tx, uuid, labels)
}
