package install

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"slices"
	"strings"
	"syscall"
)

// A drop-in is not itself an incompatibility. Prove understood assignments
// preserve the reviewed unit's execution settings. Unknown syntax/directives
// require review; never modify the unit or container policy here.
var forwardUnitScalarDefaults = map[string]string{
	"ProcSubset": "all", "ProtectProc": "default",
	"ProtectControlGroups": "no", "ProtectKernelTunables": "no",
	"NoNewPrivileges": "no", "PrivateNetwork": "no",
}

type forwardUnitAssignment struct {
	section, key, value string
}

func forwardUnitAssignments(raw []byte) ([]forwardUnitAssignment, error) {
	var out []forwardUnitAssignment
	section := ""
	for _, line := range strings.Split(string(raw), "\n") {
		// Do not interpret escapes, continuations or unsupported syntax.
		if strings.ContainsAny(line, "\\\x00") {
			return nil, errors.New("UNIT_SYNTAX_REVIEW_REQUIRED")
		}
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") || strings.HasPrefix(line, ";") {
			continue
		}
		if strings.HasPrefix(line, "[") && strings.HasSuffix(line, "]") {
			section = line[1 : len(line)-1]
			continue
		}
		k, v, ok := strings.Cut(line, "=")
		if !ok || section == "" || strings.TrimSpace(k) == "" {
			return nil, errors.New("UNIT_SYNTAX_REVIEW_REQUIRED")
		}
		out = append(out, forwardUnitAssignment{section, strings.TrimSpace(k), strings.TrimSpace(v)})
	}
	return out, nil
}

func forwardUnitScalar(key, value string) string {
	switch key {
	case "ProtectControlGroups", "ProtectKernelTunables", "NoNewPrivileges", "PrivateNetwork":
		switch value {
		case "true", "yes", "on", "1":
			return "yes"
		case "false", "no", "off", "0":
			return "no"
		}
	}
	return value
}

func forwardOverlayEffect(fragment []byte, overlays [][]byte, effective map[string]string) (bool, error) {
	base, err := forwardUnitAssignments(fragment)
	if err != nil {
		return false, err
	}
	expected := map[string]string{}
	for k, v := range forwardUnitScalarDefaults {
		expected[k] = v
	}
	baseCredentials := false
	baseImportCredentials := false
	for _, a := range base {
		if a.section != "Service" {
			continue
		}
		if _, ok := expected[a.key]; ok {
			expected[a.key] = forwardUnitScalar(a.key, a.value)
		}
		if a.key == "LoadCredential" {
			baseCredentials = a.value != "" || baseCredentials
		}
		if a.key == "ImportCredential" {
			baseImportCredentials = a.value != "" || baseImportCredentials
		}
	}
	changed := map[string]string{}
	credentialReset := false
	importCredentialReset := false
	for _, raw := range overlays {
		assignments, err := forwardUnitAssignments(raw)
		if err != nil {
			return false, err
		}
		for _, a := range assignments {
			if a.section == "Unit" && (a.key == "Description" || a.key == "Documentation") {
				continue // metadata only
			}
			if a.section == "Service" {
				if _, ok := expected[a.key]; ok {
					changed[a.key] = forwardUnitScalar(a.key, a.value)
					continue
				}
				// An empty list reset is harmless only when the reviewed
				// fragment never loads or imports credentials and no overlay
				// adds any. Debian 13 and Ubuntu 26.04 LXC generators emit
				// ImportCredential= beside LoadCredential=.
				if a.key == "LoadCredential" && a.value == "" && !baseCredentials {
					credentialReset = true
					continue
				}
				if a.key == "ImportCredential" && a.value == "" && !baseImportCredentials {
					importCredentialReset = true
					continue
				}
			}
			return false, errors.New("UNIT_DIRECTIVE_REVIEW_REQUIRED")
		}
	}
	// Fixed order yields stable, non-sensitive diagnostics.
	for _, key := range []string{"NoNewPrivileges", "PrivateNetwork", "ProtectControlGroups", "ProtectKernelTunables", "ProtectProc", "ProcSubset"} {
		v, ok := changed[key]
		if !ok {
			continue
		}
		if v != expected[key] || effective[key] != expected[key] {
			return false, fmt.Errorf("UNIT_EFFECT_CHANGED:%s", key)
		}
	}
	return credentialReset || importCredentialReset, nil
}

