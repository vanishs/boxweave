package install

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
	"time"
)

const probeSourceDescription = "BoxWeave v1 local MCP controller"
const probeTargetDescription = "BoxWeave v1 scoped MCP controller"

// The only synthetic pair is test-owned. It changes metadata, not any
// privilege, runtime command, writable path, dependency or boot behavior.
func probeUnitPair(t *testing.T) (Plan, []byte, []byte) {
	t.Helper()
	p := Plan{User: "boxweave", StateDir: "/var/lib/boxweave/state", BinaryPath: "/usr/local/bin/boxweave", Project: "user-1001", Socket: "/var/lib/incus/unix.socket.user"}
	source := baselineControllerUnit(p)
	if strings.Count(source, "Description="+probeSourceDescription+"\n") != 1 || source != unit(p) {
		t.Fatal("unexpected probe source")
	}
	target := strings.Replace(source, "Description="+probeSourceDescription+"\n", "Description="+probeTargetDescription+"\n", 1)
	if source == target || strings.Replace(target, "Description="+probeTargetDescription+"\n", "Description="+probeSourceDescription+"\n", 1) != source {
		t.Fatal("non-metadata change")
	}
	return p, []byte(source), []byte(target)
}

func TestEvolutionBaselineUnitEndpoints(t *testing.T) {
	p, a, b := probeUnitPair(t)
	for _, pair := range [][2][]byte{{a, b}, {b, a}} {
		source, target := diagnosticHash(pair[0]), diagnosticHash(pair[1])
		for _, phase := range []string{"DRAINING", "SEALED", "MIGRATING", "ACTIVATING", "STARTING", "COMPLETE", "FOREIGN"} {
			atTarget, err := forwardUnitArtifactEndpoint(phase, source, source, target, true)
			wantSource := phase == "DRAINING" || phase == "SEALED" || phase == "MIGRATING" || phase == "ACTIVATING"
			if atTarget || (err == nil) != wantSource {
				t.Fatalf("source at %s: %v %v", phase, atTarget, err)
			}
			atTarget, err = forwardUnitArtifactEndpoint(phase, target, source, target, false)
			wantTarget := phase == "ACTIVATING" || phase == "STARTING" || phase == "COMPLETE"
			if atTarget != wantTarget || (err == nil) != wantTarget {
				t.Fatalf("target at %s: %v %v", phase, atTarget, err)
			}
		}
		if _, err := forwardUnitArtifactEndpoint("ACTIVATING", source, source, target, false); err == nil {
			t.Fatal("out-of-order binary/unit accepted")
		}
		if _, err := forwardUnitArtifactEndpoint("ACTIVATING", strings.Repeat("f", 64), source, target, true); err == nil {
			t.Fatal("foreign bytes accepted")
		}
		r := ForwardUpgradeReview{Transition: "FORWARD", UnitSHA256: source, DeliveryUnitSHA256: target}
		r.Target.Build.ArtifactHostDelivery = true
		before := forwardReviewDigest(r)
		if deliveryUnitTransitionValid(p, r) {
			t.Fatal("synthetic route admitted by production")
		}
		r.DeliveryUnitSHA256 = strings.Repeat("a", 64)
		if before == forwardReviewDigest(r) {
			t.Fatal("unbound target")
		}
	}
}

