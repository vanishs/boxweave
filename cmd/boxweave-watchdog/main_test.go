package main

import (
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"
)

func TestRecoveryPolicy(t *testing.T) {
	for _, tc := range []struct {
		name            string
		exit            int
		state           string
		restart, change bool
		want            int
	}{
		{"healthy", 0, "SUCCEEDED", true, false, 0},
		{"observe", 1, "SUCCEEDED", false, false, 0},
		{"unavailable", 127, "SUCCEEDED", true, false, 0},
		{"unknown", 1, "UNKNOWN", true, false, 0},
		{"different boot", 1, "SUCCEEDED", true, true, 0},
		{"recover", 1, "SUCCEEDED", true, false, 1},
		{"restored", 1, "SUCCEEDED", true, false, 1},
	} {
		t.Run(tc.name, func(t *testing.T) {
			id := "c9575fd1-956d-4000-babe-2912f3279966"
			var last receipt
			starts, probes := 0, 0
			now := time.Now()
			call := func(name string, a request, dst any) error {
				switch name {
				case "box_get":
					epoch := now.Add(-time.Hour)
					if tc.change && probes > 0 || starts > 0 {
						epoch = epoch.Add(time.Minute)
					}
					raw, _ := json.Marshal(request{"box": request{"box_id": id, "native_state": "Running"}, "sections": request{"metrics": request{"data": request{"started_at": epoch}}}})
					return json.Unmarshal(raw, dst)
				case "box_exec", "box_start":
					action := name
					if name == "box_start" {
						if a["mode"] != "restart" || probes < 3 {
							t.Fatal("unsafe recovery")
						}
						starts++
						action = "box_restart"
					} else {
						probes++
					}
					last = receipt{strings.Repeat("a", 32), action, id, tc.state}
					*dst.(*receipt) = last
				case "operation_get":
					v := dst.(*report)
					v.Operation = last
					v.Diagnostic.Exit = &tc.exit
					if tc.name == "restored" && probes == 4 {
						v.Diagnostic.Exit = new(int)
					}
				default:
					t.Fatal(name)
				}
				return nil
			}
			w := watcher{call, id, []string{"/probe"}, "", func() {}, func() time.Time { return now }}
			if tc.restart {
				w.latch = t.TempDir()
			}
			err := w.check()
			if (tc.exit == 0 || tc.name == "restored") != (err == nil) || starts != tc.want {
				t.Fatal(starts, err)
			}
			if starts > 0 {
				if tc.name != "restored" && !errors.Is(err, unhealthy) {
					t.Fatal(err)
				}
				if w.check() == nil || starts != 1 {
					t.Fatal("latch did not block repeat restart")
				}
			}
		})
	}
}
