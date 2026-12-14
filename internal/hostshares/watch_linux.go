package hostshares

import (
	"context"
	"fmt"
	"maps"
	"os"
	"slices"
	"strings"
	"time"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

const (
	watchInterval = time.Second
	watchInventoryInterval = 30*time.Second
	watchBatchLimit = 8
	watchBatchBudget = 150*time.Millisecond
)

// Only the fixed input/view mount rows are scheduling signals. Changes in
// unrelated namespaces and mountpoints do not rescan all generation data.
// A fingerprint never authorizes a mount: checkedViews and the pinned
// source/view observations still precede all dispatch.
func watchFingerprints(raw, root string) map[string]string {
	grouped := map[string][]string{}
	for _, line := range strings.Split(raw, "\n") {
		if line == "" { continue }
		f := strings.Fields(line)
		if len(f) < 7 { continue }
		path := mountPathUnescape.Replace(f[4])
		for _, prefix := range []string{root+"/input/", root+"/views/"} {
			rest, ok := strings.CutPrefix(path, prefix)
			if !ok { continue }
			name, _, _ := strings.Cut(rest, "/")
			if _, err := newView(root,name); err == nil {
				grouped[name] = append(grouped[name],line)
			}
			break
		}
	}
	out := make(map[string]string,len(grouped))
	for name, rows := range grouped {
		slices.Sort(rows)
		out[name] = strings.Join(rows,"\n")
	}
	return out
}

type watchedGeneration struct {
	known map[string]identity
	stamp string
	pending bool
	lastError string
}

type viewWatch struct {
	generations map[string]*watchedGeneration
	observed map[string]string
	nextInventory time.Time
	retryInventory bool
	cursor string
}

func newViewWatch() *viewWatch {
	return &viewWatch{generations: map[string]*watchedGeneration{}}
}

func (w *viewWatch) needsWork(stamps map[string]string, now time.Time) bool {
	if w.retryInventory || !maps.Equal(w.observed,stamps) || !now.Before(w.nextInventory) {
		return true
	}
	for _, g := range w.generations {
		if g.pending { return true }
	}
	return false
}

// Each pass reauthorizes the full registered inventory. A global authority
// failure dispatches nothing; a local reconcile failure only defers its own
// generation. The rotating cursor bounds work and prevents a failing first
// generation from starving later ones.
func (w *viewWatch) step(ctx context.Context, stamps map[string]string, now time.Time,
	inventory func() ([]string,error), reconcile func(string,map[string]identity) error,
	report func(string,error)) error {
	if !w.needsWork(stamps,now) { return nil }
	names,err := inventory()
	if err != nil {
		w.retryInventory = true
		return err
	}
	w.retryInventory = false
	w.observed = stamps
	if !now.Before(w.nextInventory) { w.nextInventory = now.Add(watchInventoryInterval) }
	registered := make(map[string]bool,len(names))
	for _, name := range names { registered[name]=true }
	for name := range w.generations {
		if !registered[name] { delete(w.generations,name) }
	}
	dirty := []string{}
	for _, name := range names {
		g := w.generations[name]
		if g == nil {
			g = &watchedGeneration{known:map[string]identity{},pending:true}
			w.generations[name] = g
		}
		if g.stamp != stamps[name] { g.pending = true }
		if g.pending { dirty = append(dirty,name) }
	}
	if len(dirty)==0 { return nil }
	slices.Sort(dirty)
	start,_ := slices.BinarySearch(dirty,w.cursor)
	if start < len(dirty) && dirty[start] == w.cursor { start++ }
	began := time.Now()
	for i:=0; i<len(dirty) && i<watchBatchLimit; i++ {
		if err := ctx.Err(); err != nil { return err }
		if i>0 && time.Since(began)>=watchBatchBudget { break }
		name := dirty[(start+i)%len(dirty)]
		g := w.generations[name]
		w.cursor = name
		err := reconcile(name,g.known)
		if err != nil {
			if g.lastError != err.Error() && report != nil { report(name,err) }
			g.lastError = err.Error()
			continue
		}
		g.stamp = stamps[name]
		g.pending = false
		g.lastError = ""
	}
	return nil
}

// WatchViews uses a single bounded polling loop in the existing Root
// lifecycle service. enter is the service's nonblocking coordination gate:
// nil release means defer to a lifecycle request; an error refuses effects.
// In-memory mount identities are intentionally not persisted in P4.2.
func WatchViews(ctx context.Context, authorize func([]string) error, enter func() (func(),error)) {
	ticker := time.NewTicker(watchInterval)
	defer ticker.Stop()
	w := newViewWatch()
	lastError := ""
	for {
		if ctx.Err()!=nil { return }
		raw,err := mountSnapshot()
		if err==nil {
			stamps := watchFingerprints(raw,hostlayout.V2SharesDir)
			now := time.Now()
			if w.needsWork(stamps,now) {
				if enter == nil {
					err = fmt.Errorf("SHARES_WATCH_COORDINATION_REQUIRED")
				} else {
					release,e := enter()
					err = e
					if err==nil && release!=nil {
						func(){
							defer release()
							err = w.step(ctx,stamps,now,
								func()([]string,error){return checkedViews(hostlayout.V2SharesDir,authorize)},
								func(name string,known map[string]identity) error {
									v,e:=ForBox(name)
									if e!=nil {return e}
									return v.reconcileChildren(known)
								},
								func(name string,e error){fmt.Fprintln(os.Stderr,"SHARES_CHILD_SYNC_DEFERRED:",name,e)})
						}()
					}
				}
			}
		}
		if err!=nil && ctx.Err()==nil {
			if err.Error()!=lastError {fmt.Fprintln(os.Stderr,"SHARES_WATCH_DEFERRED:",err)}
			lastError=err.Error()
		} else {lastError=""}
		select {
		case <-ctx.Done(): return
		case <-ticker.C:
		}
	}
}
