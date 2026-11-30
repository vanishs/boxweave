package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"
)

type TransferRange struct {
	OperationID string `json:"operation_id,omitempty"`
	Offset      int64  `json:"offset"`
	Length      int64  `json:"length"`
}
type transferPrefixResult struct {
	Prefix, Attempts int64
	Pending          *TransferRange
	PendingHash      string
	PendingState     string
}

func transferPrefix(ctx context.Context, tx *sql.Tx, t transferRecord) (transferPrefixResult, error) {
	var p transferPrefixResult
	rows, e := tx.QueryContext(ctx, `SELECT r.operation_id,r.byte_offset,r.byte_length,r.sha256,r.state,o.action,o.layer,o.box_uuid,o.incarnation,o.state,o.safe_intent FROM file_transfer_ranges r LEFT JOIN operations o ON o.id=r.operation_id WHERE r.begin_operation_id=? ORDER BY r.byte_offset,r.operation_id LIMIT ?`, t.ID, t.Attempts+1)
	if e != nil {
		return p, e
	}
	defer rows.Close()
	for rows.Next() {
		var r TransferRange
		var hash, rs, action, layer, box, inc, os string
		var raw []byte
		if e = rows.Scan(&r.OperationID, &r.Offset, &r.Length, &hash, &rs, &action, &layer, &box, &inc, &os, &raw); e != nil {
			return p, e
		}
		p.Attempts++
		var orig transferOriginal
		if p.Attempts > t.Attempts || action != "box_file_transfer" || layer != t.Original.Destination.Project || box != t.Original.Destination.UUID || inc != t.Original.Destination.Incarnation || json.Unmarshal(raw, &orig) != nil || orig.Request.Mode != "chunk" || orig.Request.TransferID != t.ID || orig.Destination != t.Original.Destination || orig.Request.Size != r.Length || orig.Request.Offset != r.Offset || orig.Request.SHA256 != hash || !validTransferHex(hash, 64) || r.Offset < 0 || r.Offset >= t.Total || r.Offset%t.Chunk != 0 || r.Length != min(t.Chunk, t.Total-r.Offset) {
			return transferPrefixResult{}, ErrState
		}
		switch rs {
		case "VERIFIED":
			if os != "SUCCEEDED" || r.Offset != p.Prefix || p.Pending != nil {
				return transferPrefixResult{}, ErrState
			}
			p.Prefix += r.Length
		case "PENDING":
			if p.Pending != nil || r.Offset != p.Prefix || (os != "ADMITTED" && os != "DISPATCHING" && os != "UNKNOWN") {
				return transferPrefixResult{}, ErrState
			}
			p.Pending = &r
			p.PendingHash = hash
			p.PendingState = os
		case "FAILED_NO_EFFECT":
			if os != "FAILED" && os != "CANCELLED" {
				return transferPrefixResult{}, ErrState
			}
		default:
			return transferPrefixResult{}, ErrState
		}
	}
	return p, rows.Err()
}

type TransferFinal struct {
	Kind        string `json:"kind"`
	OperationID string `json:"operation_id"`
}
type TransferProgress struct {
	TransferID               string         `json:"transfer_id"`
	State                    string         `json:"state"`
	TotalBytes               int64          `json:"total_bytes"`
	VerifiedPrefixBytes      int64          `json:"verified_prefix_bytes"`
	ChunkBytes               int64          `json:"chunk_bytes"`
	NextRange                *TransferRange `json:"next_range,omitempty"`
	PendingRange             *TransferRange `json:"pending_range,omitempty"`
	Final                    *TransferFinal `json:"final,omitempty"`
	StageReleased            bool           `json:"stage_released"`
	AttemptsRemaining        int64          `json:"range_attempts_remaining"`
	ExpiresAt                int64          `json:"expires_at_ns"`
	AsOf                     int64          `json:"as_of_ns"`
	Source                   string         `json:"source"`
	SnapshotMatchesOperation bool           `json:"snapshot_matches_operation"`
}

func (s *Store) ReadTransferProgress(ctx context.Context, layer string, receipt Receipt) (*TransferProgress, error) {
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		return nil, e
	}
	defer tx.Rollback()
	t, e := readTransfer(ctx, tx, layer, receipt.ID)
	if errors.Is(e, ErrNotFound) {
		return nil, nil
	}
	if e != nil {
		return nil, e
	}
	p, e := transferPrefix(ctx, tx, t)
	if e != nil {
		return nil, e
	}
	now := time.Now().UnixNano()
	out := &TransferProgress{TransferID: t.ID, State: t.State, TotalBytes: t.Total, VerifiedPrefixBytes: p.Prefix, ChunkBytes: t.Chunk, PendingRange: p.Pending, StageReleased: t.Released, AttemptsRemaining: t.Attempts - p.Attempts, ExpiresAt: t.Expires, AsOf: now, Source: "SQLITE_DURABLE", SnapshotMatchesOperation: t.BeginState == receipt.State && t.Updated == receipt.UpdatedAt}
	if t.FinalID != "" {
		var raw []byte
		var action, finalLayer, box, inc, finalState string
		if e = tx.QueryRowContext(ctx, "SELECT safe_intent,action,layer,box_uuid,incarnation,state FROM operations WHERE id=?", t.FinalID).Scan(&raw, &action, &finalLayer, &box, &inc, &finalState); e != nil {
			return nil, e
		}
		var final transferOriginal
		if json.Unmarshal(raw, &final) != nil || action != "box_file_transfer" || finalLayer != layer || box != t.Original.Destination.UUID || inc != t.Original.Destination.Incarnation || final.Destination != t.Original.Destination || final.Request.TransferID != t.ID || final.Request.Mode != t.FinalKind || !final.Request.valid() {
			return nil, ErrState
		}
		if (t.State == "COMMITTED" || t.State == "ABORTED") && finalState != "SUCCEEDED" {
			return nil, ErrState
		}
		if t.State == "COMMITTED" && (p.Prefix != t.Total || p.Pending != nil) {
			return nil, ErrState
		}
		out.Final = &TransferFinal{Kind: t.FinalKind, OperationID: t.FinalID}
	}
	ownedErr := verifyTransferOwnedTx(ctx, tx, t.Original.Destination)
	if ownedErr != nil && !errors.Is(ownedErr, ErrNotFound) {
		return nil, ownedErr
	}
	if ownedErr == nil && out.SnapshotMatchesOperation && t.State == "OPEN" && t.BeginState == "SUCCEEDED" && !t.Released && p.Pending == nil && now < t.Expires && p.Attempts < t.Attempts && p.Prefix < t.Total {
		out.NextRange = &TransferRange{Offset: p.Prefix, Length: min(t.Chunk, t.Total-p.Prefix)}
	}
	return out, tx.Commit()
}