func systemdUnitDBusPath(name string) string {
	var unit strings.Builder
	for _, c := range []byte(name) {
		if c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' {
			unit.WriteByte(c)
		} else {
			fmt.Fprintf(&unit, "_%02x", c)
		}
	}
	return unit.String()
}

func systemdServiceProperty(ctx context.Context, name, property string) (string, error) {
	cmd := exec.CommandContext(ctx, "/usr/bin/busctl", "--no-pager", "get-property", "org.freedesktop.systemd1", "/org/freedesktop/systemd1/unit/"+systemdUnitDBusPath(name), "org.freedesktop.systemd1.Service", property)
	cmd.Env = []string{"PATH=/usr/bin:/bin", "LANG=C"}
	out, err := cmd.CombinedOutput()
	if err != nil {
		return strings.TrimSpace(string(out)), err
	}
	return strings.TrimSpace(string(out)), nil
}

func systemdPropertyUnknown(msg string) bool {
	return strings.Contains(msg, "Unknown interface") || strings.Contains(msg, "Unknown property")
}

// systemctl show renders this list as [unprintable]. Verify an actual empty
// D-Bus list, without exposing any credential names or values in diagnostics.
func forwardUnitCredentialsEmpty(ctx context.Context, name string) bool {
	value, err := systemdServiceProperty(ctx, name, "LoadCredential")
	if err != nil || value != "a(ss) 0" {
		return false
	}
	// Debian 12 systemd 252 has no ImportCredential property. Later first-wave
	// managers expose it; a present non-empty import list is never accepted.
	imported, err := systemdServiceProperty(ctx, name, "ImportCredential")
	if err != nil {
		return systemdPropertyUnknown(imported)
	}
	return imported == "as 0"
}

// Bind every reviewed overlay byte and ordered path to the original plan.
// Apply and resume independently re-observe the same state.
func forwardEffectiveUnit(ctx context.Context, name, path string) (string, error) {
	return forwardEffectiveUnitReview(ctx, name, path, false)
}

// A prospective review is read-only and adds only the required protection.
// The actual effective configuration must still be checked after writing.
func forwardEffectiveUnitReview(ctx context.Context, name, path string, restoreController bool) (string, error) {
	return forwardEffectiveUnitFragment(ctx, name, path, restoreController, nil, false)
}

