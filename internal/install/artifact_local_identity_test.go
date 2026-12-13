package install

import (
	"strings"
	"testing"
)

func TestLocalArtifactManifestMatches(t *testing.T) {
	p := Plan{User: "boxweave", StateDir: "/var/lib/boxweave/state", BinaryPath: "/usr/local/bin/boxweave",
		Project: "user-1001", Socket: "/var/lib/incus/unix.socket.user", Version: "candidate"}
	m := Manifest{Schema: manifestSchema, ScopedPeerMode: nativePeerFreshMode, ForwardBaseline: ForwardBaseline, StateSchema: ForwardStateSchema,
		StateDir: p.StateDir, BinaryPath: p.BinaryPath, Project: p.Project, ServiceUser: p.User,
		Socket: p.Socket, Version: p.Version, BuildCommit: "candidate-commit",
		BinarySHA256: strings.Repeat("a", 64), UnitSHA256: strings.Repeat("b", 64)}
	if !localArtifactManifestMatches(p, m, m.BuildCommit) {
		t.Fatal("matching manifest refused")
	}
	for name, change := range map[string]func(*Manifest){
		"project":  func(a *Manifest) { a.Project = "foreign" },
		"uid":      func(a *Manifest) { a.ServiceUser = "other" },
		"binary":   func(a *Manifest) { a.BinaryPath = "/foreign" },
		"state":    func(a *Manifest) { a.StateDir = "/foreign" },
		"commit":   func(a *Manifest) { a.BuildCommit = "other" },
		"lineage":  func(a *Manifest) { a.ForwardBaseline = "other" },
		"pending":  func(a *Manifest) { a.RestartRequired = true },
		"retired":  func(a *Manifest) { a.RetirementACL = "retired" },
		"checksum": func(a *Manifest) { a.BinarySHA256 = "invalid" },
	} {
		t.Run(name, func(t *testing.T) {
			bad := m
			change(&bad)
			if localArtifactManifestMatches(p, bad, m.BuildCommit) {
				t.Fatal("mismatched manifest accepted")
			}
		})
	}
}
