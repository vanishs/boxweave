package state

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"io"
	"os"
)

const TransferChunkBytes int64 = 64 << 10
const TransferMaxBytes int64 = 64 << 20
const TransferMaxReservedBytes int64 = 256 << 20
const TransferMaxStages = 16
const TransferMaxAttempts = 4096

// Bound the number of ranges using subtraction/division, without overflow.
func validTransferPlan(total, chunk, attempts int64) bool {
	return total >= 0 && total <= TransferMaxBytes && chunk > 0 && chunk <= TransferChunkBytes &&
		attempts > 0 && attempts <= TransferMaxAttempts &&
		(total == 0 || 1+(total-1)/chunk <= attempts)
}

func hashTransferBytes(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }

func validPrivateStageRange(offset int64, data []byte, hash string, maxBytes, maxChunk int64) bool {
	return maxBytes >= 0 && maxChunk > 0 && offset >= 0 && offset <= maxBytes && len(data) > 0 &&
		int64(len(data)) <= maxChunk && int64(len(data)) <= maxBytes-offset && hashTransferBytes(data) == hash
}

// A failed write/sync/readback cannot prove no effect. The caller keeps the
// original range pending/UNKNOWN. Verified length is an exact prefix.
func (s *Store) writeTransferRange(ctx context.Context, id string, identity transferStageIdentity, offset int64, data []byte, hash string) error {
	if !validPrivateStageRange(offset, data, hash, TransferMaxBytes, TransferChunkBytes) {
		return ErrInvalid
	}
	if e := ctx.Err(); e != nil {
		return e
	}
	root, e := s.openTransferDirectory(false)
	if e != nil {
		return e
	}
	defer root.Close()
	return writePrivateStageRange(ctx, root, id, identity, offset, data, hash, TransferMaxBytes, TransferChunkBytes)
}

// The caller owns the original durable claim and chooses domain limits.
func writePrivateStageRange(ctx context.Context, root *os.Root, id string, identity transferStageIdentity, offset int64, data []byte, hash string, maxBytes, maxChunk int64) error {
	if root == nil || !validPrivateStageRange(offset, data, hash, maxBytes, maxChunk) {
		return ErrInvalid
	}
	if e := ctx.Err(); e != nil {
		return e
	}
	f, e := openTransferStage(root, id, identity, os.O_RDWR)
	if e != nil {
		return e
	}
	defer f.Close()
	info, e := f.Stat()
	if e != nil || info.Size() != offset {
		return ErrState
	}
	n, e := f.WriteAt(data, offset)
	if e != nil {
		return e
	}
	if n != len(data) {
		return io.ErrShortWrite
	}
	if e = f.Sync(); e != nil {
		return e
	}
	info, e = f.Stat()
	if e != nil || info.Size() != offset+int64(len(data)) {
		return ErrState
	}
	observed := make([]byte, len(data))
	n, e = f.ReadAt(observed, offset)
	if e != nil || n != len(data) || !bytes.Equal(observed, data) {
		return ErrState
	}
	return ctx.Err()
}

func (s *Store) verifyTransferStage(ctx context.Context, id string, identity transferStageIdentity, size int64, hash string) (*os.File, error) {
	if size < 0 || size > TransferMaxBytes || !validTransferHex(hash, 64) {
		return nil, ErrInvalid
	}
	root, e := s.openTransferDirectory(false)
	if e != nil {
		return nil, e
	}
	defer root.Close()
	return verifyPrivateStage(ctx, root, id, identity, size, hash, TransferMaxBytes)
}

func verifyPrivateStage(ctx context.Context, root *os.Root, id string, identity transferStageIdentity, size int64, hash string, maxBytes int64) (*os.File, error) {
	if root == nil || size < 0 || size > maxBytes || !validTransferHex(hash, 64) {
		return nil, ErrInvalid
	}
	if e := ctx.Err(); e != nil {
		return nil, e
	}
	f, e := openTransferStage(root, id, identity, os.O_RDONLY)
	if e != nil {
		return nil, e
	}
	fail := func(e error) (*os.File, error) { f.Close(); return nil, e }
	st, e := f.Stat()
	if e != nil || st.Size() != size {
		return fail(ErrState)
	}
	h := sha256.New()
	n, e := io.CopyBuffer(h, stageContextReader{ctx: ctx, reader: io.LimitReader(f, size)}, make([]byte, 128<<10))
	if e != nil || n != size || hex.EncodeToString(h.Sum(nil)) != hash {
		return fail(ErrState)
	}
	st, e = f.Stat()
	if e != nil || st.Size() != size {
		return fail(ErrState)
	}
	if e = ctx.Err(); e != nil {
		return fail(e)
	}
	if _, e = f.Seek(0, io.SeekStart); e != nil {
		return fail(e)
	}
	return f, nil
}


type stageContextReader struct {
	ctx    context.Context
	reader io.Reader
}

func (r stageContextReader) Read(p []byte) (int, error) {
	if e := r.ctx.Err(); e != nil {
		return 0, e
	}
	return r.reader.Read(p)
}

// Read a bounded page from an already sealed stage. Seal/import verifies the
// complete hash separately; this only proves exact inode, size and page bytes.
func readPrivateStageRange(ctx context.Context, root *os.Root, id string, identity transferStageIdentity, total, offset, limit, maxChunk int64) ([]byte, error) {
	if root == nil || total < 0 || offset < 0 || offset > total || limit <= 0 || limit > maxChunk || limit > int64(int(^uint(0)>>1)) {
		return nil, ErrInvalid
	}
	if e := ctx.Err(); e != nil {
		return nil, e
	}
	f, e := openTransferStage(root, id, identity, os.O_RDONLY)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	st, e := f.Stat()
	if e != nil || st.Size() != total {
		return nil, ErrState
	}
	n := min(limit, total-offset)
	out := make([]byte, int(n))
	if n != 0 {
		read, e := f.ReadAt(out, offset)
		if e != nil || int64(read) != n {
			return nil, ErrState
		}
	}
	st, e = f.Stat()
	if e != nil || st.Size() != total {
		return nil, ErrState
	}
	if e = ctx.Err(); e != nil {
		return nil, e
	}
	return out, nil
}
