package native

import (
	"context"

	"github.com/lxc/incus/v7/shared/api"
)

const hostResourceItemLimit = 32

// HostResourceSummary is a redacted observation of this controller's Incus
// host resources. Serials, MACs, UUIDs, WWNs and firmware serials never cross
// MCP. Nested controllers may observe the outer host. GPU inventory stays on
// the existing gpu_inventory field.
type HostResourceSummary struct {
	State     string               `json:"state"`
	CPU       *HostCPUSummary      `json:"cpu,omitempty"`
	Memory    *HostMemorySummary   `json:"memory,omitempty"`
	Storage   []HostStorageSummary `json:"storage,omitempty"`
	Network   []HostNetworkSummary `json:"network,omitempty"`
	Truncated bool                 `json:"truncated,omitempty"`
}

type HostCPUSummary struct {
	Cores        int      `json:"cores,omitempty"`
	SocketMHz    []uint64 `json:"socket_mhz,omitempty"`
	Architecture string   `json:"architecture,omitempty"`
	Total        uint64   `json:"total"`
	Sockets      int      `json:"sockets"`
	Name         string   `json:"name,omitempty"`
	Vendor       string   `json:"vendor,omitempty"`
}

type HostMemorySummary struct {
	Total          uint64 `json:"total"`
	Used           uint64 `json:"used"`
	HugepagesTotal uint64 `json:"hugepages_total"`
	HugepagesUsed  uint64 `json:"hugepages_used"`
	HugepagesSize  uint64 `json:"hugepages_size"`
}

type HostStorageSummary struct {
	ID        string `json:"id"`
	Model     string `json:"model,omitempty"`
	Type      string `json:"type,omitempty"`
	Size      uint64 `json:"size"`
	ReadOnly  bool   `json:"read_only"`
	Removable bool   `json:"removable"`
}

type HostNetworkSummary struct {
	PCIAddress string                   `json:"pci_address,omitempty"`
	Vendor     string                   `json:"vendor,omitempty"`
	Product    string                   `json:"product,omitempty"`
	Driver     string                   `json:"driver,omitempty"`
	Ports      []HostNetworkPortSummary `json:"ports,omitempty"`
}

type HostNetworkPortSummary struct {
	ID           string `json:"id"`
	Protocol     string `json:"protocol,omitempty"`
	LinkDetected bool   `json:"link_detected"`
	LinkSpeed    uint64 `json:"link_speed,omitempty"`
}

func projectHostResources(r *api.Resources) HostResourceSummary {
	out := HostResourceSummary{State: "UNAVAILABLE"}
	if r == nil {
		return out
	}
	out.State = "OBSERVED"
	out.CPU = &HostCPUSummary{
		Architecture: r.CPU.Architecture,
		Total:        r.CPU.Total,
		Sockets:      len(r.CPU.Sockets),
	}
	for i, socket := range r.CPU.Sockets {
		out.CPU.Cores += len(socket.Cores)
		if i < hostResourceItemLimit {
			out.CPU.SocketMHz = append(out.CPU.SocketMHz, socket.Frequency)
		} else {
			out.Truncated = true
		}
	}
	if len(r.CPU.Sockets) > 0 {
		out.CPU.Name = r.CPU.Sockets[0].Name
		out.CPU.Vendor = r.CPU.Sockets[0].Vendor
	}
	out.Memory = &HostMemorySummary{
		Total: r.Memory.Total, Used: r.Memory.Used,
		HugepagesTotal: r.Memory.HugepagesTotal, HugepagesUsed: r.Memory.HugepagesUsed, HugepagesSize: r.Memory.HugepagesSize,
	}
	for i, disk := range r.Storage.Disks {
		if i >= hostResourceItemLimit {
			out.Truncated = true
			break
		}
		out.Storage = append(out.Storage, HostStorageSummary{
			ID: disk.ID, Model: disk.Model, Type: disk.Type, Size: disk.Size, ReadOnly: disk.ReadOnly, Removable: disk.Removable,
		})
	}
	for i, card := range r.Network.Cards {
		if i >= hostResourceItemLimit {
			out.Truncated = true
			break
		}
		item := HostNetworkSummary{PCIAddress: card.PCIAddress, Vendor: card.Vendor, Product: card.Product, Driver: card.Driver}
		for j, port := range card.Ports {
			if j >= hostResourceItemLimit {
				out.Truncated = true
				break
			}
			item.Ports = append(item.Ports, HostNetworkPortSummary{
				ID: port.ID, Protocol: port.Protocol, LinkDetected: port.LinkDetected, LinkSpeed: port.LinkSpeed,
			})
		}
		out.Network = append(out.Network, item)
	}
	return out
}

// ReadHostResources returns only the redacted projection. Failure is an
// unavailable observation, not a readiness gate.
func (r Reader) ReadHostResources(ctx context.Context) HostResourceSummary {
	out := HostResourceSummary{State: "UNAVAILABLE"}
	c, err := r.confined(ctx)
	if err != nil {
		return out
	}
	resources, err := c.GetServerResources()
	if err != nil || resources == nil {
		return out
	}
	return projectHostResources(resources)
}
