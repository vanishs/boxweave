package state

import (
	"context"
	"database/sql"
	"errors"
	"strings"
	"time"
)

// Local credential inventory only. Never return token material, digests,
// redirect queries, approval passwords or pending consent contents.
type CredentialPage[T any] struct {
	Items      []T    `json:"items"`
	NextAfter  string `json:"next_after,omitempty"`
	ObservedAt int64  `json:"observed_at_unix"`
}

type OAuthClientInventory struct {
	ID           string `json:"id"`
	Name         string `json:"name"`
	CreatedAt    int64  `json:"created_at_unix"`
	GrantCount   int    `json:"grant_count"`
	PendingCount int    `json:"pending_count"`
	CodeCount    int    `json:"code_count"`
	Removable    bool   `json:"removable"`
}

type OAuthClientPage struct {
	CredentialPage[OAuthClientInventory]
	RegisteredTotal   int `json:"registered_total"`
	RegistrationLimit int `json:"registration_limit"`
}

type OAuthGrantInventory struct {
	ID           string `json:"id"`
	ClientID     string `json:"client_id"`
	ClientName   string `json:"client_name"`
	CreatedAt    int64  `json:"created_at_unix"`
	Status       string `json:"status"`
	AccessValid  bool   `json:"access_valid"`
	RefreshValid bool   `json:"refresh_valid"`
}

type BearerInventory struct {
	ID        string `json:"id"`
	CreatedAt int64  `json:"created_at_unix"`
	ExpiresAt int64  `json:"expires_at_unix"`
	Status    string `json:"status"`
}

func validOAuthClientID(id string) bool {
	if len(id) != 68 || !strings.HasPrefix(id, "bwc_") {
		return false
	}
	return validHexID(id[4:36]) && validHexID(id[36:])
}

func credentialPageLimit(limit int, after string, valid func(string) bool) bool {
	return limit >= 1 && limit <= 100 && (after == "" || valid(after))
}

// Return the last visible identity only when another row was observed.
// These are moving inventories, not cross-page transactional snapshots.
func finishCredentialPage[T any](p *CredentialPage[T], limit int, id func(T) string) {
	if len(p.Items) > limit {
		p.Items = p.Items[:limit]
		p.NextAfter = id(p.Items[limit-1])
	}
}

func (s *Store) ListOAuthClientsPage(ctx context.Context, limit int, after string) (OAuthClientPage, error) {
	p := OAuthClientPage{CredentialPage: CredentialPage[OAuthClientInventory]{Items: []OAuthClientInventory{}, ObservedAt: time.Now().Unix()}, RegistrationLimit: OAuthClientLimit}
	if !credentialPageLimit(limit, after, validOAuthClientID) {
		return OAuthClientPage{}, ErrOAuthInvalid
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return OAuthClientPage{}, err
	}
	defer tx.Rollback()
	if err := tx.QueryRowContext(ctx, "SELECT COUNT(*) FROM oauth_clients").Scan(&p.RegisteredTotal); err != nil {
		return OAuthClientPage{}, err
	}
	// Aggregate only the selected page (including its lookahead). Schema 8
	// has no client_id grant index; per-client counts repeatedly scan the
	// entire retained history. Group once without changing history or schema.
	rows, err := tx.QueryContext(ctx, `WITH page AS MATERIALIZED (
		SELECT id,name,created_at FROM oauth_clients WHERE id>? ORDER BY id LIMIT ?
	), grants AS (
		SELECT client_id,COUNT(*) AS n FROM oauth_grants WHERE client_id IN (SELECT id FROM page) GROUP BY client_id
	), pending AS (
		SELECT client_id,COUNT(*) AS n FROM oauth_pending WHERE expires_at>? AND client_id IN (SELECT id FROM page) GROUP BY client_id
	), codes AS (
		SELECT client_id,COUNT(*) AS n FROM oauth_codes WHERE expires_at>? AND client_id IN (SELECT id FROM page) GROUP BY client_id
	)
	SELECT p.id,p.name,p.created_at,COALESCE(g.n,0),COALESCE(q.n,0),COALESCE(c.n,0)
	FROM page p LEFT JOIN grants g ON g.client_id=p.id LEFT JOIN pending q ON q.client_id=p.id LEFT JOIN codes c ON c.client_id=p.id ORDER BY p.id`, after, limit+1, p.ObservedAt, p.ObservedAt)
	if err != nil {
		return OAuthClientPage{}, err
	}
	defer rows.Close()
	for rows.Next() {
		var item OAuthClientInventory
		if err := rows.Scan(&item.ID, &item.Name, &item.CreatedAt, &item.GrantCount, &item.PendingCount, &item.CodeCount); err != nil {
			return OAuthClientPage{}, err
		}
		item.Removable = item.GrantCount == 0 && item.PendingCount == 0 && item.CodeCount == 0
		p.Items = append(p.Items, item)
	}
	if err := rows.Err(); err != nil {
		return OAuthClientPage{}, err
	}
	if err := rows.Close(); err != nil {
		return OAuthClientPage{}, err
	}
	if err := tx.Commit(); err != nil {
		return OAuthClientPage{}, err
	}
	finishCredentialPage(&p.CredentialPage, limit, func(v OAuthClientInventory) string { return v.ID })
	return p, nil
}

