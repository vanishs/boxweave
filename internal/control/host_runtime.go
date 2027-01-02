package control

import (
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// Fixed kernel interfaces only. Do not open /dev/watchdog (even read-only
// access may arm a watchdog), enumerate processes or expose raw labels.
func kernelText(path string) string {
	f, err := os.Open(path)
	if err != nil {
		return ""
	}
	defer f.Close()
	b, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(b) > 65536 {
		return ""
	}
	return strings.TrimSpace(string(b))
}

func hostRuntime(root string, h *metricHistory) map[string]any {
	read := func(name string) string { return kernelText(filepath.Join(root, name)) }
	now := time.Now()
	out := map[string]any{"scope": "CONTROLLER_VISIBLE", "observed_at": now.UTC()}
	values := map[string]int64{}
	cpu := strings.Fields(strings.SplitN(read("proc/stat"), "\n", 2)[0])
	if len(cpu) >= 9 && cpu[0] == "cpu" {
		var total, busy int64
		valid := true
		for i, field := range cpu[1:9] {
			n, err := strconv.ParseInt(field, 10, 64)
			if err != nil || n < 0 {
				valid = false
				break
			}
			total += n
			if i != 3 && i != 4 {
				busy += n
			}
		}
		if valid {
			values["total_ticks"], values["busy_ticks"] = total, busy
		}
	}
	load := strings.Fields(read("proc/loadavg"))
	if len(load) >= 3 {
		for i, k := range []string{"load_1m", "load_5m", "load_15m"} {
			if v, err := strconv.ParseFloat(load[i], 64); err == nil && v >= 0 && v < 1e12 {
				out[k] = v
			}
		}
	}
	mem := map[string]int64{}
	for _, line := range strings.Split(read("proc/meminfo"), "\n") {
		fields := strings.Fields(line)
		if len(fields) != 3 || fields[2] != "kB" {
			continue
		}
		switch fields[0] {
		case "MemAvailable:", "MemTotal:", "SwapTotal:", "SwapFree:":
			if n, err := strconv.ParseInt(fields[1], 10, 54); err == nil && n >= 0 {
				mem[strings.TrimSuffix(fields[0], ":")] = n * 1024
			}
		}
	}
	out["memory_bytes"] = mem
	for _, resource := range []string{"cpu", "memory", "io"} {
		for _, line := range strings.Split(read("proc/pressure/"+resource), "\n") {
			fields := strings.Fields(line)
			if len(fields) >= 2 && (fields[0] == "some" || fields[0] == "full") {
				v, err := strconv.ParseFloat(strings.TrimPrefix(fields[1], "avg10="), 64)
				if err == nil && v >= 0 && v <= 100 {
					out[resource+"_"+fields[0]+"_avg10_percent"] = v
				}
			}
		}
	}
	for _, line := range strings.Split(read("proc/vmstat"), "\n") {
		fields := strings.Fields(line)
		if len(fields) == 2 && (fields[0] == "pgpgin" || fields[0] == "pgpgout") {
			if n, err := strconv.ParseInt(fields[1], 10, 64); err == nil && n >= 0 {
				values[fields[0]+"_kib"] = n
			}
		}
	}
	r := h.rates("host", metricPoint{now, time.Time{}, values})
	if busy, ok := r["busy_ticks"]; ok && r["total_ticks"] > 0 && busy <= r["total_ticks"] {
		out["cpu_busy_percent"] = 100 * busy / r["total_ticks"]
	}
	delete(r, "total_ticks")
	delete(r, "busy_ticks")
	if r != nil {
		out["rates_per_second"] = r
	}
	var temps []int64
	for i := 0; i < 16; i++ {
		t := read("sys/class/thermal/thermal_zone" + strconv.Itoa(i) + "/temp")
		if n, err := strconv.ParseInt(t, 10, 32); err == nil && n >= -50000 && n <= 200000 {
			temps = append(temps, n)
		}
	}
	if len(temps) > 0 {
		out["thermal_millidegrees_c"] = temps
	}
	devices := []map[string]any{}
	for i := 0; i < 8; i++ {
		base := "sys/class/watchdog/watchdog" + strconv.Itoa(i) + "/"
		if _, err := os.Stat(filepath.Join(root, base)); err != nil {
			continue
		}
		device := map[string]any{"index": i, "kind": "UNVERIFIED"}
		identity := strings.ToLower(read(base + "identity"))
		if strings.Contains(identity, "softdog") || strings.Contains(identity, "software watchdog") {
			device["kind"] = "SOFTWARE"
		} else if _, err := os.Stat(filepath.Join(root, base, "device")); err == nil && identity != "" {
			device["kind"] = "DEVICE_BACKED"
		}
		if state := read(base + "state"); state == "active" || state == "inactive" {
			device["state"] = state
		}
		for _, key := range []string{"timeout", "nowayout", "bootstatus"} {
			if v, err := strconv.ParseUint(read(base+key), 10, 32); err == nil {
				device[key] = v
			}
		}
		devices = append(devices, device)
	}
	out["watchdogs"] = devices
	return out
}