// During an exact unit transition the old fragment remains the source
// identity for the reviewed overlays. No overlay change is authorized.
func forwardEffectiveUnitFragment(ctx context.Context, name, path string, restoreController bool, sourceFragment []byte, allowReload bool) (string, error) {
	props := []string{"LoadState", "FragmentPath", "DropInPaths", "NeedDaemonReload", "NoNewPrivileges", "PrivateNetwork", "ProtectControlGroups", "ProtectKernelTunables", "ProtectProc", "ProcSubset"}
	p := diagnosticSystemd(ctx, name, props...)
	paths, ok := p["DropInPaths"]
	if !ok || p["LoadState"] != "loaded" || p["FragmentPath"] != path || (p["NeedDaemonReload"] != "no" && !(allowReload && p["NeedDaemonReload"] == "yes")) {
		return "", errors.New("UNIT_OBSERVATION_UNVERIFIED")
	}
	if name == serviceName {
		present, err := controllerProtectionArtifact()
		if err != nil {
			return "", err
		}
		if present != diagnosticContains(paths, controllerProtectionPath) {
			return "", errors.New("CONTROLLER_PROTECTION_LOAD_UNVERIFIED")
		}
		if restoreController && (present || p["NoNewPrivileges"] != "no" || paths == "") {
			return "", errors.New("CONTROLLER_PROTECTION_REVIEW_NOT_APPLICABLE")
		}
	}
	if paths == "" {
		if name == serviceName && p["NoNewPrivileges"] != "yes" {
			return "", errors.New("UNIT_EFFECT_CHANGED:NoNewPrivileges")
		}
		return "", nil
	}
	fragment, _, err := diagnosticReadFile(path, 0, false, 65536)
	if err != nil {
		return "", errors.New("UNIT_FRAGMENT_UNVERIFIED")
	}
	if sourceFragment != nil {
		fragment = sourceFragment
	}
	files := strings.Fields(paths)
	if len(files) == 0 || len(files) > 32 || strings.Join(files, " ") != paths {
		return "", errors.New("UNIT_OVERLAY_PATHS_UNVERIFIED")
	}
	var overlays [][]byte
	var identities []string
	for _, file := range files {
		if !filepath.IsAbs(file) || filepath.Clean(file) != file || strings.ContainsAny(file, "\\\x00") {
			return "", errors.New("UNIT_OVERLAY_PATHS_UNVERIFIED")
		}
		raw, _, err := diagnosticReadFile(file, 0, false, 65536)
		if err != nil {
			return "", errors.New("UNIT_OVERLAY_UNVERIFIED")
		}
		overlays = append(overlays, raw)
		identities = append(identities, file, diagnosticHash(raw))
	}
	effective := p
	if restoreController {
		if name != serviceName {
			return "", errors.New("CONTROLLER_PROTECTION_REVIEW_NOT_APPLICABLE")
		}
		overlays, effective, err = prospectiveControllerProtection(files, overlays, p)
		if err != nil {
			return "", err
		}
		identities = append(identities, controllerProtectionPath, diagnosticHash([]byte(controllerProtectionBody)))
	}
	reset, err := forwardOverlayEffect(fragment, overlays, effective)
	if err != nil {
		return "", err
	}
	if name == serviceName && effective["NoNewPrivileges"] != "yes" {
		return "", errors.New("UNIT_EFFECT_CHANGED:NoNewPrivileges")
	}
	if reset && !forwardUnitCredentialsEmpty(ctx, name) {
		return "", errors.New("UNIT_CREDENTIALS_UNVERIFIED")
	}
	if !reflect.DeepEqual(p, diagnosticSystemd(ctx, name, props...)) {
		return "", errors.New("UNIT_OBSERVATION_CHANGED")
	}
	return nativePrepareStateDigest("boxweave-forward-unit-overlay-v1", name, path, diagnosticHash(fragment), identities), nil
}

func forwardEffectiveUnits(ctx context.Context, p Plan) (string, []string) {
	return forwardEffectiveUnitsSource(ctx, p, nil, false)
}
func forwardEffectiveUnitsSource(ctx context.Context, p Plan, sourceFragment []byte, allowReload bool) (string, []string) {
	var digests, blockers []string
	for _, u := range []struct{ name, path string }{{serviceName, p.UnitPath}, {scopedGuardUnitName, scopedGuardUnitPath}, {scopedLifecycleUnitName, scopedLifecycleUnitPath}} {
		var digest string
		var err error
		if u.name == serviceName && sourceFragment != nil {
			digest, err = forwardEffectiveUnitFragment(ctx, u.name, u.path, false, sourceFragment, allowReload)
		} else {
			digest, err = forwardEffectiveUnit(ctx, u.name, u.path)
		}
		if err != nil {
			blockers = append(blockers, "UPGRADE_EFFECTIVE_UNIT_REQUIRES_REVIEW:"+u.name+":"+err.Error())
		} else if digest != "" {
			digests = append(digests, digest)
		}
	}
	if len(digests) == 0 {
		return "", blockers
	}
	return nativePrepareStateDigest("boxweave-forward-unit-overlays-v1", digests), blockers
}

// Only reviewed source and target fragments may occur during activation.
// The target may be on disk before daemon-reload; STARTING requires target.
func forwardUnitArtifactEndpoint(phase, observed, source, target string, sourceArtifacts bool) (bool, error) {
	if !forwardReceiptPhaseValid(phase, true) || source == target || !validRetirementReviewSHA(source) || !validRetirementReviewSHA(target) {
		return false, errors.New("UPGRADE_UNIT_DRIFT")
	}
	if observed == target {
		if phase == "ACTIVATING" || phase == "STARTING" || phase == "COMPLETE" {
			return true, nil
		}
	} else if observed == source && sourceArtifacts && phase != "STARTING" && phase != "COMPLETE" {
		return false, nil
	}
	return false, errors.New("UPGRADE_UNIT_DRIFT")
}

