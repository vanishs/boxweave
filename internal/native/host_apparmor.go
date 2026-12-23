package native

import (
	"os"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
)

// HostAppArmor is the controller process AppArmor observation for this layer.
// It is not a guest PID 1 label and not proof of per-depth isolation.
type HostAppArmor struct {
	Observation       string `json:"observation"`
	Label             string `json:"label,omitempty"`
	Mode              string `json:"mode,omitempty"`
	Enforced          bool   `json:"enforced"`
	NamespaceRelative bool   `json:"namespace_relative,omitempty"`
	Note              string `json:"note,omitempty"`
}

func ObserveHostAppArmor() HostAppArmor {
	return observeHostAppArmor(os.ReadFile)
}

func observeHostAppArmor(read func(string) ([]byte, error)) HostAppArmor {
	b, err := read("/proc/self/attr/current")
	if err != nil {
		return HostAppArmor{
			Observation: "UNVERIFIED",
			Note:        "This controller could not read its own AppArmor label. Do not guess that AppArmor is enforcing.",
		}
	}
	label := strings.TrimSpace(string(b))
	out := HostAppArmor{Observation: "OBSERVED", Label: label, Enforced: appArmorLabelEnforced(label)}
	switch {
	case out.Enforced:
		out.Mode = "enforce"
	case strings.Contains(label, "(complain)"):
		out.Mode = "complain"
	case label == "unconfined" || strings.HasPrefix(label, "unconfined "):
		out.Mode = "unconfined"
		out.NamespaceRelative = true
		out.Note = "This controller sees unconfined. On a nested host that printout can be namespace-relative and does not prove the Box escaped the outer host confinement."
	default:
		out.Mode = "other"
	}
	return out
}

// ClassifyStartConfinementFailure maps a native start error to a fixed class.
// The raw native string is never returned.
func ClassifyStartConfinementFailure(nativeErr string) string {
	s := strings.ToLower(nativeErr)
	apparmor := strings.Contains(s, "apparmor") && (strings.Contains(s, "unconfined") || strings.Contains(s, "transition") || strings.Contains(s, "denied"))
	bpf := strings.Contains(s, "bpf")
	switch {
	case apparmor && bpf:
		return "CONFINEMENT"
	case apparmor:
		return "APPARMOR"
	case bpf:
		return "BPF"
	default:
		return ""
	}
}

func observedAppArmorConfig(c api.ConfigMap) (string, *bool) {
	raw := strings.TrimSpace(c["raw.lxc"])
	if raw == "" {
		return "unset", nil
	}
	if !approvedRawLXC(raw) {
		return "unverified", nil
	}
	parts := strings.Split(raw, "\n")
	profile := strings.TrimPrefix(parts[0], "lxc.apparmor.profile = ")
	if len(parts) != 2 {
		return profile, nil
	}
	allow := strings.TrimPrefix(parts[1], "lxc.apparmor.allow_nesting = ") == "1"
	return profile, &allow
}
