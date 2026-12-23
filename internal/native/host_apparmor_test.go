package native

import (
	"errors"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestObserveHostAppArmorClassifiesLabels(t *testing.T) {
	enforce := observeHostAppArmor(func(string) ([]byte, error) {
		return []byte("incus-user-1001_box_</var/lib/incus> (enforce)\n"), nil
	})
	if enforce.Observation != "OBSERVED" || !enforce.Enforced || enforce.Mode != "enforce" || enforce.NamespaceRelative {
		t.Fatalf("enforce observation: %+v", enforce)
	}
	nested := observeHostAppArmor(func(string) ([]byte, error) { return []byte("unconfined\n"), nil })
	if nested.Mode != "unconfined" || nested.Enforced || !nested.NamespaceRelative || nested.Note == "" {
		t.Fatalf("nested unconfined observation: %+v", nested)
	}
	missing := observeHostAppArmor(func(string) ([]byte, error) { return nil, errors.New("missing") })
	if missing.Observation != "UNVERIFIED" || missing.Enforced || missing.Label != "" {
		t.Fatalf("unverified observation: %+v", missing)
	}
}

func TestClassifyStartConfinementFailureRedactsNativeText(t *testing.T) {
	if got := ClassifyStartConfinementFailure("Failed to start: AppArmor transition to unconfined denied and BPF EPERM"); got != "CONFINEMENT" {
		t.Fatalf("combined class %q", got)
	}
	if got := ClassifyStartConfinementFailure("apparmor transition denied"); got != "APPARMOR" {
		t.Fatalf("apparmor class %q", got)
	}
	if got := ClassifyStartConfinementFailure("bpf device program EPERM"); got != "BPF" {
		t.Fatalf("bpf class %q", got)
	}
	if got := ClassifyStartConfinementFailure("private-test-canary"); got != "" {
		t.Fatalf("unrelated error classified: %q", got)
	}
}

func TestObservedAppArmorConfigReportsDefaultAndAllowlisted(t *testing.T) {
	profile, nesting := observedAppArmorConfig(api.ConfigMap{})
	if profile != "unset" || nesting != nil {
		t.Fatalf("default profile %q nesting %v", profile, nesting)
	}
	profile, nesting = observedAppArmorConfig(api.ConfigMap{"raw.lxc": "lxc.apparmor.profile = generated\nlxc.apparmor.allow_nesting = 1"})
	if profile != "generated" || nesting == nil || !*nesting {
		t.Fatalf("generated profile %q nesting %v", profile, nesting)
	}
	profile, nesting = observedAppArmorConfig(api.ConfigMap{"raw.lxc": "lxc.apparmor.profile = unconfined"})
	if profile != "unverified" || nesting != nil {
		t.Fatalf("unapproved raw.lxc leaked: %q %v", profile, nesting)
	}
}