func forwardReadOwnedUnitFragment(path string) ([]byte, error) {
	if err := stageTrustedRootDirectory(filepath.Dir(path)); err != nil {
		return nil, err
	}
	raw, st, err := diagnosticReadFile(path, 0, false, 65536)
	if err != nil {
		return nil, errors.New("UPGRADE_UNIT_DRIFT")
	}
	own, ok := st.Sys().(*syscall.Stat_t)
	if !ok || own.Gid != 0 || st.Mode() != os.FileMode(0644) {
		return nil, errors.New("UPGRADE_UNIT_DRIFT")
	}
	return raw, nil
}

// The coordinator selects fixed, code-owned bodies and checks phase/receipt
// before this write. The callbacks retain the actual independent artifact,
// overlay, and loaded-systemd checks. No new caller-facing unit editor.
func reconcileForwardUnitFragment(ctx context.Context, path string, source, target []byte, preflight, reload, verify func() error) error {
	if len(source) == 0 || len(target) == 0 || bytes.Equal(source, target) || ctx.Err() != nil {
		return errors.New("UPGRADE_UNIT_DRIFT")
	}
	if err := preflight(); err != nil {
		return err
	}
	raw, err := forwardReadOwnedUnitFragment(path)
	if err != nil {
		return err
	}
	switch {
	case bytes.Equal(raw, source):
		if err = forwardAtomicWrite(path, target, 0644, 0, 0); err != nil {
			return err
		}
	case bytes.Equal(raw, target):
		// Resume after the original rename, including a lost reload ack.
		// Durably acknowledge the directory entry, never rewrite it.
		if err = forwardSyncParent(path); err != nil {
			return err
		}
	default:
		return errors.New("UPGRADE_UNIT_DRIFT")
	}
	check := func() error {
		current, e := forwardReadOwnedUnitFragment(path)
		if e != nil || !bytes.Equal(current, target) {
			return errors.New("UPGRADE_UNIT_DRIFT")
		}
		return nil
	}
	if err := check(); err != nil {
		return err
	}
	if err := reload(); err != nil {
		return err
	}
	if err := verify(); err != nil {
		return err
	}
	return check()
}

// Compare independent loaded-manager observations; on disk bytes alone
// cannot demonstrate a completed reload or effective unit properties.
func forwardLoadedUnitObservation(ctx context.Context, name, path string, properties ...string) (map[string]string, error) {
	props := append([]string{"LoadState", "FragmentPath", "NeedDaemonReload"}, properties...)
	observe := func() map[string]string {
		m := diagnosticSystemd(ctx, name, props...)
		// systemd exposes these as unordered dependency sets. Preserve
		// every member, but not the manager's unstable iteration order.
		for _, key := range []string{"After", "Wants", "Before", "Requires"} {
			if value, ok := m[key]; ok {
				parts := strings.Fields(value)
				slices.Sort(parts)
				m[key] = strings.Join(parts, " ")
			}
		}
		return m
	}
	observed := observe()
	if observed["LoadState"] != "loaded" || observed["FragmentPath"] != path || observed["NeedDaemonReload"] != "no" {
		return nil, errors.New("UNIT_OBSERVATION_UNVERIFIED")
	}
	for _, prop := range props {
		if _, ok := observed[prop]; !ok {
			return nil, errors.New("UNIT_OBSERVATION_UNVERIFIED")
		}
	}
	again := observe()
	if !reflect.DeepEqual(observed, again) {
		for _, prop := range props {
			if observed[prop] != again[prop] {
				return nil, fmt.Errorf("UNIT_OBSERVATION_CHANGED:%s", prop)
			}
		}
		return nil, errors.New("UNIT_OBSERVATION_CHANGED")
	}
	return observed, nil
}
