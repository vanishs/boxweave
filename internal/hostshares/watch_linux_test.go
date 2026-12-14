package hostshares

import (
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"testing"
	"time"

	"golang.org/x/sys/unix"
)

const watchOtherUUID = "13236547-9abc-4def-8234-0123456789ab"

func TestWatchIncrementalAndIndependentRetry(t *testing.T) {
	root := "/test/shares"
	row := func(id int, p string) string {
		return fmt.Sprintf("%d 1 0:1 / %s ro,nosuid,nodev shared:1 - tmpfs none rw\n", id, p)
	}
	base := row(1, root+"/views/"+testUUID) + row(2, root+"/views/"+watchOtherUUID)
	other := row(3, "/unrelated")
	a := row(4, root+"/input/"+testUUID+"/child")
	b := row(5, root+"/input/"+watchOtherUUID+"/child")
	w := newViewWatch()
	now := time.Now()
	calls := []string{}
	reads := 0
	blocked := false
	badA := false
	inventory := func() ([]string, error) {
		reads++
		if blocked {
			return nil, errors.New("authority")
		}
		return []string{testUUID, watchOtherUUID}, nil
	}
	reconcile := func(name string, known map[string]identity) error {
		calls = append(calls, name)
		if name == testUUID && badA {
			return errors.New("local fault")
		}
		return nil
	}
	step := func(raw string) error {
		calls = nil
		now = now.Add(time.Second)
		return w.step(context.Background(), watchFingerprints(raw, root), now, inventory, reconcile, nil)
	}
	if err := step(base); err != nil || len(calls) != 2 {
		t.Fatal(calls, err)
	}
	firstReads := reads
	if err := step(base + other); err != nil || len(calls) != 0 || reads != firstReads {
		t.Fatal("unrelated mount caused work", calls, reads, err)
	}
	if err := step(base + other + b); err != nil || !slices.Equal(calls, []string{watchOtherUUID}) {
		t.Fatal("not incremental", calls, err)
	}
	badA = true
	if err := step(base + a + b); err != nil || !slices.Equal(calls, []string{testUUID}) {
		t.Fatal(calls, err)
	}
	if err := step(base + a + b + row(6, root+"/input/"+watchOtherUUID+"/next")); err != nil || len(calls) != 2 || !slices.Contains(calls, watchOtherUUID) {
		t.Fatal("healthy generation starved", calls, err)
	}
	badA = false
	blocked = true
	if err := step(base + a + b); err == nil || len(calls) != 0 {
		t.Fatal("authority failure dispatched", calls, err)
	}
	blocked = false
	if err := step(base + a + b); err != nil || len(calls) != 2 {
		t.Fatal("retry did not recover", calls, err)
	}
	if err := step(base + a + b); err != nil || len(calls) != 0 {
		t.Fatal("healthy rescheduled", calls, err)
	}
	now = now.Add(watchInventoryInterval)
	before := reads
	if err := step(base + a + b); err != nil || len(calls) != 0 || reads != before+1 {
		t.Fatal("periodic lineage audit missing", calls, err)
	}
}

func TestWatchBoundedFairBatches(t *testing.T) {
	w := newViewWatch()
	names := []string{}
	stamps := map[string]string{}
	for i := 0; i < 25; i++ {
		name := fmt.Sprintf("00000000-0000-4000-8000-%012d", i)
		names = append(names, name)
		stamps[name] = "mount"
	}
	seen := map[string]bool{}
	now := time.Now()
	for i := 0; i < 100 && len(seen) < len(names); i++ {
		n := 0
		err := w.step(context.Background(), stamps, now.Add(time.Duration(i)*time.Second),
			func() ([]string, error) { return names, nil },
			func(name string, _ map[string]identity) error {
				n++
				seen[name] = true
				if name == names[0] {
					return errors.New("persistent failure")
				}
				return nil
			}, nil)
		if err != nil || n > watchBatchLimit {
			t.Fatal(n, err)
		}
	}
	if len(seen) != len(names) {
		t.Fatalf("starvation: %d/%d", len(seen), len(names))
	}
	if !w.generations[names[0]].pending {
		t.Fatal("persistent fault lost")
	}
}

