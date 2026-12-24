// Command ledger_measure builds a local SQLite fixture and times ReadNativeNetworkLedger.
// It is a development measurement helper, not a product entrypoint.
package main

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"time"

	_ "github.com/mattn/go-sqlite3"
	"github.com/vanishs/boxweave/internal/peerscope"
	"github.com/vanishs/boxweave/internal/state"
)

type report struct {
	Fixture           string  `json:"fixture"`
	Boxes             int     `json:"boxes"`
	Repeats           int     `json:"repeats"`
	SamplesNS         []int64 `json:"samples_ns"`
	MedianNS          int64   `json:"median_ns"`
	MinNS             int64   `json:"min_ns"`
	MaxNS             int64   `json:"max_ns"`
	MaxAllocBytes     uint64  `json:"max_alloc_bytes"`
	Correct           bool    `json:"correct"`
	OriginalProofAll  bool    `json:"original_proof_all"`
	NameLineageAll    bool    `json:"name_lineage_all"`
	FenceProofAll     bool    `json:"fence_proof_all"`
	LedgerDigest      string  `json:"ledger_digest"`
	OrphanBindings    int     `json:"orphan_bindings"`
	OrphanFences      int     `json:"orphan_fences"`
	Unsettled         int     `json:"unsettled"`
	BuildNS           int64   `json:"build_ns"`
	Error             string  `json:"error,omitempty"`
	CorrectnessDetail string  `json:"correctness_detail,omitempty"`
}

