package state

import (
	"bytes"
	"context"
	"database/sql"
	"errors"
	"slices"
	"strings"
)

type claimRowsQuery interface {
	QueryContext(context.Context, string, ...any) (*sql.Rows, error)
	QueryRowContext(context.Context, string, ...any) *sql.Row
}

// originalReplayIdentityMatches accepts an exact Actor/key retry after a Box
// rename. Historical resource claims keep the previous name; UUID and caller
// intent stay the replay identity.
func originalReplayIdentityMatches(action, uuid, incarnation string, raw []byte, a Admission) bool {
	return action == a.Action && uuid == a.BoxUUID && incarnation == a.Incarnation && bytes.Equal(raw, a.SafeIntent)
}

func looksLikeBoxUUID(name string) bool {
	if len(name) != 36 {
		return false
	}
	for i, c := range name {
		if i == 8 || i == 13 || i == 18 || i == 23 {
			if c != '-' {
				return false
			}
			continue
		}
		if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) {
			return false
		}
	}
	return true
}

func canonicalReplayClaim(ctx context.Context, q claimRowsQuery, project, key string) (string, error) {
	name, ok := strings.CutPrefix(key, "box:")
	if !ok || name == "" || looksLikeBoxUUID(name) {
		return key, nil
	}
	var uuid string
	err := q.QueryRowContext(ctx, `SELECT uuid FROM owned_boxes WHERE project=? AND name=? AND state IN ('OWNED','DELETED')`, project, name).Scan(&uuid)
	if err == nil && uuid != "" {
		return "box:" + uuid, nil
	}
	if err != nil && !errors.Is(err, sql.ErrNoRows) {
		return "", err
	}
	err = q.QueryRowContext(ctx, `SELECT box_uuid FROM operations WHERE layer=? AND box_uuid!='' AND (resource_key=? OR EXISTS(SELECT 1 FROM operation_resource_claims c WHERE c.operation_id=operations.id AND c.resource_key=?)) ORDER BY created_at, rowid LIMIT 1`, project, key, key).Scan(&uuid)
	if err == nil && uuid != "" {
		return "box:" + uuid, nil
	}
	if err != nil && !errors.Is(err, sql.ErrNoRows) {
		return "", err
	}
	return key, nil
}

func canonicalReplayClaims(ctx context.Context, q claimRowsQuery, project string, claims []string) ([]string, error) {
	out := make([]string, 0, len(claims))
	for _, key := range claims {
		canon, err := canonicalReplayClaim(ctx, q, project, key)
		if err != nil {
			return nil, err
		}
		out = append(out, canon)
	}
	slices.Sort(out)
	return slices.Compact(out), nil
}

func loadOperationClaims(ctx context.Context, q claimRowsQuery, id string) ([]string, error) {
	rows, err := q.QueryContext(ctx, `SELECT resource_key FROM operation_resource_claims WHERE operation_id=? ORDER BY resource_key`, id)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var claims []string
	for rows.Next() {
		var key string
		if err = rows.Scan(&key); err != nil {
			return nil, err
		}
		if strings.HasPrefix(key, "delete-project:") || strings.HasPrefix(key, "delete-parent:") {
			continue
		}
		claims = append(claims, key)
	}
	return claims, rows.Err()
}

func replayDigestAcceptsRename(ctx context.Context, q claimRowsQuery, originalID, project string, a Admission, retryClaims []string, action, uuid, incarnation string, raw []byte) (bool, error) {
	if !originalReplayIdentityMatches(action, uuid, incarnation, raw, a) {
		return false, nil
	}
	originalClaims, err := loadOperationClaims(ctx, q, originalID)
	if err != nil {
		return false, err
	}
	if slices.Equal(originalClaims, retryClaims) {
		return false, nil
	}
	originalCanon, err := canonicalReplayClaims(ctx, q, project, originalClaims)
	if err != nil {
		return false, err
	}
	retryCanon, err := canonicalReplayClaims(ctx, q, project, retryClaims)
	if err != nil {
		return false, err
	}
	return slices.Equal(originalCanon, retryCanon), nil
}

// Replay returns a verified original receipt without reading a possibly
// missing/tombstoned native Box. It is used BEFORE live native preflight for
// mutating Tool retries; it never dispatches or changes any operation state.
// The caller must already be authenticated on the exact original actor/layer.
func (s *Store) Replay(ctx context.Context, a Admission) (Receipt, error) {
	if a.Layer == "" || a.ActorID == "" || a.TokenID == "" ||
		len(a.Key) < 16 || len(a.Key) > 128 || a.Action == "" ||
		len(a.SafeIntent) == 0 || len(a.SafeIntent) > 65536 ||
		!validRef(a.WorkRef) || !validRef(a.AgentRef) {
		return Receipt{}, ErrInvalid
	}
	active, err := activeCredentialForActor(ctx, s.db, a.ActorID, a.TokenID)
	if err != nil {
		return Receipt{}, err
	}
	if !active {
		return Receipt{}, ErrRevoked
	}
	var r Receipt
	var hash, token string
	var raw []byte
	err = s.db.QueryRowContext(ctx, `SELECT id,tracking_id,state,native_operation_id,
		work_ref,agent_ref,action,box_uuid,incarnation,error_class,created_at,
		updated_at,intent_digest,token_id,safe_intent FROM operations
		WHERE layer=? AND actor_id=? AND key_digest=?`,
		a.Layer, a.ActorID, digest(a.Key)).Scan(
		&r.ID, &r.TrackingID, &r.State, &r.NativeOperationID,
		&r.WorkRef, &r.AgentRef, &r.Action, &r.BoxUUID, &r.Incarnation,
		&r.ErrorClass, &r.CreatedAt, &r.UpdatedAt, &hash, &token, &raw)
	if errors.Is(err, sql.ErrNoRows) {
		return Receipt{}, ErrNotFound
	}
	if err != nil {
		return Receipt{}, err
	}
	claims, err := normalizeAdmissionResourceKeys(a)
	if err != nil {
		return Receipt{}, ErrInvalid
	}
	ok := hash == admissionIntentDigest(a, claims)
	if !ok {
		var renameErr error
		ok, renameErr = replayDigestAcceptsRename(ctx, s.db, r.ID, a.Layer, a, claims, r.Action, r.BoxUUID, r.Incarnation, raw)
		if renameErr != nil {
			return Receipt{}, renameErr
		}
	}
	if !ok ||
		(a.WorkRef != "" && a.WorkRef != r.WorkRef) ||
		(a.AgentRef != "" && a.AgentRef != r.AgentRef) {
		return Receipt{}, ErrConflict
	}
	r.Duplicate = true
	r.NextAction = receiptNextAction(ctx, s.db, r.State, r.Action, r.ID)
	decorateOperationResources(&r, raw)
	return r, nil
}