// Real Linux mount reconciliation for two different generation views.
// A stacked input in A is refused without preventing B from updating.
// All mounts are synthetic and no installed controller is changed.
func TestWatchNativeGenerationIsolation(t *testing.T) {
	if os.Getenv("BW_TEST_RECURSIVE_MOUNTS") != "1" {
		t.Skip("disposable native mount fixture required")
	}
	root := t.TempDir()
	shares := filepath.Join(root, "shares")
	names := []string{testUUID, watchOtherUUID}
	slices.Sort(names)
	views := map[string]View{}
	w := newViewWatch()
	type sourceMount struct {
		path  string
		count int
	}
	active := map[string]*sourceMount{}
	defer func() {
		for _, m := range active {
			for m.count > 0 {
				if e := unix.Unmount(m.path, 0); e != nil {
					t.Error("cleanup input", e)
					break
				}
				m.count--
			}
		}
		for name, v := range views {
			if g := w.generations[name]; g != nil {
				if e := v.reconcileChildren(g.known); e != nil {
					t.Error("cleanup children", e)
				}
			}
			if e := v.Withdraw(); e != nil {
				t.Error("cleanup view", e)
			}
		}
	}()
	for i, name := range names {
		v, e := newView(shares, name)
		if e != nil {
			t.Fatal(e)
		}
		if e = v.Prepare(); e != nil {
			t.Fatal(e)
		}
		if e = v.Publish(); e != nil {
			t.Fatal(e)
		}
		views[name] = v
		target := filepath.Join(v.Input(), "child")
		source := filepath.Join(root, fmt.Sprintf("source-%d", i))
		for _, p := range []string{target, source} {
			if e = os.Mkdir(p, 0755); e != nil {
				t.Fatal(e)
			}
		}
		if e = os.WriteFile(filepath.Join(source, "marker"), []byte(name), 0644); e != nil {
			t.Fatal(e)
		}
		m := &sourceMount{path: target}
		active[name] = m
		if e = unix.Mount(source, target, "", unix.MS_BIND, ""); e != nil {
			t.Fatal(e)
		}
		m.count++
		if name == names[0] {
			if e = unix.Mount(source, target, "", unix.MS_BIND, ""); e != nil {
				t.Fatal(e)
			}
			m.count++
		}
	}
	now := time.Now()
	step := func() {
		t.Helper()
		raw, e := mountSnapshot()
		if e != nil {
			t.Fatal(e)
		}
		now = now.Add(time.Second)
		e = w.step(context.Background(), watchFingerprints(raw, shares), now,
			func() ([]string, error) {
				return checkedViews(shares, func(actual []string) error {
					if !slices.Equal(names, actual) {
						return errors.New("fixture inventory changed")
					}
					return nil
				})
			},
			func(name string, known map[string]identity) error { return views[name].reconcileChildren(known) }, nil)
		if e != nil {
			t.Fatal(e)
		}
	}
	step()
	if !w.generations[names[0]].pending {
		t.Fatal("stacked input not refused")
	}
	healthy := filepath.Join(views[names[1]].Published(), "child", "marker")
	if raw, e := os.ReadFile(healthy); e != nil || string(raw) != names[1] {
		t.Fatal("healthy generation missing", string(raw), e)
	}
	if _, e := os.Stat(filepath.Join(views[names[0]].Published(), "child", "marker")); !errors.Is(e, os.ErrNotExist) {
		t.Fatal("faulted generation published", e)
	}
	m := active[names[0]]
	if e := unix.Unmount(m.path, 0); e != nil {
		t.Fatal(e)
	}
	m.count--
	step()
	for _, name := range names {
		p := filepath.Join(views[name].Published(), "child", "marker")
		if raw, e := os.ReadFile(p); e != nil || string(raw) != name {
			t.Fatal("wrong generation", name, string(raw), e)
		}
		if e := os.WriteFile(p, []byte("denied"), 0644); !errors.Is(e, unix.EROFS) {
			t.Fatal("not readonly", e)
		}
	}
	t.Log("local stacked mount deferred; healthy generation published independently; retry recovered exact readonly content")
}

func TestWatchBackoffAndChangedTopology(t *testing.T) {
	w := newViewWatch()
	now := time.Now()
	stamps := map[string]string{testUUID: "first"}
	calls, reads := 0, 0
	fail := true
	step := func(at time.Time) {
		t.Helper()
		err := w.step(context.Background(), stamps, at,
			func() ([]string, error) { reads++; return []string{testUUID}, nil },
			func(_ string, _ map[string]identity) error {
				calls++
				if fail {
					return errors.New("persistent fault")
				}
				return nil
			}, nil)
		if err != nil {
			t.Fatal(err)
		}
	}
	step(now)
	step(now.Add(time.Second))
	step(now.Add(2 * time.Second))
	if calls != 2 || reads != 2 {
		t.Fatal("persistent failure rescanned before backoff", calls, reads)
	}
	stamps = map[string]string{testUUID: "changed"}
	fail = false
	step(now.Add(2 * time.Second))
	if calls != 3 || w.generations[testUUID].pending {
		t.Fatal("new topology did not reset retry")
	}
}

func TestWatchCoordinationDefersWithoutDispatch(t *testing.T) {
	w := newViewWatch()
	now := time.Now()
	stamps := map[string]string{testUUID: "mount"}
	entered, reads, calls, released := 0, 0, 0, 0
	mode := "busy"
	enter := func() (func(), error) {
		entered++
		switch mode {
		case "busy":
			return nil, nil
		case "fenced":
			return nil, errors.New("maintenance fence")
		default:
			return func() { released++ }, nil
		}
	}
	inventory := func() ([]string, error) { reads++; return []string{testUUID}, nil }
	reconcile := func(string, map[string]identity) error { calls++; return nil }
	step := func() error {
		return w.coordinatedStep(context.Background(), stamps, now, enter, inventory, reconcile, nil)
	}
	if err := step(); err != nil || reads != 0 || calls != 0 {
		t.Fatal("busy gate dispatched", err)
	}
	mode = "fenced"
	if err := step(); err == nil || reads != 0 || calls != 0 {
		t.Fatal("fenced gate dispatched", err)
	}
	mode = "open"
	if err := step(); err != nil || reads != 1 || calls != 1 || released != 1 {
		t.Fatal("deferred work not recovered", err)
	}
	if err := step(); err != nil || entered != 3 || reads != 1 || calls != 1 {
		t.Fatal("idle watcher acquired gate", err)
	}
}
