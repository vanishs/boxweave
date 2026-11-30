package control

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
	"io"
)

type fileTransferInput struct {
	Mode           string            `json:"mode"`
	Source         state.TransferRef `json:"source,omitempty"`
	Destination    state.TransferRef `json:"destination,omitempty"`
	Size           int64             `json:"size,omitempty"`
	Offset         int64             `json:"offset,omitempty"`
	SHA256         string            `json:"sha256,omitempty"`
	TransferID     string            `json:"transfer_id,omitempty"`
	ContentBase64  string            `json:"content_base64,omitempty"`
	IdempotencyKey string            `json:"idempotency_key"`
	WorkRef        string            `json:"work_ref,omitempty"`
	AgentRef       string            `json:"agent_ref,omitempty"`
}

func transferNativeError(e error) error {
	if errors.Is(e, native.ErrGuestFileExists) {
		return state.PreDispatchError{Class: "SFTP_EXCLUSIVE_TARGET_EXISTS"}
	}
	if errors.Is(e, native.ErrGuestFilePreDispatchDenied) {
		return state.PreDispatchError{Class: "SFTP_TRANSFER_PREFLIGHT_DENIED"}
	}
	return e
}
func (s *Service) registerFileTransfer(server *mcp.Server) {
	addStrictTool(server, &mcp.Tool{Name: "box_file_transfer", Description: "Bounded exclusive native file copy or persistent single-file upload (begin, chunk, commit, abort). Never overwrites, no atomic visibility or native fsync guarantee. Transfer ID is original begin Operation ID; query operation_get for verified prefix. Use box_file_read for download.", Annotations: mutationAnnotations(true)}, func(ctx context.Context, req *mcp.CallToolRequest, in fileTransferInput) (*mcp.CallToolResult, state.Receipt, error) {
		p, e := s.requestPrincipal(req)
		if e != nil {
			return nil, state.Receipt{}, e
		}
		if e = s.Store.RequireActiveTokenID(ctx, p.TokenID); e != nil {
			return nil, state.Receipt{}, e
		}
		r := state.TransferRequest{Mode: in.Mode, Source: in.Source, Destination: in.Destination, TransferID: in.TransferID, Size: in.Size, Offset: in.Offset, SHA256: in.SHA256}
		var data []byte
		if in.Mode == "chunk" {
			if len(in.ContentBase64) > base64.StdEncoding.EncodedLen(int(state.TransferChunkBytes)) {
				return nil, state.Receipt{}, state.ErrInvalid
			}
			data, e = base64.StdEncoding.Strict().DecodeString(in.ContentBase64)
			h := sha256.Sum256(data)
			if e != nil || len(data) == 0 || int64(len(data)) > state.TransferChunkBytes || hex.EncodeToString(h[:]) != r.SHA256 {
				return nil, state.Receipt{}, state.ErrInvalid
			}
			r.Size = int64(len(data))
		}
		if in.Mode == "copy" && !validWorkflowPath(in.Source.Path) || (in.Mode == "copy" || in.Mode == "begin") && !validWorkflowPath(in.Destination.Path) {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		work, agent, e := boundedWorkLabels(req, in.WorkRef, in.AgentRef)
		if e != nil {
			return nil, state.Receipt{}, e
		}
		tracking, e := newTrackingID()
		if e != nil {
			return nil, state.Receipt{}, e
		}
		a := state.Admission{Layer: p.Layer, ActorID: p.ActorID, TokenID: p.TokenID, Key: in.IdempotencyKey, WorkRef: work, AgentRef: agent, RequestID: tracking}
		old, duplicate, e := s.Store.ReplayFileTransfer(ctx, a, r)
		if e != nil {
			return nil, state.Receipt{}, e
		}
		if duplicate {
			return &mcp.CallToolResult{}, old, nil
		}
		var src, dst state.OwnedBox
		if r.Mode == "copy" || r.Mode == "begin" {
			dst, e = s.readOwned(ctx, req, r.Destination.BoxID)
			if e != nil {
				return nil, state.Receipt{}, e
			}
			if r.Mode == "copy" {
				src, e = s.readOwned(ctx, req, r.Source.BoxID)
				if e != nil {
					return nil, state.Receipt{}, e
				}
			}
		} else {
			original, e := s.Store.TransferDestination(ctx, p.Layer, r.TransferID)
			if e != nil {
				return nil, state.Receipt{}, e
			}
			dst, e = s.readOwned(ctx, req, original.UUID)
			if e != nil {
				return nil, state.Receipt{}, e
			}
			if dst != original {
				return nil, state.Receipt{}, state.ErrState
			}
		}
		rec, e := s.Store.AdmitFileTransfer(ctx, a, r, src, dst)
		if e != nil {
			return nil, state.Receipt{}, e
		}
		if rec.Duplicate {
			return &mcp.CallToolResult{}, rec, nil
		}
		copyEffect := func(ctx context.Context, src state.OwnedBox, sref state.TransferRef, dst state.OwnedBox, dref state.TransferRef) (int64, string, error) {
			result, e := s.Native.CopyGuestFile(ctx, src.Name, src.UUID, sref.Path, dst.Name, dst.UUID, dref.Path)
			return result.Bytes, result.SHA256, transferNativeError(e)
		}
		publishEffect := func(ctx context.Context, dst state.OwnedBox, dref state.TransferRef, reader io.Reader, size int64, hash string) error {
			return transferNativeError(s.Native.PublishGuestTransfer(ctx, dst.Name, dst.UUID, dref.Path, reader, size, hash))
		}
		if e = s.worker().SubmitFileTransfer(rec.ID, data, copyEffect, publishEffect); e != nil {
			return &mcp.CallToolResult{}, rec, errors.Join(e, state.ErrState)
		}
		return &mcp.CallToolResult{}, rec, nil
	})
}
