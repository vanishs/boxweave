package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"slices"
	"strconv"
	"strings"
	"time"
)

const ArtifactMaxChunkBytes int64 = 1 << 20
const ArtifactMinChunkBytes int64 = 64 << 10
const ArtifactMaxBytes int64 = 4 << 30
const ArtifactMaxReservedBytes int64 = 8 << 30
const ArtifactMaxObjects = 32

// Size and SHA256 refer to the full artifact for begin and the bounded
// individual range for chunk. Raw content never enters the ledger.
type ArtifactIntent struct {
	Kind       string `json:"kind,omitempty"`
	ArtifactID string `json:"artifact_id,omitempty"`
	Size       int64  `json:"size,omitempty"`
	Offset     int64  `json:"offset,omitempty"`
	ChunkBytes int64  `json:"chunk_bytes,omitempty"`
	SHA256     string `json:"sha256,omitempty"`
}

type Artifact struct {
	ID            string `json:"artifact_id"`
	Kind          string `json:"kind"`
	State         string `json:"state"`
	Size          int64  `json:"size"`
	SHA256        string `json:"sha256"`
	ChunkBytes    int64  `json:"chunk_bytes"`
	VerifiedBytes int64  `json:"verified_bytes"`
	BusyOperation string `json:"busy_operation_id,omitempty"`
	BusyState     string `json:"busy_state,omitempty"`
	identity      transferStageIdentity
}

func IsArtifactAction(action string) bool {
	switch action {
	case "artifact_begin", "artifact_chunk", "artifact_commit", "artifact_abort", "artifact_delete":
		return true
	}
	return false
}

func ArtifactResource(id string) string { return "artifact:" + id }
func ArtifactNewResource(layer string) string { return "artifact-new:" + layer }

func (i ArtifactIntent) valid(action string) bool {
	switch action {
	case "artifact_begin":
		return i.ArtifactID == "" && (i.Kind == "instance_backup" || i.Kind == "image") &&
			i.Size > 0 && i.Size <= ArtifactMaxBytes && i.Offset == 0 &&
			i.ChunkBytes >= ArtifactMinChunkBytes && i.ChunkBytes <= ArtifactMaxChunkBytes && validTransferHex(i.SHA256, 64)
	case "artifact_chunk":
		return validHexID(i.ArtifactID) && i.Kind == "" && i.ChunkBytes == 0 &&
			i.Offset >= 0 && i.Offset <= ArtifactMaxBytes && i.Size > 0 &&
			i.Size <= ArtifactMaxChunkBytes && i.Size <= ArtifactMaxBytes-i.Offset && validTransferHex(i.SHA256, 64)
	case "artifact_commit", "artifact_abort", "artifact_delete":
		return validHexID(i.ArtifactID) && i.Kind == "" && i.Size == 0 && i.Offset == 0 && i.ChunkBytes == 0 && i.SHA256 == ""
	}
	return false
}

const artifactIdentityPrefix = "ARTIFACT_STAGE:"
const liveArtifactPredicate = `o.action='artifact_begin' AND o.state IN ('ADMITTED','DISPATCHING','VERIFYING','UNKNOWN','SUCCEEDED')
 AND NOT EXISTS (SELECT 1 FROM operations d JOIN operation_events de ON de.operation_id=d.id
 WHERE d.layer=o.layer AND d.action IN ('artifact_abort','artifact_delete') AND d.state='SUCCEEDED'
 AND d.resource_key='artifact:'||o.id AND json_valid(d.safe_intent) AND json_extract(d.safe_intent,'$.artifact_id')=o.id
 AND de.state='SUCCEEDED' AND de.safe_detail='ARTIFACT_ABSENCE_VERIFIED')`

const artifactSelect = `SELECT o.id,o.safe_intent,e.safe_detail FROM operations o JOIN operation_events e ON e.operation_id=o.id
 WHERE ` + liveArtifactPredicate + ` AND o.state='SUCCEEDED' AND e.state='SUCCEEDED' AND substr(e.safe_detail,1,15)='ARTIFACT_STAGE:'`

func artifactScan(row interface{ Scan(...any) error }) (Artifact, error) {
	var a Artifact
	var raw, detail string
	err := row.Scan(&a.ID, &raw, &detail)
	if errors.Is(err, sql.ErrNoRows) {
		return a, ErrNotFound
	}
	if err != nil {
		return a, err
	}
	var in ArtifactIntent
	if !validHexID(a.ID) || json.Unmarshal([]byte(raw), &in) != nil || !in.valid("artifact_begin") || !strings.HasPrefix(detail, artifactIdentityPrefix) {
		return Artifact{}, ErrState
	}
	device, inode, ok := strings.Cut(strings.TrimPrefix(detail, artifactIdentityPrefix), ":")
	if !ok || !validStageIdentityPart(device) || !validStageIdentityPart(inode) {
		return Artifact{}, ErrState
	}
	a.Kind, a.Size, a.SHA256, a.ChunkBytes, a.State = in.Kind, in.Size, in.SHA256, in.ChunkBytes, "OPEN"
	a.identity = transferStageIdentity{Device: device, Inode: inode}
	return a, nil
}

