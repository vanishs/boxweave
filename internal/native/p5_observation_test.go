package native

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"math"
	"testing"
)

func TestP5ArchiveLogicalBudget(t *testing.T) {
	for _, tc := range []struct {
		used, size, want int64
		ok               bool
	}{
		{0, 0, 0, true}, {0, backupExpandedLimit, backupExpandedLimit, true},
		{backupExpandedLimit - 1, 1, backupExpandedLimit, true},
		{backupExpandedLimit, 1, 0, false}, {backupExpandedLimit - 1, 2, 0, false},
		{0, math.MaxInt64, 0, false}, {-1, 0, 0, false}, {0, -1, 0, false},
	} {
		got, e := addArchiveLogicalBytes(tc.used, tc.size)
		if got != tc.want || (e == nil) != tc.ok || (!tc.ok && ArchiveDenialClass(e) != "ARCHIVE_LOGICAL_SIZE") {
			t.Fatal(tc, got, e)
		}
	}
}
func TestP5ImageTemporaryCapacityAndSlot(t *testing.T) {
	for _, tc := range []struct {
		blocks          uint64
		size, requested int64
		want            error
	}{
		{16384, 4096, 0, nil}, {16384, 4096, 1, ErrImageStageSpaceLow},
		{16383, 4096, 0, ErrImageStageSpaceLow}, {16385, 4096, 4096, nil},
		{math.MaxUint64, 4096, 0, ErrImageStageSpaceUnverified},
		{1, 0, 0, ErrImageStageSpaceUnverified}, {16384, 4096, -1, ErrImageStageSpaceUnverified},
	} {
		if e := imageStageSpaceFits(tc.blocks, tc.size, tc.requested); !errors.Is(e, tc.want) {
			t.Fatal(tc, e)
		}
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if release, e := acquireImageSlot(ctx); !errors.Is(e, context.Canceled) || release != nil {
		t.Fatal("cancelled acquisition", e)
	}
	release, e := acquireImageSlot(context.Background())
	if e != nil {
		t.Fatal(e)
	}
	defer release()
	f, e := anonymousImageFile()
	if e != nil {
		t.Fatal(e)
	}
	defer f.Close()
	var total int64
	stage := promotionStage{ctx: context.Background(), f: f, total: &total}
	if n, e := stage.Write([]byte("test")); e != nil || n != 4 || total != 4 || stage.n != 4 {
		t.Fatal(n, e, total)
	}
	if _, e = f.Seek(0, io.SeekStart); e != nil {
		t.Fatal(e)
	}
	data, e := io.ReadAll(f)
	if e != nil || string(data) != "test" {
		t.Fatal(data, e)
	}
	// Combined cap check uses arithmetic, not a multi-GiB write.
	total = promotionMaxBytes
	if n, e := stage.Write([]byte{1}); n != 0 || !errors.Is(e, ErrNativeUnsupported) {
		t.Fatal(n, e)
	}
	total = -1
	if n, e := stage.Write([]byte{1}); n != 0 || !errors.Is(e, ErrNativeUnsupported) {
		t.Fatal(n, e)
	}
	if e = f.Close(); e != nil {
		t.Fatal(e)
	}
	if e = imageStageSpace(f, 1); !errors.Is(e, ErrImageStageSpaceUnverified) {
		t.Fatal(e)
	}
}

type p5CancelRead struct {
	cancel context.CancelFunc
	calls  int
}

func (r *p5CancelRead) Read(b []byte) (int, error) {
	r.calls++
	clear(b)
	r.cancel()
	return len(b), nil
}
func TestP5DigestAndLogCancelNoPartialEvidence(t *testing.T) {
	for _, mode := range []string{"digest", "log_skip", "log_page"} {
		ctx, cancel := context.WithCancel(context.Background())
		r := &p5CancelRead{cancel: cancel}
		switch mode {
		case "digest":
			out, e := digestGuestPrefixContext(ctx, r, 1<<20, 1<<20)
			if !errors.Is(e, context.Canceled) || out.SHA256 != "" || out.CoveredBytes != 0 || out.Complete {
				t.Fatal(mode, out, e)
			}
		case "log_skip":
			out, eof, e := readLogBytes(ctx, r, 1<<20, 16)
			if !errors.Is(e, context.Canceled) || len(out) != 0 || eof {
				t.Fatal(mode, out, eof, e)
			}
		case "log_page":
			out, eof, e := readLogBytes(ctx, r, 0, 16)
			if !errors.Is(e, context.Canceled) || len(out) != 0 || eof {
				t.Fatal(mode, out, eof, e)
			}
		}
		cancel()
		if r.calls != 1 {
			t.Fatal(mode, r.calls)
		}
	}
	data := []byte("abcdef")
	out, e := digestGuestPrefixContext(context.Background(), bytes.NewReader(data), 6, 3)
	h := sha256.Sum256(data[:3])
	if e != nil || out.Complete || out.CoveredBytes != 3 || out.SHA256 != hex.EncodeToString(h[:]) {
		t.Fatal(out, e)
	}
}
func TestP5GuestPageContinuationBoundaries(t *testing.T) {
	for _, tc := range []struct {
		size, off int64
		length, n int
		ok        bool
	}{
		{10, 0, 8, 8, true}, {10, 0, 8, 0, false}, {10, 8, 8, 2, true},
		{10, 8, 8, 1, false}, {10, 11, 8, 0, true}, {10, 11, 8, 1, false},
		{MaxGuestFileOffset + 65536, MaxGuestFileOffset, 8, 8, true},
		{MaxGuestFileOffset + 65536, MaxGuestFileOffset + 1, 8, 8, false},
	} {
		if validGuestReadCount(tc.size, tc.off, tc.length, tc.n) != tc.ok {
			t.Fatal(tc)
		}
	}
	for _, tc := range []struct {
		page   GuestFilePage
		next   int64
		reason string
	}{
		{GuestFilePage{Offset: 0, Data: make([]byte, 8)}, 8, "paged_read"},
		{GuestFilePage{Offset: MaxGuestFileOffset - 8, Data: make([]byte, 8)}, MaxGuestFileOffset, "paged_read"},
		{GuestFilePage{Offset: MaxGuestFileOffset, Data: make([]byte, 8)}, -1, "offset_limit"},
		{GuestFilePage{Offset: 8, Data: make([]byte, 2), Ended: true}, -1, ""},
	} {
		next, reason := tc.page.Continuation()
		if reason != tc.reason || (next == nil) != (tc.next == -1) || (next != nil && *next != tc.next) {
			t.Fatal(tc, next, reason)
		}
	}
}
func TestP5LogPageDigestAndOffsetLimit(t *testing.T) {
	if _, ok := LogPageLimit("instance", "lxc.log", MaxLogOffset+1, 1); ok {
		t.Fatal("log offset ceiling changed")
	}

	ctx := context.Background()
	f := &logFixture{}
	page, e := readExactBoxLog(ctx, f, "user-1001", "bw-test", "owned", "instance", "lxc.log", 2, 2)
	h := sha256.Sum256([]byte("cd"))
	if e != nil || page.PageSHA256 != hex.EncodeToString(h[:]) || page.Bytes != 2 || page.EOF {
		t.Fatal(page, e)
	}
	page, e = readExactBoxLog(ctx, f, "user-1001", "bw-test", "owned", "list", "", 0, 1)
	if e != nil || page.PageSHA256 != "" {
		t.Fatal(page, e)
	}
	page, e = readExactBoxLog(ctx, f, "user-1001", "bw-test", "owned", "console", "", 0, 1)
	h = sha256.Sum256(nil)
	if e != nil || page.PageSHA256 != hex.EncodeToString(h[:]) || !page.EOF {
		t.Fatal(page, e)
	}
}
