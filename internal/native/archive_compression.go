package native

import (
	"bufio"
	"compress/gzip"
	"context"
	"errors"
	"io"

	"github.com/klauspost/compress/zstd"
)

const (
	portableZstdWindow = 64 << 20
	portableZstdBlocks = 1 << 20
)

// Check the extent of exactly one ordinary zstd frame before decoding. The
// library verifies its compressed blocks and checksum; its streaming API also
// accepts concatenated and skippable frames, which our archive contract does
// not. Only frame/block headers are inspected here, never decompressed data.
func checkPortableZstdFrame(ctx context.Context, input io.ReadSeeker) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	end, err := input.Seek(0, io.SeekEnd)
	if err != nil {
		return err
	}
	if _, err = input.Seek(0, io.SeekStart); err != nil {
		return err
	}
	var raw [zstd.HeaderMaxSize]byte
	n, err := io.ReadFull(backupContextReader{ctx, input}, raw[:])
	if err != nil && !errors.Is(err, io.ErrUnexpectedEOF) && !errors.Is(err, io.EOF) {
		return err
	}
	var h zstd.Header
	if h.Decode(raw[:n]) != nil || h.Skippable || h.DictionaryID != 0 ||
		h.WindowSize > portableZstdWindow || (h.SingleSegment && h.FrameContentSize > portableZstdWindow) ||
		(h.HasFCS && h.FrameContentSize > uint64(backupExpandedLimit)) {
		return archiveFormatError("ARCHIVE_ZSTD")
	}
	pos := int64(h.HeaderSize)
	if _, err = input.Seek(pos, io.SeekStart); err != nil {
		return err
	}
	for blocks := 0; blocks < portableZstdBlocks; blocks++ {
		if err = ctx.Err(); err != nil {
			return err
		}
		var b [3]byte
		if end-pos < 3 {
			return archiveFormatError("ARCHIVE_ZSTD")
		}
		if _, err = io.ReadFull(backupContextReader{ctx, input}, b[:]); err != nil {
			return archiveFormatError("ARCHIVE_ZSTD")
		}
		value := uint32(b[0]) | uint32(b[1])<<8 | uint32(b[2])<<16
		kind, size := (value>>1)&3, int64(value>>3)
		if kind == 3 || size > 128<<10 {
			return archiveFormatError("ARCHIVE_ZSTD")
		}
		if kind == 1 { // Run-length block stores exactly one byte.
			size = 1
		}
		pos += 3
		if size > end-pos {
			return archiveFormatError("ARCHIVE_ZSTD")
		}
		pos += size
		if value&1 != 0 {
			checksum := int64(0)
			if h.HasCheckSum {
				checksum = 4
			}
			if end-pos != checksum {
				return archiveFormatError("ARCHIVE_TRAILER")
			}
			_, err = input.Seek(0, io.SeekStart)
			return err
		}
		if _, err = input.Seek(pos, io.SeekStart); err != nil {
			return err
		}
	}
	return archiveFormatError("ARCHIVE_ZSTD")
}

// Portable inputs are seekable, staged archives. Detect from bytes, not names,
// and keep gzip's original single-member and exact compressed-tail checks.
func openPortableArchive(ctx context.Context, input io.ReadSeeker) (*bufio.Reader, io.Reader, func(), string, error) {
	if _, err := input.Seek(0, io.SeekStart); err != nil {
		return nil, nil, nil, "", err
	}
	buffered := bufio.NewReader(backupContextReader{ctx, input})
	magic, _ := buffered.Peek(4)
	if ctx.Err() != nil {
		return nil, nil, nil, "", ctx.Err()
	}
	if string(magic) == "\x28\xb5\x2f\xfd" {
		if err := checkPortableZstdFrame(ctx, input); err != nil {
			return nil, nil, nil, "", err
		}
		buffered.Reset(backupContextReader{ctx, input})
		z, err := zstd.NewReader(buffered,
			zstd.WithDecoderConcurrency(1), zstd.WithDecoderLowmem(true),
			zstd.WithDecoderMaxMemory(portableZstdWindow),
			zstd.WithDecoderMaxWindow(portableZstdWindow))
		if err != nil {
			return nil, nil, nil, "", archiveFormatError("ARCHIVE_ZSTD")
		}
		return buffered, z, z.Close, "zstd", nil
	}
	z, err := gzip.NewReader(buffered)
	if err != nil {
		return nil, nil, nil, "", archiveFormatError("ARCHIVE_GZIP")
	}
	z.Multistream(false)
	return buffered, z, func() { _ = z.Close() }, "gzip", nil
}
