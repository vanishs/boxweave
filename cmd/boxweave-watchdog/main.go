// Command boxweave-watchdog performs one bounded service check through MCP.
// A local timer may schedule it. It never opens an Incus socket or watchdog.
package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

type request map[string]any
type call func(string, request, any) error
type receipt struct {
	ID     string `json:"operation_id"`
	Action string `json:"action"`
	Box    string `json:"box_uuid"`
	State  string `json:"state"`
}
type report struct {
	Operation  receipt `json:"operation"`
	Diagnostic struct {
		Exit *int `json:"guest_exit_code"`
	} `json:"diagnostic"`
}

var uncertain = errors.New("unverified result; inspect original operation")
var unhealthy = errors.New("service unhealthy")
var oid = regexp.MustCompile("^[a-f0-9]{32}$")
var uuid = regexp.MustCompile("^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$")

func key() string {
	var b [16]byte
	rand.Read(b[:])
	return hex.EncodeToString(b[:])
}

type watcher struct {
	call  call
	box   string
	probe []string
	latch string
	pause func()
	now   func() time.Time
}

func (w watcher) epoch(minAge time.Duration) (time.Time, error) {
	var v struct {
		Box struct {
			ID    string `json:"box_id"`
			State string `json:"native_state"`
		}
		Sections map[string]struct {
			Data struct {
				Started time.Time `json:"started_at"`
			}
		}
	}
	err := w.call("box_get", request{"box_id": w.box, "include": []string{"metrics"}}, &v)
	started := v.Sections["metrics"].Data.Started
	if err != nil || v.Box.ID != w.box || v.Box.State != "Running" || started.IsZero() || w.now().Sub(started) < minAge {
		return time.Time{}, errors.New("not eligible: missing, stopped, warming up or unverifiable")
	}
	return started, nil
}

func (w watcher) dispatch(tool, action, k string, args request) (report, error) {
	var r receipt
	args["box_id"] = w.box
	args["idempotency_key"] = k
	if w.call(tool, args, &r) != nil || !oid.MatchString(r.ID) || r.Action != action || r.Box != w.box {
		return report{}, uncertain
	}
	fmt.Println(action, r.ID)
	for i := 0; i < 30; i++ {
		var v report
		if w.call("operation_get", request{"operation_id": r.ID, "wait_ms": 2000}, &v) != nil || v.Operation.ID != r.ID || v.Operation.Action != action || v.Operation.Box != w.box {
			return report{}, uncertain
		}
		switch v.Operation.State {
		case "SUCCEEDED":
			return v, nil
		case "ADMITTED", "DISPATCHING", "VERIFYING", "OBSERVING":
			continue
		default:
			return report{}, uncertain
		}
	}
	return report{}, uncertain
}

// Only an explicit exit 1 is a negative service check. Transport failures,
// timer signals, absent applets and UNKNOWN receipts must never trigger power.
func (w watcher) check() error {
	start, err := w.epoch(2 * time.Minute)
	if err != nil {
		return err
	}
	for i := 0; i < 3; i++ {
		if i > 0 {
			w.pause()
		}
		current, err := w.epoch(2 * time.Minute)
		if err != nil || !current.Equal(start) {
			return uncertain
		}
		r, err := w.dispatch("box_exec", "box_exec", key(), request{"argv": w.probe, "timeout_ms": 5000})
		if err != nil || r.Diagnostic.Exit == nil {
			return uncertain
		}
		switch *r.Diagnostic.Exit {
		case 0:
			return nil
		case 1:
		default:
			return uncertain
		}
	}
	if w.latch == "" {
		return unhealthy
	}
	current, err := w.epoch(2 * time.Minute)
	if err != nil || !current.Equal(start) {
		return uncertain
	}
	// Write ahead of dispatch. An ambiguous response leaves the latch in place.
	k := key()
	path := filepath.Join(w.latch, w.box+".pending")
	file, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return errors.New("recovery held: inspect local latch")
	}
	_, err = fmt.Fprintln(file, k, start.UTC().Format(time.RFC3339Nano))
	if err == nil {
		err = file.Sync()
	}
	closeErr := file.Close()
	if err != nil || closeErr != nil {
		return uncertain
	}
	dir, err := os.Open(w.latch)
	if err != nil {
		return uncertain
	}
	defer dir.Close()
	if dir.Sync() != nil {
		return uncertain
	}
	if _, err = w.dispatch("box_start", "box_restart", k, request{"mode": "restart"}); err != nil {
		return err
	}
	fmt.Println("restart operation succeeded; recovery latch retained")
	w.pause()
	after, err := w.epoch(0)
	if err != nil || !after.After(start) {
		return uncertain
	}
	r, err := w.dispatch("box_exec", "box_exec", key(), request{"argv": w.probe, "timeout_ms": 5000})
	if err != nil || r.Diagnostic.Exit == nil {
		return uncertain
	}
	if *r.Diagnostic.Exit != 0 {
		return unhealthy
	}
	return nil
}

type bearer struct {
	token     string
	transport http.RoundTripper
}

func (b bearer) RoundTrip(r *http.Request) (*http.Response, error) {
	clone := r.Clone(r.Context())
	clone.Header.Set("Authorization", "Bearer "+b.token)
	return b.transport.RoundTrip(clone)
}

func run() error {
	id := flag.String("box", "", "owned Box UUID")
	port := flag.Int("port", 18650, "local MCP port")
	file := flag.String("token-file", "", "private bearer token file")
	latch := flag.String("restart-on-failure", "", "opt in with a persistent private latch directory")
	flag.Parse()
	if !uuid.MatchString(*id) || *port < 1 || *port > 65535 || flag.NArg() == 0 || !filepath.IsAbs(flag.Arg(0)) {
		return errors.New("provide -box UUID -token-file FILE -- /absolute/guest/probe [args]")
	}
	if *latch != "" {
		info, err := os.Lstat(*latch)
		if err != nil || !filepath.IsAbs(*latch) || !info.IsDir() || info.Mode().Perm()&0077 != 0 {
			return errors.New("private absolute latch directory required")
		}
	}
	info, err := os.Lstat(*file)
	if err != nil || !info.Mode().IsRegular() || info.Mode().Perm()&0077 != 0 || info.Size() > 16384 {
		return errors.New("private token file required")
	}
	raw, err := os.ReadFile(*file)
	token := strings.TrimSpace(string(raw))
	if err != nil || token == "" {
		return errors.New("missing token")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Minute)
	defer cancel()
	client := mcp.NewClient(&mcp.Implementation{Name: "boxweave-watchdog", Version: "1"}, nil)
	hc := &http.Client{Transport: bearer{token, &http.Transport{}}, Timeout: 15 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	session, err := client.Connect(ctx, &mcp.StreamableClientTransport{Endpoint: fmt.Sprintf("http://127.0.0.1:%d/mcp", *port), HTTPClient: hc, MaxRetries: -1, DisableStandaloneSSE: true}, nil)
	if err != nil {
		return errors.New("local MCP unavailable")
	}
	defer session.Close()
	invoke := func(name string, args request, dst any) error {
		result, err := session.CallTool(ctx, &mcp.CallToolParams{Name: name, Arguments: args})
		if err != nil || result == nil || result.IsError || result.StructuredContent == nil {
			return uncertain
		}
		data, err := json.Marshal(result.StructuredContent)
		if err != nil {
			return uncertain
		}
		return json.Unmarshal(data, dst)
	}
	return (watcher{invoke, *id, flag.Args(), *latch, func() { time.Sleep(15 * time.Second) }, time.Now}).check()
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Println("probe healthy")
}
