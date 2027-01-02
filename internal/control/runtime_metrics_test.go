package control

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestRuntimeRatesBoundaries(t *testing.T) {
	var h metricHistory
	start := time.Now()
	sample := func(seconds int, epoch time.Time, value int64) map[string]float64 {
		return h.rates("a", metricPoint{start.Add(time.Duration(seconds) * time.Second), epoch, map[string]int64{"v": value}})
	}
	if sample(0, start, 10) != nil || sample(0, start, 20) != nil || sample(2, start, 18)["v"] != 4 {
		t.Fatal("bad sample cadence")
	}
	if _, ok := sample(4, start, 1)["v"]; ok {
		t.Fatal("counter reset")
	}
	if sample(6, start.Add(time.Second), 50) != nil || sample(400, start.Add(time.Second), 60) != nil {
		t.Fatal("stale interval or restart")
	}
}

func TestHostRuntimeRedacted(t *testing.T) {
	root := t.TempDir()
	write := func(name, data string) {
		path := filepath.Join(root, name)
		if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(data), 0600); err != nil {
			t.Fatal(err)
		}
	}
	write("proc/meminfo", "MemAvailable: 123 kB\nSwapFree: invalid kB")
	write("proc/loadavg", "0.1 0.2 0.3 1/2 PRIVATE")
	write("proc/pressure/io", "some avg10=1.23 avg60=0.00")
	write("sys/class/watchdog/watchdog0/identity", "Softdog PRIVATE")
	write("sys/class/watchdog/watchdog0/state", "inactive")
	write("sys/class/thermal/thermal_zone0/temp", "45000")
	got := hostRuntime(root, &metricHistory{})
	raw, err := json.Marshal(got)
	if err != nil || strings.Contains(string(raw), "PRIVATE") || !strings.Contains(string(raw), "SOFTWARE") ||
		got["io_some_avg10_percent"] != 1.23 || got["memory_bytes"].(map[string]int64)["MemAvailable"] != 123*1024 ||
		got["cpu_busy_percent"] != nil {
		t.Fatalf("unexpected runtime: %s", raw)
	}
}
