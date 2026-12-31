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
		ds, e := in.selectDevices(b.DeviceInventory)
		if e != nil {
			return nil, deviceResult{}, e
		}
		return &mcp.CallToolResult{}, deviceResult{ds}, nil
	})
	addStrictTool(server, &mcp.Tool{Name: "box_device_apply", Description: "Stopped non-stateful container only. Project grants required except for remove. Use unix-char (omit mode/uid/gid when nested), unix-block, unix-hotplug or nic with nictype=physical. Raw block access can corrupt host storage. Devices expose host data and physical NICs bypass managed networking. Poll the box_update Operation. Success proves configuration only.", Annotations: mutationAnnotations(true)}, func(ctx context.Context, req *mcp.CallToolRequest, in deviceRequest) (*mcp.CallToolResult, state.Receipt, error) {
		return s.updateBox(ctx, req, updateBoxInput{BoxID: in.BoxID, IdempotencyKey: in.IdempotencyKey, WorkRef: in.WorkRef, AgentRef: in.AgentRef}, &in.DeviceChange)
	})
}

func (in deviceQuery) selectDevices(ds map[string]map[string]string) (map[string]map[string]string, error) {

	if ds == nil {
		return nil, native.ErrUnverified
	}
	if in.Name != "" {
		d, ok := ds[in.Name]
		if !ok {
			return nil, inputFieldFailure("name", "No configured device with this name.")
		}
		if in.Key != "" {
			v, ok := d[in.Key]
			if !ok {
				return nil, inputFieldFailure("key", "No such configured property.")
			}
			d = map[string]string{in.Key: v}
		}
		ds = map[string]map[string]string{in.Name: d}
	} else if in.Key != "" {
		return nil, inputFieldFailure("name", "A key requires a device name.")
	}
	return ds, nil
}
