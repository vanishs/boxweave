package install

import (
	"os"
	"testing"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

func TestForwardResumeLANOverrideRefused(t *testing.T) {
	for _, tc := range []struct {
		name    string
		command string
		plan    Plan
		wantErr bool
	}{
		{"resume uplink", "upgrade-resume", Plan{LANUplink: "eth0"}, true},
		{"resume protected", "upgrade-resume", Plan{LANProtected: "10.1.0.0/16"}, true},
		{"resume both", "upgrade-resume", Plan{LANUplink: "eth0", LANProtected: "10.1.0.0/16"}, true},
		{"resume clean", "upgrade-resume", Plan{}, false},
		{"apply keeps flags", "upgrade-apply", Plan{LANUplink: "eth0", LANProtected: "10.1.0.0/16"}, false},
		{"plan keeps flags", "upgrade-plan", Plan{LANUplink: "@default"}, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			err := forwardResumeLANOverride(tc.command, tc.plan)
			if tc.wantErr {
				if err == nil || err.Error() != "UPGRADE_RESUME_LAN_OVERRIDE_REFUSED" {
					t.Fatalf("got %v", err)
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
		})
	}
}

func TestForwardResumeLANOverrideLeavesOriginalReceiptUnchanged(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root required to reach the resume override check after forwardFixed")
	}
	plan := Plan{
		User:       "boxweave",
		StateDir:   hostlayout.V2StateDir,
		BinaryPath: "/usr/local/bin/boxweave",
		UnitPath:   "/etc/systemd/system/boxweave.service",
		Socket:     "/var/lib/incus/unix.socket.user",
		Project:    "user-1001",
		LANUplink:  "eth0",
	}
	before, beforeErr := os.ReadFile(forwardFencePath)
	existed := beforeErr == nil
	_, err := ExecuteForwardUpgrade(t.Context(), plan, "upgrade-resume", "", true)
	if err == nil || err.Error() != "UPGRADE_RESUME_LAN_OVERRIDE_REFUSED" {
		if err != nil && (err.Error() == "UPGRADE_ROOT_FIXED_SCOPE_REQUIRED" ||
			err.Error() == "UPGRADE_SERVICE_IDENTITY_UNVERIFIED" ||
			err.Error() == "SCOPED_GUARD_DEGRADED: original policy requires local review") {
			t.Skip(err.Error())
		}
		t.Fatalf("override was not refused: %v", err)
	}
	after, afterErr := os.ReadFile(forwardFencePath)
	if existed {
		if afterErr != nil {
			t.Fatal(afterErr)
		}
		if string(after) != string(before) {
			t.Fatal("resume LAN override changed the original coordinator receipt")
		}
		return
	}
	if afterErr == nil {
		t.Fatal("resume LAN override created a coordinator receipt")
	}
}