func (s *Store) ListOAuthGrantsPage(ctx context.Context, limit int, after string) (CredentialPage[OAuthGrantInventory], error) {
	p := CredentialPage[OAuthGrantInventory]{Items: []OAuthGrantInventory{}, ObservedAt: time.Now().Unix()}
	if !credentialPageLimit(limit, after, validHexID) {
		return CredentialPage[OAuthGrantInventory]{}, ErrOAuthInvalid
	}
	rows, err := s.db.QueryContext(ctx, `SELECT g.id,g.client_id,c.name,g.created_at,g.revoked,g.epoch=o.epoch,
		o.public_origin!='' AND o.password_hash!='',g.resource=o.public_origin||'/mcp',
		EXISTS(SELECT 1 FROM oauth_access a JOIN credentials t ON t.id=a.token_id WHERE a.grant_id=g.id AND t.revoked=0 AND t.expires_at>?),
		EXISTS(SELECT 1 FROM oauth_refresh r WHERE r.grant_id=g.id AND r.expires_at>?)
		FROM oauth_grants g JOIN oauth_clients c ON c.id=g.client_id CROSS JOIN oauth_config o WHERE o.id=1 AND g.id>? ORDER BY g.id LIMIT ?`, p.ObservedAt, p.ObservedAt, after, limit+1)
	if err != nil {
		return CredentialPage[OAuthGrantInventory]{}, err
	}
	defer rows.Close()
	for rows.Next() {
		var item OAuthGrantInventory
		var revoked int
		var epoch, enabled, resource, access, refresh bool
		if err := rows.Scan(&item.ID, &item.ClientID, &item.ClientName, &item.CreatedAt, &revoked, &epoch, &enabled, &resource, &access, &refresh); err != nil {
			return CredentialPage[OAuthGrantInventory]{}, err
		}
		switch {
		case revoked != 0:
			item.Status = "REVOKED"
		case !enabled:
			item.Status = "DISABLED"
		case !epoch:
			item.Status = "STALE_EPOCH"
		case !resource:
			item.Status = "RESOURCE_MISMATCH"
		default:
			item.AccessValid, item.RefreshValid = access, refresh
			switch {
			case access:
				item.Status = "ACCESS_VALID"
			case refresh:
				item.Status = "REFRESH_ONLY"
			default:
				item.Status = "EXPIRED"
			}
		}
		p.Items = append(p.Items, item)
	}
	if err := rows.Err(); err != nil {
		return CredentialPage[OAuthGrantInventory]{}, err
	}
	finishCredentialPage(&p, limit, func(v OAuthGrantInventory) string { return v.ID })
	return p, nil
}

func (s *Store) ListBearerPage(ctx context.Context, limit int, after string) (CredentialPage[BearerInventory], error) {
	p := CredentialPage[BearerInventory]{Items: []BearerInventory{}, ObservedAt: time.Now().Unix()}
	if !credentialPageLimit(limit, after, validHexID) {
		return CredentialPage[BearerInventory]{}, ErrOAuthInvalid
	}
	rows, err := s.db.QueryContext(ctx, `SELECT c.id,c.created_at,c.expires_at,c.revoked FROM credentials c
		WHERE c.id>? AND NOT EXISTS(SELECT 1 FROM oauth_access a WHERE a.token_id=c.id) ORDER BY c.id LIMIT ?`, after, limit+1)
	if err != nil {
		return CredentialPage[BearerInventory]{}, err
	}
	defer rows.Close()
	for rows.Next() {
		var item BearerInventory
		var revoked int
		if err := rows.Scan(&item.ID, &item.CreatedAt, &item.ExpiresAt, &revoked); err != nil {
			return CredentialPage[BearerInventory]{}, err
		}
		switch {
		case revoked != 0:
			item.Status = "REVOKED"
		case item.ExpiresAt <= p.ObservedAt:
			item.Status = "EXPIRED"
		default:
			item.Status = "ACCESS_VALID"
		}
		p.Items = append(p.Items, item)
	}
	if err := rows.Err(); err != nil {
		return CredentialPage[BearerInventory]{}, err
	}
	finishCredentialPage(&p, limit, func(v BearerInventory) string { return v.ID })
	return p, nil
}

// A removed unused registration must have no grant, pending live consent or
// live authorization code. Expired flow records for that exact client can be
// removed in the same transaction. No credential or grant history is deleted.
var ErrOAuthClientInUse = errors.New("OAuth client has retained grants or live authorization flows; removal refused")

func (s *Store) RemoveUnusedOAuthClient(ctx context.Context, id string) error {
	if !validOAuthClientID(id) {
		return ErrOAuthInvalid
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	now := time.Now().Unix()
	for _, query := range []string{
		"DELETE FROM oauth_pending WHERE client_id=? AND expires_at<=?",
		"DELETE FROM oauth_codes WHERE client_id=? AND expires_at<=?",
	} {
		if _, err := tx.ExecContext(ctx, query, id, now); err != nil {
			return err
		}
	}
	res, err := tx.ExecContext(ctx, `DELETE FROM oauth_clients WHERE id=?
		AND NOT EXISTS(SELECT 1 FROM oauth_grants WHERE client_id=?)
		AND NOT EXISTS(SELECT 1 FROM oauth_pending WHERE client_id=?)
		AND NOT EXISTS(SELECT 1 FROM oauth_codes WHERE client_id=?)`, id, id, id, id)
	if err != nil {
		return err
	}
	n, err := res.RowsAffected()
	if err != nil {
		return err
	}
	if n != 1 {
		var exists int
		err := tx.QueryRowContext(ctx, "SELECT 1 FROM oauth_clients WHERE id=?", id).Scan(&exists)
		if err == sql.ErrNoRows {
			return ErrNotFound
		}
		if err != nil {
			return err
		}
		return ErrOAuthClientInUse
	}
	return tx.Commit()
}
