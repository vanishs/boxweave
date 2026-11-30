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
)

type fileApplyItem struct {
	Mode          string `json:"mode"`
	Path          string `json:"path"`
	ContentBase64 string `json:"content_base64,omitempty"`
}
type fileApplyIntentItem struct {
	Mode   string `json:"mode"`
	Path   string `json:"path"`
	Bytes  int    `json:"bytes"`
	SHA256 string `json:"sha256,omitempty"`
}

func prepareFileBatch(items []fileApplyItem) ([]fileApplyIntentItem, [][]byte, error) {
	if len(items) < 1 || len(items) > 16 {
		return nil, nil, state.ErrInvalid
	}
	intents := make([]fileApplyIntentItem, len(items))
	data := make([][]byte, len(items))
	remaining := native.MaxGuestFileBytes
	for i, item := range items {
		if !validWorkflowPath(item.Path) {
			return nil, nil, state.ErrInvalid
		}
		intents[i] = fileApplyIntentItem{Mode: item.Mode, Path: item.Path}
		switch item.Mode {
		case "mkdir":
			if item.ContentBase64 != "" {
				return nil, nil, state.ErrInvalid
			}
		case "create":
			if len(item.ContentBase64) > base64.StdEncoding.EncodedLen(remaining) {
				return nil, nil, state.ErrInvalid
			}
			b, e := base64.StdEncoding.Strict().DecodeString(item.ContentBase64)
			if e != nil || len(b) > remaining {
				return nil, nil, state.ErrInvalid
			}
			remaining -= len(b)
			sum := sha256.Sum256(b)
			intents[i].Bytes = len(b)
			intents[i].SHA256 = hex.EncodeToString(sum[:])
			data[i] = b
		default:
			return nil, nil, state.ErrInvalid
		}
	}
	return intents, data, nil
}
func (s *Service) applyFileWorkflow(ctx context.Context, req *mcp.CallToolRequest, in fileApplyInput) (*mcp.CallToolResult, state.Receipt, error) {
	items := in.Items
	if in.Mode == "mkdir" {
		items = []fileApplyItem{{Mode: "mkdir", Path: in.Path}}
	}
	intentItems, payloads, e := prepareFileBatch(items)
	if e != nil {
		return nil, state.Receipt{}, e
	}
	intent := struct {
		BoxID string                `json:"box_id"`
		Mode  string                `json:"mode"`
		Items []fileApplyIntentItem `json:"items"`
	}{in.BoxID, in.Mode, intentItems}
	original, duplicate, e := s.replayNative(ctx, req, "box_file_apply", in.IdempotencyKey, in.BoxID, in.WorkRef, in.AgentRef, intent)
	if e != nil {
		return nil, state.Receipt{}, e
	}
	if duplicate {
		return &mcp.CallToolResult{}, original, nil
	}
	box, e := s.readOwned(ctx, req, in.BoxID)
	if e != nil {
		return nil, state.Receipt{}, e
	}
	rec, e := s.admitNative(ctx, req, "box_file_apply", in.IdempotencyKey, box.UUID, box.Incarnation, "box:"+box.Name, in.WorkRef, in.AgentRef, intent)
	if e != nil {
		return nil, state.Receipt{}, e
	}
	effects := make([]func(context.Context) error, len(items))
	for i, item := range items {
		data := payloads[i]
		effects[i] = func(ctx context.Context) error {
			var e error
			if item.Mode == "mkdir" {
				e = s.Native.MkdirGuestFile(ctx, box.Name, box.UUID, item.Path)
			} else {
				e = s.Native.CreateGuestFile(ctx, box.Name, box.UUID, item.Path, data)
			}
			if errors.Is(e, native.ErrGuestFileExists) {
				return state.PreDispatchError{Class: "SFTP_EXCLUSIVE_TARGET_EXISTS"}
			}
			if errors.Is(e, native.ErrGuestFilePreDispatchDenied) {
				return state.PreDispatchError{Class: "SFTP_GUEST_FILE_PREFLIGHT_DENIED"}
			}
			return e
		}
	}
	if in.Mode == "mkdir" {
		e = s.worker().SubmitGuestDirectoryCreate(rec.ID, box, effects[0])
	} else {
		e = s.worker().SubmitGuestFileBatch(rec.ID, box, effects)
	}
	if e != nil {
		return &mcp.CallToolResult{}, rec, errors.Join(e, state.ErrState)
	}
	return &mcp.CallToolResult{}, rec, nil
}
