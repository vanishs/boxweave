package control

import (
	"context"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

type deviceQuery struct {
	BoxID string `json:"box_id"`
	Name  string `json:"name,omitempty"`
	Key   string `json:"key,omitempty"`
}

type deviceResult struct {
	Devices map[string]map[string]string `json:"devices"`
}

type deviceRequest struct {
	operateBoxInput
	native.DeviceChange
}

func (s *Service) registerDeviceTools(server *mcp.Server) {
	addStrictTool(server, &mcp.Tool{Name: "box_device_get", Description: "List configured Box passthrough devices. Supply name to show one or name and key to get a property. Configuration does not prove hardware availability.", Annotations: readToolAnnotations()}, func(ctx context.Context, req *mcp.CallToolRequest, in deviceQuery) (*mcp.CallToolResult, deviceResult, error) {
		box, e := s.readOwnedLedger(ctx, req, in.BoxID)
		if e != nil {
			return nil, deviceResult{}, e
		}
		b, _, e := s.Native.GetExactBox(ctx, box.Name, box.UUID)
		if e != nil {
			return nil, deviceResult{}, e
		}
		ds := b.DeviceInventory
		if ds == nil {
			return nil, deviceResult{}, native.ErrUnverified
		}
		if in.Name != "" {
			d, ok := ds[in.Name]
			if !ok {
				return nil, deviceResult{}, state.ErrInvalid
			}
			if in.Key != "" {
				v, ok := d[in.Key]
				if !ok {
					return nil, deviceResult{}, state.ErrInvalid
				}
				d = map[string]string{in.Key: v}
			}
			ds = map[string]map[string]string{in.Name: d}
		} else if in.Key != "" {
			return nil, deviceResult{}, state.ErrInvalid
		}
		return &mcp.CallToolResult{}, deviceResult{ds}, nil
	})
	addStrictTool(server, &mcp.Tool{Name: "box_device_apply", Description: "Stopped Box only. action=add with config including type (unix-char, unix-block, unix-hotplug or nic with nictype=physical). For set (config), unset (keys) or remove, pass exact before from box_device_get. Requires host grant. Raw devices expose host data and physical NICs bypass managed networking. Returns a box_update Operation.", Annotations: mutationAnnotations(true)}, func(ctx context.Context, req *mcp.CallToolRequest, in deviceRequest) (*mcp.CallToolResult, state.Receipt, error) {
		if !in.Valid() {
			return nil, state.Receipt{}, inputFieldFailure("action", "Invalid device operation, configuration or before image.")
		}
		return s.updateBox(ctx, req, updateBoxInput{BoxID: in.BoxID, IdempotencyKey: in.IdempotencyKey, WorkRef: in.WorkRef, AgentRef: in.AgentRef}, &in.DeviceChange)
	})
}
