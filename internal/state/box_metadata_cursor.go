package state

import (
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"

	"github.com/vanishs/boxweave/internal/usermetadata"
)

// MetadataListCursor is an authenticated continuation of a bounded owned-UUID
// scan, not a native snapshot or an authorization grant. The filter itself
// is hashed, not echoed in the cursor.
type MetadataListScope struct {
	Layer, Actor, Name, NamePrefix, Status string
	Filter                                 map[string]string
}
type metadataListCursor struct{ After, Scope, MAC string }

func (s *Store) metadataListCursor(ctx context.Context, scope MetadataListScope, after, cursor string) (string, error) {
	if scope.Layer == "" || !validHexID(scope.Actor) || !usermetadata.ValidFilter(scope.Filter) || len(scope.Filter) == 0 || len(cursor) > 512 || (after != "" && cursor != "") {
		return "", ErrInvalid
	}
	var secret []byte
	if err := s.db.QueryRowContext(ctx, "SELECT secret FROM cursor_secrets WHERE id=1").Scan(&secret); err != nil {
		return "", err
	}
	if len(secret) != 32 {
		return "", ErrState
	}
	raw, err := json.Marshal(scope)
	if err != nil {
		return "", err
	}
	digest := sha256.Sum256(raw)
	want := hex.EncodeToString(digest[:])
	sign := func(c metadataListCursor) string {
		h := hmac.New(sha256.New, secret)
		h.Write([]byte("boxweave-user-metadata-list-v1\x00" + c.Scope + "\x00" + c.After))
		return hex.EncodeToString(h.Sum(nil))
	}
	if cursor != "" {
		raw, e := base64.RawURLEncoding.DecodeString(cursor)
		var c metadataListCursor
		if e != nil || len(raw) > 256 || json.Unmarshal(raw, &c) != nil || c.Scope != want || !validActivityBoxID(c.After) || !hmac.Equal([]byte(c.MAC), []byte(sign(c))) {
			return "", ErrInvalid
		}
		return c.After, nil
	}
	if after == "" {
		return "", nil
	}
	if !validActivityBoxID(after) {
		return "", ErrInvalid
	}
	c := metadataListCursor{After: after, Scope: want}
	c.MAC = sign(c)
	b, err := json.Marshal(c)
	if err != nil {
		return "", err
	}
	return base64.RawURLEncoding.EncodeToString(b), nil
}
func (s *Store) DecodeMetadataListCursor(ctx context.Context, scope MetadataListScope, cursor string) (string, error) {
	return s.metadataListCursor(ctx, scope, "", cursor)
}
func (s *Store) EncodeMetadataListCursor(ctx context.Context, scope MetadataListScope, after string) (string, error) {
	return s.metadataListCursor(ctx, scope, after, "")
}
