package install

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"testing"
)

func TestForwardLayoutSequenceResume(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned scoped fixture required")
	}
	for cut := 0; cut < forwardLayoutSequenceDone; cut++ {
		t.Run(fmt.Sprint(cut), func(t *testing.T) {
			dir := t.TempDir()
			root := filepath.Join(dir, "state-old")
			p := forwardLayoutSequencePaths{root, filepath.Join(dir, "stage"), filepath.Join(dir, "home-old"), filepath.Join(dir, "delivery-old"), filepath.Join(dir, "scoped-old"), root, filepath.Join(root, "state"), filepath.Join(root, "home"), filepath.Join(root, "delivery"), filepath.Join(root, "scoped")}
			for _, path := range []string{p.oldState, p.oldHome, p.oldDelivery, p.oldScoped} {
				if err := os.Mkdir(path, 0700); err != nil {
					t.Fatal(err)
				}
				if err := os.WriteFile(filepath.Join(path, "sentinel"), []byte(path), 0600); err != nil {
					t.Fatal(err)
				}
			}
			// Real v1 useradd may choose 0750 or 0755, depending on the distro.
			if err := os.Chmod(p.oldHome, []os.FileMode{0700, 0750, 0755}[cut%3]); err != nil {
				t.Fatal(err)
			}
			s, err := captureForwardLayoutSequence(p, 0, 0, 0)
			if err != nil {
				t.Fatal(err)
			}
			prepare := func() error {
				if e := os.Mkdir(p.root, 0755); e != nil && !errors.Is(e, os.ErrExist) {
					return e
				}
				return nil
			}
			cutErr := errors.New("simulated interruption before persisting successor")
			persist := func(next forwardLayoutSequence) error {
				if next.Step == cut+1 {
					return cutErr
				}
				return nil
			}
			if err = advanceForwardLayoutSequence(p, &s, 0, 0, 0, prepare, persist); !errors.Is(err, cutErr) || s.Step != cut {
				t.Fatalf("cut %d: %+v %v", cut, s, err)
			}
			if err = advanceForwardLayoutSequence(p, &s, 0, 0, 0, prepare, func(forwardLayoutSequence) error { return nil }); err != nil {
				t.Fatal(err)
			}
			if st, e := os.Stat(p.home); e != nil || st.Mode().Perm() != 0700 {
				t.Fatalf("HOME mode not tightened: %v", e)
			}
			if s.Step != forwardLayoutSequenceDone {
				t.Fatal(s.Step)
			}
			for _, path := range []string{p.state, p.home, p.delivery, p.scoped} {
				if _, err := os.ReadFile(filepath.Join(path, "sentinel")); err != nil {
					t.Fatal(err)
				}
			}
			if err = os.Rename(p.delivery, filepath.Join(dir, "retained")); err != nil {
				t.Fatal(err)
			}
			if err = os.Mkdir(p.delivery, 0700); err != nil {
				t.Fatal(err)
			}
			if err = advanceForwardLayoutSequence(p, &s, 0, 0, 0, prepare, func(forwardLayoutSequence) error { return nil }); err == nil {
				t.Fatal("accepted replacement")
			}
		})
	}
}
