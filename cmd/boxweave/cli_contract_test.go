package main

import (
	"errors"
	"flag"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestP3R1CommandContract(t *testing.T) {
	original := os.Args
	t.Cleanup(func() { os.Args = original })
	// Help must not dispatch any retained command or private worker.
	if len(cliCommands) != 55 {
		t.Fatalf("active generic command inventory: %d", len(cliCommands))
	}
	for command := range cliCommands {
		t.Run(command, func(t *testing.T) {
			os.Args = []string{"boxweave", command, "--help"}
			if err := run(); !errors.Is(err, flag.ErrHelp) {
				t.Fatalf("help: %v", err)
			}
		})
	}
	os.Args = []string{"boxweave", "--help"}
	if err := run(); err != nil {
		t.Fatal(err)
	}
	db := filepath.Join(t.TempDir(), "untouched.sqlite")
	cases := []struct {
		args []string
		want string
	}{
		{[]string{"not-a-boxweave-command", "--help"}, "unsupported command"},
		{[]string{"upgrade", "--help"}, "legacy installation mutation unsupported"},
		{[]string{"upgrade-plan", "-approve-local"}, "flag provided but not defined"},
		{[]string{"upgrade-status", "-lan-uplink", "eth0"}, "flag provided but not defined"},
		{[]string{"upgrade-resume", "-lan-uplink", "eth0"}, "flag provided but not defined"},
		{[]string{"upgrade-resume", "-lan-protected", "10.1.0.0/16"}, "flag provided but not defined"},
		{[]string{"shares-status", "-approve-local"}, "flag provided but not defined"},
		{[]string{"shares-status", "-db", db}, "flag provided but not defined"},
		{[]string{"shares-status", "-project", "default"}, "SHARES_LOCAL_ROOT_AND_EXACT_PROJECT_REQUIRED"},
		{[]string{"install-protection-plan", "-approve-local"}, "flag provided but not defined"},
		{[]string{"install-protection-plan", "-protection-review-sha256", strings.Repeat("a", 64)}, "flag provided but not defined"},
		{[]string{"install-protection-apply", "-source-binary", db}, "flag provided but not defined"},
		{[]string{"rollback", "-db", db}, "legacy installation mutation unsupported"},
		{[]string{"install-commit", "-approve-local"}, "legacy installation mutation unsupported"},
		{[]string{"native-prepare-plan", "--help"}, "legacy installation mutation unsupported"},
		{[]string{"native-prepare-apply", "-approve-local", "-native-prepare-sha256", strings.Repeat("a", 64)}, "legacy installation mutation unsupported"},
		{[]string{"native-peer-audit", "--db", db}, "unsupported command"},
		{[]string{"native-peer-purge-plan", "--db", db}, "unsupported command"},
		{[]string{"native-peer-root-unit-stage", "--help"}, "unsupported command"},
		{[]string{"status", "-db", db, "-approve-local"}, "flag provided but not defined"},
		{[]string{"artifact-export-local", "-db", db}, "flag provided but not defined"},
		{[]string{"artifact-export-local", "-project", "user-1001"}, "LOCAL_ARTIFACT_REVIEW_REQUIRED"},
		{[]string{"artifact-export-local", "-approve-export", "-output-dir", db}, "LOCAL_ARTIFACT_REVIEW_REQUIRED"},
		{[]string{"serve", "-db", db, "-scoped-peer-fresh=false"}, "legacy controller mode unsupported"},
		{[]string{"build-info", "-db", db}, "flag provided but not defined"},
		{[]string{"native-scoped-offline-review", "-approve-local"}, "flag provided but not defined"},
		{[]string{"native-scoped-guard-boot", "-project", "user-1001"}, "flag provided but not defined"},
		{[]string{"doctor-native-worker", "--help"}, "private diagnostic worker accepts no user arguments"},
	}
	for _, c := range cases {
		t.Run(strings.Join(c.args, " "), func(t *testing.T) {
			os.Args = append([]string{"boxweave"}, c.args...)
			if err := run(); err == nil || !strings.Contains(err.Error(), c.want) {
				t.Fatalf("want %q, got %v", c.want, err)
			}
		})
	}
	if _, err := os.Stat(db); !os.IsNotExist(err) {
		t.Fatalf("refused command touched source: %v", err)
	}
}

func TestP3R1FlagSetPreservesDefaultsAndBoolean(t *testing.T) {
	all := flag.NewFlagSet("serve", flag.ContinueOnError)
	db := all.String("db", "fixed", "db")
	scoped := all.Bool("scoped-peer-fresh", true, "scoped")
	all.String("project", "", "project")
	all.String("incus-socket", "socket", "socket")
	all.String("listen", "loopback", "listener")
	all.Bool("approve-local", false, "unrelated approval")
	f := commandFlagSet(all, cliCommands["serve"])
	if f.Lookup("approve-local") != nil || f.Lookup("scoped-peer-fresh").DefValue != "true" {
		t.Fatal("wrong scoped flag set")
	}
	if err := f.Parse([]string{"-db", "new", "-scoped-peer-fresh"}); err != nil || *db != "new" || !*scoped {
		t.Fatalf("binding/default failure: %v", err)
	}
	if err := f.Parse([]string{"-scoped-peer-fresh=false"}); err != nil || *scoped {
		t.Fatalf("explicit false lost: %v", err)
	}
}

func TestSchemaDowngradeFlagScope(t *testing.T) {
	for command, spec := range cliCommands {
		all := flag.NewFlagSet(command, flag.ContinueOnError)
		for _, name := range strings.Fields(spec.flags) {
			if name != "allow-schema-downgrade" {
				all.String(name, "", "")
			}
		}
		value := all.Bool("allow-schema-downgrade", false, "reviewed downgrade")
		f := commandFlagSet(all, spec)
		allowed := command == "upgrade-plan" || command == "upgrade-apply"
		if (f.Lookup("allow-schema-downgrade") != nil) != allowed {
			t.Fatalf("%s: wrong downgrade flag scope", command)
		}
		if allowed {
			if err := f.Parse([]string{"-allow-schema-downgrade"}); err != nil || !*value {
				t.Fatalf("%s: downgrade flag not bound: %v", command, err)
			}
		}
	}
}

func TestLANMaintenanceFlagScope(t *testing.T) {
	boolFlags := map[string]bool{
		"allow-schema-downgrade": true, "scoped-peer-fresh": true, "approve-stage": true,
		"approve-local": true, "retirement-cold": true, "approve-export": true, "generate": true,
		"approve-native-bootstrap": true, "approve-native-migrate": true,
		"acknowledge-native-downtime": true, "acknowledge-uncertain-native": true,
	}
	for command, spec := range cliCommands {
		all := flag.NewFlagSet(command, flag.ContinueOnError)
		for _, name := range strings.Fields(spec.flags) {
			if boolFlags[name] {
				all.Bool(name, false, "")
				continue
			}
			all.String(name, "", "")
		}
		if all.Lookup("lan-uplink") == nil {
			all.String("lan-uplink", "", "reviewed LAN exit")
		}
		if all.Lookup("lan-protected") == nil {
			all.String("lan-protected", "", "protected prefixes")
		}
		f := commandFlagSet(all, spec)
		allowed := command == "install-stage" || command == "native-scoped-fresh-plan" ||
			command == "upgrade-plan" || command == "upgrade-apply"
		if (f.Lookup("lan-uplink") != nil) != allowed || (f.Lookup("lan-protected") != nil) != allowed {
			t.Fatalf("%s: wrong LAN flag scope", command)
		}
		if allowed {
			if err := f.Parse([]string{"-lan-uplink", "eth0", "-lan-protected", "10.1.0.0/16"}); err != nil {
				t.Fatalf("%s: LAN flags not bound: %v", command, err)
			}
			if f.Lookup("lan-uplink").Value.String() != "eth0" || f.Lookup("lan-protected").Value.String() != "10.1.0.0/16" {
				t.Fatalf("%s: LAN flag values not bound", command)
			}
		}
	}
}