func main() {
	fixture := flag.String("fixture", "proven-create", "proven-create or n4-unproven")
	boxes := flag.Int("boxes", 32, "owned Box count")
	repeats := flag.Int("repeats", 2, "timed reads after fixture build")
	tamper := flag.Bool("check-name-tamper", false, "also require a forged Box name to clear NameLineageOK")
	flag.Parse()
	out := report{Fixture: *fixture, Boxes: *boxes, Repeats: *repeats}
	if err := run(&out, *tamper); err != nil {
		out.Error = err.Error()
		enc := json.NewEncoder(os.Stdout)
		enc.SetIndent("", "  ")
		_ = enc.Encode(out)
		os.Exit(1)
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	if err := enc.Encode(out); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func run(out *report, tamper bool) error {
	if out.Boxes < 1 || out.Boxes > 1024 || out.Repeats < 1 || out.Repeats > 32 {
		return fmt.Errorf("boxes must be 1..1024 and repeats 1..32")
	}
	dir, err := os.MkdirTemp("", "duodiscover-ledger-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	if err := os.Chmod(dir, 0700); err != nil {
		return err
	}
	st, err := state.Open(filepath.Join(dir, "ledger.db"))
	if err != nil {
		return err
	}
	defer st.Close()
	ctx := context.Background()
	buildStart := time.Now()
	switch out.Fixture {
	case "proven-create":
		if err := buildProven(ctx, st, out.Boxes); err != nil {
			return err
		}
	case "n4-unproven":
		return fmt.Errorf("n4-unproven is measured by the existing N4 test, not this helper")
	default:
		return fmt.Errorf("unknown fixture %q", out.Fixture)
	}
	out.BuildNS = time.Since(buildStart).Nanoseconds()
	project := "user-1001"
	check, err := st.ReadNativeNetworkLedger(ctx, project)
	if err != nil {
		return err
	}
	if err := verifyProven(check, out); err != nil {
		out.Correct = false
		out.CorrectnessDetail = err.Error()
		return err
	}
	raw, err := json.Marshal(check)
	if err != nil {
		return err
	}
	sum := sha256.Sum256(raw)
	out.LedgerDigest = hex.EncodeToString(sum[:])
	samples := make([]int64, 0, out.Repeats)
	var maxAlloc uint64
	for i := 0; i < out.Repeats; i++ {
		runtime.GC()
		var start, end runtime.MemStats
		runtime.ReadMemStats(&start)
		begin := time.Now()
		got, err := st.ReadNativeNetworkLedger(ctx, project)
		elapsed := time.Since(begin).Nanoseconds()
		runtime.ReadMemStats(&end)
		if err != nil {
			return err
		}
		if err := verifyProven(got, out); err != nil {
			out.Correct = false
			out.CorrectnessDetail = err.Error()
			return err
		}
		samples = append(samples, elapsed)
		if delta := end.TotalAlloc - start.TotalAlloc; delta > maxAlloc {
			maxAlloc = delta
		}
	}
	sort.Slice(samples, func(i, j int) bool { return samples[i] < samples[j] })
	out.SamplesNS = samples
	out.MinNS = samples[0]
	out.MaxNS = samples[len(samples)-1]
	out.MedianNS = samples[len(samples)/2]
	out.MaxAllocBytes = maxAlloc
	if tamper {
		if err := checkNameTamper(ctx, filepath.Join(dir, "ledger.db"), st); err != nil {
			out.Correct = false
			out.CorrectnessDetail = err.Error()
			return err
		}
	}
	out.Correct = true
	return nil
}

func checkNameTamper(ctx context.Context, path string, st *state.Store) error {
	db, err := sql.Open("sqlite3", path)
	if err != nil {
		return err
	}
	defer db.Close()
	if _, err := db.Exec(`UPDATE owned_boxes SET name='forged-name' WHERE name='dd-box-0000'`); err != nil {
		return err
	}
	ledger, err := st.ReadNativeNetworkLedger(ctx, "user-1001")
	if err != nil {
		return err
	}
	for _, box := range ledger.Boxes {
		if box.Name == "forged-name" && box.NameLineageOK {
			return fmt.Errorf("forged name kept NameLineageOK")
		}
	}
	return nil
}

func buildProven(ctx context.Context, st *state.Store, boxes int) error {
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		return err
	}
	project, bridge := "user-1001", "incusbr-1001"
	for i := 0; i < boxes; i++ {
		name := fmt.Sprintf("dd-box-%04d", i)
		uuid := fmt.Sprintf("11111111-1111-4111-8111-%012d", i+1)
		mac := fmt.Sprintf("02:16:3e:11:%02x:%02x", i/256, i%256)
		ip4 := fmt.Sprintf("10.243.%d.%d", 16+(i+2)/256, (i+2)%256)
		ip6 := fmt.Sprintf("fd43:18::%x", i+2)
		intent := state.ScopedCreateIntent{
			Schema: 2, Project: project, Bridge: bridge, Name: name,
			CPU: 1, MemoryMiB: 1024, DiskGiB: 10, Start: true, Internet: true,
			BootAutostart: true, Options: json.RawMessage("{}"),
		}
		raw, err := json.Marshal(intent)
		if err != nil {
			return err
		}
		key := fmt.Sprintf("duodiscover-create-%04d-key", i)
		rec, err := st.AdmitScoped(ctx, state.Admission{
			Layer: project, ActorID: token.ID, TokenID: token.ID, Key: key,
			RequestID: name, Action: "box_create", ResourceKey: "box:" + name, SafeIntent: raw,
		})
		if err != nil {
			return fmt.Errorf("admit %s: %w", name, err)
		}
		if err := st.Claim(ctx, rec.ID); err != nil {
			return fmt.Errorf("claim %s: %w", name, err)
		}
		pin := state.VerifiedCreateBinding{bridge, peerscope.QuarantineACL, mac, ip4, ip6}
		ok, err := st.StageCreateBinding(ctx, rec.ID, project, name, pin)
		if err != nil || !ok {
			return fmt.Errorf("stage %s: %v %v", name, ok, err)
		}
		if err := st.NativeAck(ctx, rec.ID, "native-"+name); err != nil {
			return fmt.Errorf("ack %s: %w", name, err)
		}
		scoped := pin
		scoped.ACL, err = peerscope.ACLName(project, bridge, uuid)
		if err != nil {
			return err
		}
		if err := st.FinalizeVerifiedScopedCreate(ctx, rec.ID, project, name, uuid, scoped); err != nil {
			return fmt.Errorf("finalize %s: %w", name, err)
		}
	}
	return nil
}

func verifyProven(ledger state.NativeNetworkLedger, out *report) error {
	out.OrphanBindings = ledger.OrphanBindings
	out.OrphanFences = ledger.OrphanFences
	out.Unsettled = ledger.Unsettled
	if len(ledger.Boxes) != out.Boxes {
		return fmt.Errorf("box count %d != %d", len(ledger.Boxes), out.Boxes)
	}
	if ledger.OrphanBindings != 0 || ledger.OrphanFences != 0 || ledger.Unsettled != 0 {
		return fmt.Errorf("orphans or unsettled: %d %d %d", ledger.OrphanBindings, ledger.OrphanFences, ledger.Unsettled)
	}
	proofAll, lineageAll, fenceAll := true, true, true
	for _, box := range ledger.Boxes {
		if !box.OriginalProof || box.OriginalCount != 1 || box.BindingCount != 1 {
			proofAll = false
		}
		if box.FenceCount != 2 || box.FenceIPv4 != 1 || box.FenceIPv6 != 1 {
			fenceAll = false
		}
		if !box.NameLineageOK {
			lineageAll = false
		}
	}
	out.OriginalProofAll = proofAll
	out.NameLineageAll = lineageAll
	out.FenceProofAll = fenceAll
	if !proofAll || !lineageAll || !fenceAll {
		return fmt.Errorf("proven Create oracle failed: proof=%v lineage=%v fences=%v", proofAll, lineageAll, fenceAll)
	}
	return nil
}
