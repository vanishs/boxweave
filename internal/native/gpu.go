package native

import (
	"context"
	"errors"
	"fmt"
	"maps"
	"regexp"
	"slices"
	"strings"

	"golang.org/x/sys/unix"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

// The early shared-GPU candidate intentionally supports one exact PCI card
// per Box. A card may be configured in many owned Boxes. This is native
// physical-device access, not an exclusive reservation or render-only grant.
type GPUSelection struct {
	PCI       string `json:"pci" jsonschema:"Exact full PCI address from host_status.gpu_inventory."`
	VendorID  string `json:"vendor_id" jsonschema:"Exact four-digit lowercase PCI vendor ID."`
	ProductID string `json:"product_id" jsonschema:"Exact four-digit lowercase PCI product ID."`
}

type GPUCard struct {
	GPUSelection
	Vendor     string `json:"vendor,omitempty"`
	Product    string `json:"product,omitempty"`
	Driver     string `json:"driver,omitempty"`
	RenderNode bool   `json:"render_node"`
}

type GPUInventory struct {
	State              string         `json:"state"`
	Cards              []GPUCard      `json:"cards"`
	ObservedCardCount  int            `json:"observed_card_count"`
	EligibleCardCount  int            `json:"eligible_card_count"`
	ExcludedCardCounts map[string]int `json:"excluded_card_counts,omitempty"`
}

const gpuDeviceName = "bw-gpu0"
const gpuIntentKey = "user.boxweave.gpu"

var (
	gpuPCI                 = regexp.MustCompile("^[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\\.[0-7]$")
	gpuRenderName          = regexp.MustCompile("^renderD[0-9]{1,10}$")
	gpuPCIID               = regexp.MustCompile("^[0-9a-f]{4}$")
	ErrGPUInvalid          = fmt.Errorf("GPU_INVALID_SELECTION: exact PCI, vendor and product required; at most one GPU in this candidate: %w", ErrNativeUnsupported)
	ErrGPUUnavailable      = fmt.Errorf("GPU_INVENTORY_UNVERIFIED: requested GPU is not uniquely available: %w", ErrNativeUnsupported)
	ErrGPUDeviceMissing    = fmt.Errorf("GPU_RENDER_DEVICE_MISSING: requested render character device is absent in this controller's host namespace: %w", ErrGPUUnavailable)
	ErrGPUDeviceUnverified = fmt.Errorf("GPU_RENDER_DEVICE_UNVERIFIED: requested render character device cannot be verified: %w", ErrGPUUnavailable)
	ErrGPUDenied           = fmt.Errorf("PROJECT_GPU_DENIED: native Project GPU permission is not enabled: %w", ErrNativeUnsupported)
	ErrGPUStopped          = fmt.Errorf("GPU_REQUIRES_STOPPED: stop the Box before changing its GPU: %w", ErrNativeUnsupported)
	ErrGPUDetachRequired   = fmt.Errorf("GPU_DETACH_REQUIRED: detach the managed GPU before snapshot restore or rebuild: %w", ErrNativeUnsupported)
	ErrGPUDrift            = fmt.Errorf("GPU_CONFIG_UNVERIFIED: native GPU configuration is not an exact managed attachment: %w", ErrNativeUnsupported)
)

func (g GPUSelection) valid() bool {
	return gpuPCI.MatchString(g.PCI) && gpuPCIID.MatchString(g.VendorID) && gpuPCIID.MatchString(g.ProductID)
}

func (g GPUSelection) marker() string {
	return g.PCI + "/" + g.VendorID + "/" + g.ProductID
}

func (g GPUSelection) device() map[string]string {
	// Incus physical GPU validation makes pci mutually exclusive with id,
	// vendorid and productid. The complete checked identity is in the marker.
	return map[string]string{"type": "gpu", "gputype": "physical", "pci": g.PCI}
}

func ValidateGPUSelection(v *[]GPUSelection) error {
	if v == nil {
		return nil
	}
	if *v == nil || len(*v) > 1 || len(*v) == 1 && !(*v)[0].valid() {
		return ErrGPUInvalid
	}
	return nil
}

func cardSelection(c api.ResourcesGPUCard) GPUSelection {
	return GPUSelection{PCI: c.PCIAddress, VendorID: c.VendorID, ProductID: c.ProductID}
}

// A resource report can include the parent host's sysfs GPU even when the
// current nested host has no delegated device node. Inspect only the exact,
// validated DRM render path and device number, without opening the device or
// granting permissions. This is an observation, not an ioctl/workload proof.
func renderDeviceReason(d *api.ResourcesGPUCardDRM, stat func(string, *unix.Stat_t) error) string {
	if d == nil || !gpuRenderName.MatchString(d.RenderName) || d.RenderDevice == "" {
		return "DRM_RENDER_UNOBSERVED"
	}
	var st unix.Stat_t
	if err := stat("/dev/dri/"+d.RenderName, &st); err != nil {
		if errors.Is(err, unix.ENOENT) || errors.Is(err, unix.ENOTDIR) {
			return "RENDER_DEVICE_MISSING"
		}
		return "RENDER_DEVICE_UNVERIFIED"
	}
	if st.Mode&unix.S_IFMT != unix.S_IFCHR ||
		fmt.Sprintf("%d:%d", unix.Major(uint64(st.Rdev)), unix.Minor(uint64(st.Rdev))) != d.RenderDevice {
		return "RENDER_DEVICE_UNVERIFIED"
	}
	return ""
}

type gpuRenderProbe func(*api.ResourcesGPUCardDRM) string

func localRenderReason(d *api.ResourcesGPUCardDRM) string {
	return renderDeviceReason(d, unix.Lstat)
}

func gpuPCICounts(cards []api.ResourcesGPUCard) map[string]int {
	counts := make(map[string]int, len(cards))
	for _, c := range cards {
		counts[c.PCIAddress]++
	}
	return counts
}

func gpuCardReason(c api.ResourcesGPUCard, counts map[string]int, probe gpuRenderProbe) string {
	if !cardSelection(c).valid() {
		return "PCI_IDENTITY_INVALID"
	}
	if counts[c.PCIAddress] != 1 {
		return "PCI_AMBIGUOUS"
	}
	if c.Driver == "" {
		return "DRIVER_UNOBSERVED"
	}
	return probe(c.DRM)
}

// Require one exact, unique selection and a locally observed render node.
// Inventory and dispatch share the same predicate; no wildcard fallback.
func matchGPU(cards []api.ResourcesGPUCard, want GPUSelection, probe gpuRenderProbe) error {
	counts := gpuPCICounts(cards)
	for _, c := range cards {
		if c.PCIAddress != want.PCI {
			continue
		}
		if cardSelection(c) != want {
			return ErrGPUUnavailable
		}
		switch gpuCardReason(c, counts, probe) {
		case "":
			return nil
		case "RENDER_DEVICE_MISSING":
			return ErrGPUDeviceMissing
		case "RENDER_DEVICE_UNVERIFIED":
			return ErrGPUDeviceUnverified
		default:
			return ErrGPUUnavailable
		}
	}
	return ErrGPUUnavailable
}

func projectGPUInventory(cards []api.ResourcesGPUCard, probe gpuRenderProbe) GPUInventory {
	out := GPUInventory{State: "OBSERVED", Cards: []GPUCard{}, ObservedCardCount: len(cards), ExcludedCardCounts: map[string]int{}}
	counts := gpuPCICounts(cards)
	for _, card := range cards {
		if reason := gpuCardReason(card, counts, probe); reason != "" {
			out.ExcludedCardCounts[reason]++
			continue
		}
		out.Cards = append(out.Cards, GPUCard{GPUSelection: cardSelection(card), Vendor: card.Vendor, Product: card.Product, Driver: card.Driver, RenderNode: true})
	}
	slices.SortFunc(out.Cards, func(a, b GPUCard) int { return strings.Compare(a.PCI, b.PCI) })
	out.EligibleCardCount = len(out.Cards)
	if len(out.Cards) > 32 {
		out.Cards = out.Cards[:32]
		out.State = "PARTIAL"
	}
	return out
}

func gpuCards(c incus.InstanceServer) ([]api.ResourcesGPUCard, error) {
	r, err := c.GetServerResources()
	if err != nil || r == nil {
		return nil, ErrGPUUnavailable
	}
	return r.GPU.Cards, nil
}

// Only projected GPU metadata crosses MCP; no raw server hardware inventory.
func (r Reader) ReadGPUInventory(ctx context.Context) GPUInventory {
	out := GPUInventory{State: "UNAVAILABLE", Cards: []GPUCard{}}
	c, err := r.confined(ctx)
	if err != nil {
		return out
	}
	p, _, err := c.GetProject(r.Project)
	if err != nil || p == nil || p.Name != r.Project || p.Config["restricted"] != "true" {
		return out
	}
	if p.Config["restricted.devices.gpu"] != "allow" {
		out.State = "PROJECT_DENIED"
		return out
	}
	cards, err := gpuCards(c)
	if err != nil {
		return out
	}
	return projectGPUInventory(cards, localRenderReason)
}

// ReadHostInventory observes GPU and redacted host resources from one
// GetServerResources call. Each projection keeps its own unavailable result.
func (r Reader) ReadHostInventory(ctx context.Context) (GPUInventory, HostResourceSummary) {
	gpu := GPUInventory{State: "UNAVAILABLE", Cards: []GPUCard{}}
	host := HostResourceSummary{State: "UNAVAILABLE"}
	c, err := r.confined(ctx)
	if err != nil {
		return gpu, host
	}
	p, _, err := c.GetProject(r.Project)
	gpuAllowed := err == nil && p != nil && p.Name == r.Project && p.Config["restricted"] == "true" && p.Config["restricted.devices.gpu"] == "allow"
	if err == nil && p != nil && p.Name == r.Project && p.Config["restricted"] == "true" && p.Config["restricted.devices.gpu"] != "allow" {
		gpu.State = "PROJECT_DENIED"
	}
	resources, err := c.GetServerResources()
	if err != nil || resources == nil {
		return gpu, host
	}
	host = projectHostResources(resources)
	if gpuAllowed {
		gpu = projectGPUInventory(resources.GPU.Cards, localRenderReason)
	}
	return gpu, host
}

// A reserved name alone is not ownership evidence. Compare local/effective
// device shapes and the managed config marker, rejecting inherited/foreign
// GPU or marker drift. Host administrators remain trusted.
func observedGPU(inst *api.Instance) ([]GPUSelection, bool) {
	out := []GPUSelection{}
	if inst == nil {
		return out, false
	}
	for name, d := range inst.ExpandedDevices {
		if d["type"] != "gpu" && name != gpuDeviceName {
			continue
		}
		parts := strings.Split(inst.Config[gpuIntentKey], "/")
		if len(parts) != 3 {
			return nil, false
		}
		g := GPUSelection{PCI: parts[0], VendorID: parts[1], ProductID: parts[2]}
		if name != gpuDeviceName || !g.valid() || !maps.Equal(d, g.device()) || !maps.Equal(inst.Devices[name], d) || inst.Config[gpuIntentKey] != g.marker() || inst.ExpandedConfig[gpuIntentKey] != g.marker() {
			return nil, false
		}
		out = append(out, g)
	}
	for name, d := range inst.Devices {
		if (d["type"] == "gpu" || name == gpuDeviceName) && !maps.Equal(d, inst.ExpandedDevices[name]) {
			return nil, false
		}
	}
	if len(out) == 0 && (inst.Config[gpuIntentKey] != "" || inst.ExpandedConfig[gpuIntentKey] != "") {
		return nil, false
	}
	return out, true
}

// CheckGPUFree verifies both local and expanded state, including orphaned
// markers. A new Box must never inherit a source or profile GPU grant.
func CheckGPUFree(inst *api.Instance) error {
	gpus, ok := observedGPU(inst)
	if !ok {
		return ErrGPUDrift
	}
	if len(gpus) != 0 {
		return ErrGPUDetachRequired
	}
	return nil
}

func verifyGPUAvailability(c incus.InstanceServer, project string, want GPUSelection) error {
	p, _, err := c.GetProject(project)
	if err != nil || p == nil || p.Name != project || p.Config["restricted"] != "true" {
		return ErrGPUUnavailable
	}
	if p.Config["restricted.devices.gpu"] != "allow" {
		return ErrGPUDenied
	}
	cards, err := gpuCards(c)
	if err != nil {
		return ErrGPUUnavailable
	}
	return matchGPU(cards, want, localRenderReason)
}

// Called after exact owned identity/ETag checks. Never mutate foreign or
// inherited devices. Removing a verified attachment needs no live GPU.
func applyGPUChange(c incus.InstanceServer, project string, inst *api.Instance, w *api.InstancePut, want *[]GPUSelection) error {
	if want == nil {
		return nil
	}
	if err := ValidateGPUSelection(want); err != nil {
		return err
	}
	if inst.Status != "Stopped" || inst.Type != "container" {
		return ErrGPUStopped
	}
	if _, ok := observedGPU(inst); !ok {
		return ErrGPUDrift
	}
	if len(*want) == 1 {
		if err := verifyGPUAvailability(c, project, (*want)[0]); err != nil {
			return err
		}
	}
	devices := api.DevicesMap{}
	for k, d := range w.Devices {
		devices[k] = maps.Clone(d)
	}
	delete(devices, gpuDeviceName)
	delete(w.Config, gpuIntentKey)
	if len(*want) == 1 {
		g := (*want)[0]
		devices[gpuDeviceName] = g.device()
		w.Config[gpuIntentKey] = g.marker()
	}
	w.Devices = devices
	return nil
}

func checkGPUStart(c incus.InstanceServer, project string, inst *api.Instance) error {
	gpus, ok := observedGPU(inst)
	if !ok {
		return ErrGPUDrift
	}
	if len(gpus) == 0 {
		return nil
	}
	if len(gpus) != 1 {
		return errors.New("GPU configuration not verified")
	}
	return verifyGPUAvailability(c, project, gpus[0])
}

func gpuChangesMatch(want *[]GPUSelection, actual BoxState) bool {
	if want == nil {
		return true
	}
	if len(*want) == 0 {
		return actual.GPUConfigState == "NONE" && len(actual.GPUDevices) == 0
	}
	return actual.GPUConfigState == "CONFIGURED" && slices.Equal(*want, actual.GPUDevices)
}

// GPUDenialClass preserves the actionable, bounded pre-dispatch reason in
// the original operation receipt rather than flattening it to a generic denial.
func GPUDenialClass(err error) string {
	for _, v := range []struct {
		err   error
		class string
	}{
		{ErrGPUDeviceMissing, "GPU_RENDER_DEVICE_MISSING"},
		{ErrGPUDeviceUnverified, "GPU_RENDER_DEVICE_UNVERIFIED"},
		{ErrGPUUnavailable, "GPU_INVENTORY_UNVERIFIED"},
		{ErrGPUDenied, "PROJECT_GPU_DENIED"},
		{ErrGPUStopped, "GPU_REQUIRES_STOPPED"},
		{ErrGPUDrift, "GPU_CONFIG_UNVERIFIED"},
		{ErrGPUDetachRequired, "GPU_DETACH_REQUIRED"},
		{ErrGPUInvalid, "GPU_INVALID_SELECTION"},
	} {
		if errors.Is(err, v.err) {
			return v.class
		}
	}
	return ""
}