func validStageIdentityPart(s string) bool {
	n, err := strconv.ParseUint(s, 10, 64)
	return err == nil && strconv.FormatUint(n, 10) == s
}

func readArtifactProgress(ctx context.Context, q credentialRowQuery, layer string, a Artifact) (Artifact, error) {
	var count, prefix int64
	err := q.QueryRowContext(ctx, `SELECT COUNT(*),COALESCE(SUM(json_extract(o.safe_intent,'$.size')),0)
 FROM operations o JOIN operation_events e ON e.operation_id=o.id
 WHERE o.layer=? AND o.action='artifact_chunk' AND o.state='SUCCEEDED' AND o.resource_key=?
 AND json_valid(o.safe_intent) AND json_extract(o.safe_intent,'$.artifact_id')=?
 AND e.state='SUCCEEDED' AND e.safe_detail='ARTIFACT_RANGE_VERIFIED'`, layer, ArtifactResource(a.ID), a.ID).Scan(&count, &prefix)
	if err != nil {
		return Artifact{}, err
	}
	if prefix < 0 || prefix > a.Size || count < 0 || (prefix != a.Size && prefix%a.ChunkBytes != 0) ||
		count != (prefix+a.ChunkBytes-1)/a.ChunkBytes {
		return Artifact{}, ErrState
	}
	a.VerifiedBytes = prefix
	var seals int
	err = q.QueryRowContext(ctx, `SELECT COUNT(*) FROM operations o JOIN operation_events e ON e.operation_id=o.id
 WHERE o.layer=? AND o.action='artifact_commit' AND o.state='SUCCEEDED' AND o.resource_key=?
 AND json_valid(o.safe_intent) AND json_extract(o.safe_intent,'$.artifact_id')=?
 AND e.state='SUCCEEDED' AND e.safe_detail='ARTIFACT_SEALED'`, layer, ArtifactResource(a.ID), a.ID).Scan(&seals)
	if err != nil || seals > 1 || (seals == 1 && prefix != a.Size) {
		return Artifact{}, ErrState
	}
	if seals == 1 {
		a.State = "SEALED"
	}
	err = q.QueryRowContext(ctx, `SELECT o.id,o.state FROM operations o JOIN operation_resource_claims c ON c.operation_id=o.id
 WHERE c.layer=? AND c.resource_key=? AND o.state IN ('ADMITTED','DISPATCHING','VERIFYING','RUNNING','UNKNOWN')
 ORDER BY (o.state='UNKNOWN') DESC,o.created_at,o.id LIMIT 1`, layer, ArtifactResource(a.ID)).Scan(&a.BusyOperation, &a.BusyState)
	if err != nil && !errors.Is(err, sql.ErrNoRows) {
		return Artifact{}, err
	}
	return a, nil
}

func readArtifact(ctx context.Context, q credentialRowQuery, layer, id string) (Artifact, error) {
	if layer == "" || !validHexID(id) {
		return Artifact{}, ErrInvalid
	}
	a, err := artifactScan(q.QueryRowContext(ctx, artifactSelect+" AND o.layer=? AND o.id=?", layer, id))
	if err != nil {
		return Artifact{}, err
	}
	return readArtifactProgress(ctx, q, layer, a)
}

func (s *Store) Artifact(ctx context.Context, layer, id string) (Artifact, error) {
	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return Artifact{}, err
	}
	defer tx.Rollback()
	a, err := readArtifact(ctx, tx, layer, id)
	if err != nil {
		return Artifact{}, err
	}
	return a, tx.Commit()
}

func (s *Store) ListArtifacts(ctx context.Context, layer, after string, limit int) ([]Artifact, string, error) {
	if layer == "" || (after != "" && !validHexID(after)) || limit < 0 || limit > 50 {
		return nil, "", ErrInvalid
	}
	if limit == 0 {
		limit = 20
	}
	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return nil, "", err
	}
	defer tx.Rollback()
	rows, err := tx.QueryContext(ctx, artifactSelect+" AND o.layer=? AND o.id>? ORDER BY o.id LIMIT ?", layer, after, limit+1)
	if err != nil {
		return nil, "", err
	}
	out := make([]Artifact, 0, limit)
	next := ""
	for rows.Next() {
		a, e := artifactScan(rows)
		if e != nil {
			rows.Close()
			return nil, "", e
		}
		if len(out) == limit {
			next = out[len(out)-1].ID
			break
		}
		out = append(out, a)
	}
	err = rows.Err()
	ce := rows.Close()
	if err != nil {
		return nil, "", err
	}
	if ce != nil {
		return nil, "", ce
	}
	for i := range out {
		out[i], err = readArtifactProgress(ctx, tx, layer, out[i])
		if err != nil {
			return nil, "", err
		}
	}
	return out, next, tx.Commit()
}