func TestEvolutionBaselineUnitRoundTrip(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("real root-owned fragment writer")
	}
	_, a, b := probeUnitPair(t)
	ctx := context.Background()
	dir := t.TempDir()
	path := filepath.Join(dir, "probe.service")
	overlay := filepath.Join(dir, "overlay.conf")
	other := filepath.Join(dir, "other.service")
	write := func(path string, raw []byte) {
		t.Helper()
		if err := os.WriteFile(path, raw, 0644); err != nil {
			t.Fatal(err)
		}
	}
	write(path, a)
	write(overlay, []byte("[Service]\nNoNewPrivileges=yes\n"))
	write(other, []byte("unrelated"))
	read := func(path string) []byte {
		t.Helper()
		v, e := os.ReadFile(path)
		if e != nil {
			t.Fatal(e)
		}
		return v
	}
	overlaySeal := diagnosticHash(read(overlay))
	loaded := append([]byte(nil), a...)
	reloads := 0
	preflight := func() error {
		if diagnosticHash(read(overlay)) != overlaySeal {
			return errors.New("overlay drift")
		}
		return nil
	}
	reload := func() error { reloads++; loaded = read(path); return nil }
	verify := func(target []byte) func() error {
		return func() error {
			if !bytes.Equal(loaded, target) {
				return errors.New("loaded endpoint mismatch")
			}
			return nil
		}
	}
	reconcile := func(src, dst []byte, reload func() error, verify func() error) error {
		return reconcileForwardUnitFragment(ctx, path, src, dst, preflight, reload, verify)
	}
	info := func() os.FileInfo {
		t.Helper()
		s, e := os.Stat(path)
		if e != nil {
			t.Fatal(e)
		}
		return s
	}
	prior := info()
	write(overlay, []byte("[Service]\nNoNewPrivileges=no\n"))
	if err := reconcile(a, b, reload, verify(b)); err == nil || reloads != 0 || !os.SameFile(prior, info()) || !bytes.Equal(read(path), a) {
		t.Fatal("overlay drift allowed effect")
	}
	write(overlay, []byte("[Service]\nNoNewPrivileges=yes\n"))
	if err := os.Chmod(path, 0600); err != nil {
		t.Fatal(err)
	}
	if err := reconcile(a, b, reload, verify(b)); err == nil || reloads != 0 || !bytes.Equal(read(path), a) {
		t.Fatal("mode drift allowed effect")
	}
	if err := os.Chmod(path, 0644); err != nil {
		t.Fatal(err)
	}
	write(path, []byte("foreign"))
	if err := reconcile(a, b, reload, verify(b)); err == nil || reloads != 0 || string(read(path)) != "foreign" {
		t.Fatal("foreign unit changed")
	}
	write(path, a)
	// Simulate interruption after the atomic write, before reload.
	if err := reconcile(a, b, func() error { return errors.New("lost reload acknowledgement") }, verify(b)); err == nil || !bytes.Equal(read(path), b) || !bytes.Equal(loaded, a) {
		t.Fatal("unexpected interrupted endpoint")
	}
	bInfo := info()
	if err := reconcile(a, b, reload, verify(b)); err != nil || !os.SameFile(bInfo, info()) || reloads != 1 {
		t.Fatalf("resume replayed fragment: %v", err)
	}
	newWork := filepath.Join(dir, "B-created")
	write(newWork, []byte("new work"))
	// Independently observed loaded-manager state must match before success.
	if err := reconcile(b, a, func() error { return nil }, verify(a)); err == nil || !bytes.Equal(read(path), a) || !bytes.Equal(loaded, b) {
		t.Fatal("stale manager observation accepted")
	}
	aInfo := info()
	if err := reconcile(b, a, reload, verify(a)); err != nil || !os.SameFile(aInfo, info()) || reloads != 2 {
		t.Fatalf("reverse resume: %v", err)
	}
	if string(read(other)) != "unrelated" || string(read(newWork)) != "new work" || diagnosticHash(read(overlay)) != overlaySeal {
		t.Fatal("unrelated state changed")
	}
}

