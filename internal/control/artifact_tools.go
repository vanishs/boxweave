package control

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/state"
)

type artifactApplyInput struct {
	mutationBase
	Mode          string `json:"mode"`
	Kind          string `json:"kind,omitempty"`
	ArtifactID    string `json:"artifact_id,omitempty"`
	Size          int64  `json:"size,omitempty"`
	Offset        int64  `json:"offset,omitempty"`
	ChunkBytes    int64  `json:"chunk_bytes,omitempty"`
	SHA256        string `json:"sha256,omitempty"`
	ContentBase64 string `json:"content_base64,omitempty"`
}

type artifactReadInput struct {
	Mode       string `json:"mode"`
	ArtifactID string `json:"artifact_id,omitempty"`
	Cursor     string `json:"cursor,omitempty"`
	Limit      int    `json:"limit,omitempty"`
	Offset     int64  `json:"offset,omitempty"`
	Bytes      int64  `json:"bytes,omitempty"`
}

type artifactReadResult struct {
	TrackingID string              `json:"tracking_id"`
	Artifacts  []state.Artifact    `json:"artifacts,omitempty"`
	NextCursor string              `json:"next_cursor,omitempty"`
	Page       *state.ArtifactPage `json:"page,omitempty"`
}

func (s *Service) registerArtifactTools(server *mcp.Server) {
	addStrictTool(server, &mcp.Tool{Name: "artifact_apply", Description: "Manage controller-private archive bytes independently of Boxes: begin(kind=image/instance_backup,size,sha256,chunk_bytes optional 64KiB..1MiB), chunk(artifact_id,offset,sha256,content_base64), commit(artifact_id), abort(open artifact_id), delete(sealed artifact_id). The begin original operation_id is the artifact_id. Use artifact_read detail to resume at verified_bytes; the final chunk may be short. Seal requires exact total SHA-256 and size. Sealing bytes does not certify native import compatibility. No host paths; no synthetic native receipt.", Annotations: mutationAnnotations(true)}, s.applyArtifact)
	addStrictTool(server, &mcp.Tool{Name: "artifact_read", Description: "List independent owned staged or sealed artifacts, inspect one artifact_id and verified prefix, or read a bounded base64 page from sealed bytes (mode=read,artifact_id,offset,bytes). Returns per-page and whole-artifact SHA-256, next_offset, and EOF. No host paths or native configuration. Artifact metadata is durable ledger state, not a native import witness.", Annotations: readToolAnnotations()}, s.readArtifacts)
}

func (s *Service) applyArtifact(ctx context.Context, req *mcp.CallToolRequest, in artifactApplyInput) (*mcp.CallToolResult, state.Receipt, error) {
	p, err := s.requestPrincipal(req)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	action := "artifact_" + in.Mode
	if !state.IsArtifactAction(action) {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	intent := state.ArtifactIntent{Kind: in.Kind, ArtifactID: in.ArtifactID, Size: in.Size, Offset: in.Offset, ChunkBytes: in.ChunkBytes, SHA256: in.SHA256}
	resource := state.ArtifactResource(in.ArtifactID)
	var data []byte
	if in.Mode == "begin" {
		resource = state.ArtifactNewResource(p.Layer)
		if intent.ChunkBytes == 0 {
			intent.ChunkBytes = state.ArtifactMaxChunkBytes
		}
	}
	if in.Mode == "chunk" {
		if len(in.ContentBase64) > base64.StdEncoding.EncodedLen(int(state.ArtifactMaxChunkBytes)) {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		data, err = base64.StdEncoding.Strict().DecodeString(in.ContentBase64)
		if err != nil || len(data) == 0 || int64(len(data)) > state.ArtifactMaxChunkBytes || (in.Size != 0 && in.Size != int64(len(data))) {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		h := sha256.Sum256(data)
		if hex.EncodeToString(h[:]) != in.SHA256 {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		intent.Size = int64(len(data))
	} else if in.ContentBase64 != "" {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	r, err := s.admitEnvironment(ctx, req, action, in.IdempotencyKey, "", resource, in.WorkRef, in.AgentRef, intent, nil)
	if err != nil {
		return nil, r, err
	}
	if !r.Duplicate {
		err = s.worker().SubmitArtifact(r.ID, data)
	}
	return &mcp.CallToolResult{}, r, err
}

func (s *Service) readArtifacts(ctx context.Context, req *mcp.CallToolRequest, in artifactReadInput) (*mcp.CallToolResult, artifactReadResult, error) {
	var out artifactReadResult
	p, err := s.requestPrincipal(req)
	if err != nil {
		return nil, out, err
	}
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	out.TrackingID, err = newTrackingID()
	if err != nil {
		return nil, out, err
	}
	switch in.Mode {
	case "list":
		if in.ArtifactID != "" || in.Offset != 0 || in.Bytes != 0 {
			return nil, out, state.ErrInvalid
		}
		out.Artifacts, out.NextCursor, err = s.Store.ListArtifacts(ctx, p.Layer, in.Cursor, in.Limit)
	case "detail":
		if in.ArtifactID == "" || in.Cursor != "" || in.Limit != 0 || in.Offset != 0 || in.Bytes != 0 {
			return nil, out, state.ErrInvalid
		}
		var a state.Artifact
		a, err = s.Store.Artifact(ctx, p.Layer, in.ArtifactID)
		out.Artifacts = []state.Artifact{a}
	case "read":
		if in.ArtifactID == "" || in.Cursor != "" || in.Limit != 0 || in.Offset < 0 {
			return nil, out, state.ErrInvalid
		}
		if in.Bytes == 0 {
			in.Bytes = state.ArtifactMaxChunkBytes
		}
		var a state.Artifact
		var data []byte
		a, data, err = s.Store.ReadArtifactRange(ctx, p.Layer, in.ArtifactID, in.Offset, in.Bytes)
		if err == nil {
			h := sha256.Sum256(data)
			next := in.Offset + int64(len(data))
			out.Page = &state.ArtifactPage{ArtifactID: a.ID, Offset: in.Offset, NextOffset: next, TotalBytes: a.Size, SHA256: a.SHA256, ChunkSHA256: hex.EncodeToString(h[:]), ContentBase64: base64.StdEncoding.EncodeToString(data), Ended: next == a.Size}
		}
	default:
		return nil, out, state.ErrInvalid
	}
	if err != nil {
		return nil, out, err
	}
	return privateReadReply(ctx, s, p.TokenID, out)
}