func validateArtifactAdmissionTx(ctx context.Context, tx *sql.Tx, a Admission, claims []string) error {
	if !IsArtifactAction(a.Action) {
		return nil
	}
	var in ArtifactIntent
	if a.BoxUUID != "" || a.Incarnation != "" || json.Unmarshal(a.SafeIntent, &in) != nil || !in.valid(a.Action) {
		return ErrInvalid
	}
	key := ArtifactResource(in.ArtifactID)
	if a.Action == "artifact_begin" {
		key = ArtifactNewResource(a.Layer)
	}
	if a.ResourceKey != key || !slices.Equal(claims, []string{key}) {
		return ErrInvalid
	}
	if a.Action == "artifact_begin" {
		var count, reserved int64
		err := tx.QueryRowContext(ctx, "SELECT COUNT(*),COALESCE(SUM(json_extract(o.safe_intent,'$.size')),0) FROM operations o WHERE "+liveArtifactPredicate).Scan(&count, &reserved)
		if err != nil {
			return err
		}
		if count >= ArtifactMaxObjects || reserved < 0 || reserved > ArtifactMaxReservedBytes-in.Size {
			return ErrResourceLocked
		}
		return nil
	}
	current, err := readArtifact(ctx, tx, a.Layer, in.ArtifactID)
	if err != nil {
		return err
	}
	if current.BusyOperation != "" {
		return ErrResourceLocked
	}
	switch a.Action {
	case "artifact_chunk":
		if current.State != "OPEN" || in.Offset != current.VerifiedBytes || in.Size != min(current.ChunkBytes, current.Size-current.VerifiedBytes) {
			return ErrInvalid
		}
	case "artifact_commit":
		if current.State != "OPEN" || current.VerifiedBytes != current.Size {
			return ErrState
		}
	case "artifact_abort":
		if current.State != "OPEN" {
			return ErrState
		}
	case "artifact_delete":
		if current.State != "SEALED" {
			return ErrState
		}
	}
	return nil
}

// The local artifact operation and its observation commit in one transaction.
// The bytes themselves are always verified before this call. There is no
// synthetic native ID for controller-private staging.
func (s *Store) finishArtifact(ctx context.Context, id, layer, action string, intent ArtifactIntent, identity transferStageIdentity) error {
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var raw, resource string
	if err = tx.QueryRowContext(ctx, "SELECT safe_intent,resource_key FROM operations WHERE id=? AND layer=? AND action=? AND state='DISPATCHING' AND native_operation_id='' AND box_uuid='' AND incarnation=''", id, layer, action).Scan(&raw, &resource); err != nil {
		return err
	}
	var stored ArtifactIntent
	if json.Unmarshal([]byte(raw), &stored) != nil || stored != intent || !intent.valid(action) {
		return ErrState
	}
	var detail string
	if action == "artifact_begin" {
		if resource != ArtifactNewResource(layer) || !validStageIdentityPart(identity.Device) || !validStageIdentityPart(identity.Inode) {
			return ErrState
		}
		detail = fmt.Sprintf("%s%s:%s", artifactIdentityPrefix, identity.Device, identity.Inode)
	} else {
		a, err := readArtifact(ctx, tx, layer, intent.ArtifactID)
		if err != nil || resource != ArtifactResource(intent.ArtifactID) || a.BusyOperation != id || a.BusyState != "DISPATCHING" || a.identity != identity {
			return ErrState
		}
		switch action {
		case "artifact_chunk":
			if a.State != "OPEN" || intent.Offset != a.VerifiedBytes || intent.Size != min(a.ChunkBytes, a.Size-a.VerifiedBytes) {
				return ErrState
			}
			detail = "ARTIFACT_RANGE_VERIFIED"
		case "artifact_commit":
			if a.State != "OPEN" || a.VerifiedBytes != a.Size {
				return ErrState
			}
			detail = "ARTIFACT_SEALED"
		case "artifact_abort", "artifact_delete":
			if (action == "artifact_abort" && a.State != "OPEN") || (action == "artifact_delete" && a.State != "SEALED") {
				return ErrState
			}
			detail = "ARTIFACT_ABSENCE_VERIFIED"
		default:
			return ErrInvalid
		}
	}
	now := time.Now().UnixNano()
	if err = oneTransferRow(tx.ExecContext(ctx, "UPDATE operations SET state='SUCCEEDED',error_class='',updated_at=? WHERE id=? AND state='DISPATCHING' AND native_operation_id=''", now, id)); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'SUCCEEDED',?)", id, now, detail); err != nil {
		return err
	}
	return tx.Commit()
}