// Optional independent, actual systemd manager observation in a disposable
// source-only Box. The probe is never started and no installed BW unit is
// touched. A real installed handoff/reboot belongs to P7.
func TestEvolutionBaselineUnitSystemdProbe(t *testing.T) {
	if os.Getenv("BW_FORWARD_UNIT_SYSTEMD_PROBE") != "1" {
		t.Skip("explicit disposable-systemd fixture required")
	}
	if os.Geteuid() != 0 {
		t.Fatal("root-only disposable fixture")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
	defer cancel()
	if diagnosticSystemd(ctx, serviceName, "LoadState")["LoadState"] != "not-found" {
		t.Fatal("refuse probe on installed controller")
	}
	_, a, b := probeUnitPair(t)
	name := fmt.Sprintf("boxweave-p5-probe-%d.service", os.Getpid())
	path := filepath.Join("/run/systemd/system", name)
	overlayDir := path + ".d"
	overlay := filepath.Join(overlayDir, "zzzz-bw-p5-probe.conf")
	if diagnosticSystemd(ctx, name, "LoadState")["LoadState"] != "not-found" {
		t.Fatal("probe name occupied")
	}
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if e := os.Remove(path); e != nil {
			t.Error(e)
		}
		c, stop := context.WithTimeout(context.Background(), 10*time.Second)
		defer stop()
		if e := forwardSystemctl(c, "daemon-reload"); e != nil {
			t.Error(e)
		}
		if p := diagnosticSystemd(c, name, "LoadState", "ActiveState"); p["LoadState"] != "not-found" || p["ActiveState"] != "inactive" {
			t.Error("probe remains loaded")
		}
	})
	if _, err = f.Write(a); err != nil {
		f.Close()
		t.Fatal(err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
	if err = os.Mkdir(overlayDir, 0755); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if e := os.Remove(overlayDir); e != nil {
			t.Error(e)
		}
	})
	overlayBody := []byte("[Service]\nNoNewPrivileges=yes\n")
	f, err = os.OpenFile(overlay, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if e := os.Remove(overlay); e != nil {
			t.Error(e)
		}
	})
	if _, err = f.Write(overlayBody); err != nil {
		f.Close()
		t.Fatal(err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
	reload := func() error { return forwardSystemctl(ctx, "daemon-reload") }
	if err = reload(); err != nil {
		t.Fatal(err)
	}
	props := []string{"Description", "ActiveState", "MainPID", "User", "ExecStart", "ReadWritePaths", "NoNewPrivileges", "PrivateTmp", "ProtectHome", "ProtectSystem", "Restart", "RestartUSec", "UMask", "CapabilityBoundingSet", "AmbientCapabilities", "After", "Wants", "DropInPaths"}
	observe := func() map[string]string {
		t.Helper()
		v, e := forwardLoadedUnitObservation(ctx, name, path, props...)
		if e != nil {
			t.Fatal(e)
		}
		return v
	}
	original := observe()
	// The owned LXC source lab may have its known service-wide overlay.
	// Never edit it. The probe-local last assignment restores NNP just
	// for this inert fragment, and the normal overlay observer must
	// independently prove all effective assignments and their bytes.
	dropIns := original["DropInPaths"]
	knownLabDropIn := "/run/systemd/system/service.d/zzz-lxc-service.conf"
	if original["Description"] != probeSourceDescription || original["ActiveState"] != "inactive" || original["MainPID"] != "0" || original["NoNewPrivileges"] != "yes" || (dropIns != overlay && dropIns != knownLabDropIn+" "+overlay) {
		t.Fatalf("unexpected initial loaded probe identity: description=%q state=%q pid=%q NNP=%q overlays=%q", original["Description"], original["ActiveState"], original["MainPID"], original["NoNewPrivileges"], original["DropInPaths"])
	}
	check := func(description string) error {
		got, e := forwardLoadedUnitObservation(ctx, name, path, props...)
		if e != nil {
			return e
		}
		want := map[string]string{}
		for k, v := range original {
			want[k] = v
		}
		want["Description"] = description
		if !reflect.DeepEqual(got, want) {
			for k, v := range want {
				if got[k] != v {
					return fmt.Errorf("unexpected effective property: %s", k)
				}
			}
			return errors.New("unexpected effective unit observation")
		}
		return nil
	}
	for _, pair := range []struct {
		src, dst    []byte
		description string
	}{{a, b, probeTargetDescription}, {b, a, probeSourceDescription}} {
		seal, e := forwardEffectiveUnitFragment(ctx, name, path, false, pair.src, false)
		if e != nil || seal == "" {
			t.Fatalf("overlay review: %v", e)
		}
		preflight := func() error {
			raw, e := forwardReadOwnedUnitFragment(path)
			if e != nil {
				return e
			}
			got, e := forwardEffectiveUnitFragment(ctx, name, path, false, pair.src, bytes.Equal(raw, pair.dst))
			if e != nil || got != seal {
				return errors.New("overlay identity changed")
			}
			return nil
		}
		verify := func() error {
			if e := preflight(); e != nil {
				return e
			}
			return check(pair.description)
		}
		// Same semantics, different overlay bytes: pure preflight refusal.
		if e = os.WriteFile(overlay, append(append([]byte(nil), overlayBody...), []byte("# drift\n")...), 0644); e != nil {
			t.Fatal(e)
		}
		if e = reload(); e != nil {
			t.Fatal(e)
		}
		if e = reconcileForwardUnitFragment(ctx, path, pair.src, pair.dst, preflight, reload, verify); e == nil {
			t.Fatal("unreviewed overlay accepted")
		}
		raw, e := forwardReadOwnedUnitFragment(path)
		if e != nil || !bytes.Equal(raw, pair.src) {
			t.Fatal("preflight refusal changed fragment")
		}
		if e = os.WriteFile(overlay, overlayBody, 0644); e != nil {
			t.Fatal(e)
		}
		if e = reload(); e != nil {
			t.Fatal(e)
		}
		// Lose the acknowledgement after a real daemon-reload, then
		// independently observe and resume the already-applied endpoint.
		lostAck := errors.New("probe lost reload acknowledgement")
		if e = reconcileForwardUnitFragment(ctx, path, pair.src, pair.dst, preflight, func() error {
			if e := reload(); e != nil {
				return e
			}
			return lostAck
		}, verify); !errors.Is(e, lostAck) {
			t.Fatalf("expected post-reload interruption: %v", e)
		}
		if e = check(pair.description); e != nil {
			t.Fatal(e)
		}
		info, e := os.Stat(path)
		if e != nil {
			t.Fatal(e)
		}
		if e = reconcileForwardUnitFragment(ctx, path, pair.src, pair.dst, preflight, reload, verify); e != nil {
			t.Fatal(e)
		}
		again, e := os.Stat(path)
		if e != nil || !os.SameFile(info, again) {
			t.Fatal("resume rewrote fragment")
		}
	}
	t.Log("real systemd: exact A -> B -> A loaded properties, overlay refusal and replay-safe reload; probe never started")
}
