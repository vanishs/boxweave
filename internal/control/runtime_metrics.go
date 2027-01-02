package control

import (
	"maps"
	"slices"
	"sync"
	"time"

	"github.com/lxc/incus/v7/shared/api"
)

// Service-local only. Never retain raw InstanceFull or send PID, addresses,
// host interfaces or a cross-incarnation delta to clients.
type metricHistory struct {
	mu   sync.Mutex
	last map[string]metricPoint
}

type metricPoint struct {
	at, started time.Time
	values      map[string]int64
}

func (h *metricHistory) rates(key string, p metricPoint) map[string]float64 {
	h.mu.Lock()
	defer h.mu.Unlock()
	if h.last == nil {
		h.last = make(map[string]metricPoint)
	}
	old, found := h.last[key]
	elapsed := p.at.Sub(old.at)
	if found && (elapsed <= 0 || (elapsed < time.Second && p.started.Equal(old.started))) {
		return nil
	}
	if !found && len(h.last) >= 256 {
		for k := range h.last {
			delete(h.last, k)
			break
		}
	}
	h.last[key] = p
	if !found || !p.started.Equal(old.started) || elapsed > 5*time.Minute {
		return nil
	}
	rates := map[string]float64{"interval_seconds": elapsed.Seconds()}
	for k, n := range p.values {
		if v, ok := old.values[k]; ok && v >= 0 && n >= v {
			rates[k] = float64(n-v) / elapsed.Seconds()
		}
	}
	return rates
}

func (h *metricHistory) box(id string, full *api.InstanceFull) map[string]any {
	out := boxMetrics(full)
	if full == nil || full.State == nil {
		return out
	}
	st := full.State
	if st.Status != "Running" && st.Status != "Ready" {
		h.mu.Lock()
		delete(h.last, id)
		h.mu.Unlock()
		return out
	}
	values := map[string]int64{"cpu_ns": st.CPU.Usage}
	links := map[string]any{}
	keys := slices.Sorted(maps.Keys(st.Network))
	for _, name := range keys[:min(64, len(keys))] {
		n := st.Network[name]
		links[name] = map[string]any{"state": n.State, "mtu": n.Mtu, "type": n.Type}
		values[name+".rx_bytes"] = int64(n.Counters.BytesReceived)
		values[name+".tx_bytes"] = int64(n.Counters.BytesSent)
		values[name+".rx_packets"] = int64(n.Counters.PacketsReceived)
		values[name+".tx_packets"] = int64(n.Counters.PacketsSent)
	}
	out["interfaces"] = links
	if !st.StartedAt.IsZero() {
		r := h.rates(id, metricPoint{time.Now(), st.StartedAt, values})
		if ns, ok := r["cpu_ns"]; ok {
			r["cpu_cores"] = ns / 1e9
			delete(r, "cpu_ns")
		}
		if len(r) > 1 {
			out["rates_per_second"] = r
		}
	}
	return out
}
