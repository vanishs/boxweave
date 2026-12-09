package native

import (
	"archive/tar"
	"bufio"
	"compress/gzip"
	"context"
	"errors"
	"io"
	"path"
	"strings"

	"github.com/klauspost/compress/zstd"
	"go.yaml.in/yaml/v4"
)

const volumeBackupRoot = "backup/volume"

type volumeBackupIndex struct {
	Name      string   `yaml:"name"`
	Type      string   `yaml:"type"`
	Optimized *bool    `yaml:"optimized"`
	Snapshots []string `yaml:"snapshots"`
	Config    *struct {
		Volume *struct {
			Name        string            `yaml:"name"`
			Type        string            `yaml:"type"`
			ContentType string            `yaml:"content_type"`
			Config      map[string]string `yaml:"config"`
		} `yaml:"volume"`
		VolumeSnapshots  []any `yaml:"volume_snapshots"`
		DependentVolumes []any `yaml:"dependent_volumes"`
	} `yaml:"config"`
}

// Incus custom Volume backups write raw disk owners and record the last
// disk idmap in the native index before any volume data. Reuse the root
// backup range validator, but do not infer mapping from the root directory's
// owner: an independent Volume's root can legitimately have any guest owner.
// The source map is only a header translation, never target configuration.
func volumeBackupOwnership(config map[string]string) (*backupOwnership, error) {
	last := strings.TrimSpace(config["volatile.idmap.last"])
	next := strings.TrimSpace(config["volatile.idmap.next"])
	if last == "" || last == "[]" {
		if next != "" && next != "[]" {
			return nil, archiveFormatError("ARCHIVE_IDMAP")
		}
		return nil, nil
	}
	m, err := parseBackupOwnership(last)
	if err != nil {
		return nil, err
	}
	if next != "" {
		n, err := parseBackupOwnership(next)
		if err != nil || !equalBackupOwnership(m, n) {
			return nil, archiveFormatError("ARCHIVE_IDMAP")
		}
	}
	return m, nil
}

// Inspect the complete portable Volume archive, never extract it into the
// controller filesystem. The initial portable subset supports gzip, zstd and plain
// tar, regular files, directories, relative in-volume symlinks and hardlinks.
// Unsupported metadata or entry types fail explicitly rather than lose data.
func ValidateVolumeBackup(ctx context.Context, input io.ReadSeeker, expectedName string) error {
	_, err := scanVolumeBackup(ctx, input, expectedName, nil, nil)
	return err
}

type volumeArchiveCounter struct {
	r io.Reader
	n int64
}

func (c *volumeArchiveCounter) Read(p []byte) (int, error) {
	n, err := c.r.Read(p)
	c.n += int64(n)
	return n, err
}

// When output is supplied, replace the native index and reconstruct headers
// from the checked fields. Call only after a complete validation pass on the
// same private immutable staged file. No source storage configuration survives.
func scanVolumeBackup(ctx context.Context, input io.ReadSeeker, expectedName string, output *tar.Writer, index []byte) (int64, error) {
	if _, err := input.Seek(0, io.SeekStart); err != nil {
		return 0, err
	}
	buffered := bufio.NewReader(backupContextReader{ctx, input})
	magic, err := buffered.Peek(4)
	if err != nil {
		return 0, archiveFormatError("VOLUME_ARCHIVE_FORMAT")
	}
	var expanded io.Reader = buffered
	if magic[0] == 0x1f && magic[1] == 0x8b {
		z, err := gzip.NewReader(buffered)
		if err != nil {
			return 0, archiveFormatError("ARCHIVE_GZIP")
		}
		defer z.Close()
		z.Multistream(false)
		expanded = z
	} else if magic[0] == 0x28 && magic[1] == 0xb5 && magic[2] == 0x2f && magic[3] == 0xfd {
		z, err := zstd.NewReader(buffered, zstd.WithDecoderMaxMemory(64<<20), zstd.WithDecoderConcurrency(1))
		if err != nil {
			return 0, archiveFormatError("VOLUME_ARCHIVE_COMPRESSION")
		}
		defer z.Close()
		expanded = z
	}
	limited := &io.LimitedReader{R: expanded, N: backupExpandedLimit + 1}
	counter := &volumeArchiveCounter{r: limited}
	tr := tar.NewReader(counter)
	seen := map[string]byte{}
	var indexSeen, rootSeen bool
	var ownership *backupOwnership
	var logical int64
	for entries := 0; ; entries++ {
		if err = ctx.Err(); err != nil {
			return 0, err
		}
		before := counter.n
		h, e := tr.Next()
		if e == io.EOF {
			// Require an actual pair of zero terminator blocks, not merely
			// an input ending at the boundary of the last payload.
			padding := (512 - before%512) % 512
			if counter.n-before != padding+1024 {
				return 0, archiveFormatError("ARCHIVE_TRAILER")
			}
			break
		}
		if e != nil || entries >= backupEntryLimit || h.Size < 0 {
			return 0, archiveFormatError("ARCHIVE_TAR_HEADER")
		}
		n, e := backupCanonical(h.Name)
		if e != nil {
			return 0, archiveFormatError("ARCHIVE_PATH")
		}
		if _, ok := seen[n]; ok {
			return 0, archiveFormatError("ARCHIVE_ROOT_ENTRY")
		}
		seen[n] = h.Typeflag
		if n == "backup/index.yaml" {
			if indexSeen || h.Typeflag != tar.TypeReg || h.Linkname != "" || h.Size > backupMetadataLimit {
				return 0, archiveFormatError("VOLUME_ARCHIVE_METADATA")
			}
			raw, e := io.ReadAll(io.LimitReader(tr, backupMetadataLimit+1))
			if e != nil || int64(len(raw)) != h.Size {
				return 0, archiveFormatError("VOLUME_ARCHIVE_METADATA")
			}
			var meta volumeBackupIndex
			if yaml.Unmarshal(raw, &meta) != nil || meta.Type != "custom" || meta.Optimized == nil || *meta.Optimized || len(meta.Snapshots) != 0 || meta.Config == nil || meta.Config.Volume == nil || len(meta.Config.VolumeSnapshots) != 0 || len(meta.Config.DependentVolumes) != 0 || meta.Config.Volume.ContentType != "filesystem" || meta.Config.Volume.Type != "custom" || meta.Name == "" || meta.Config.Volume.Name != meta.Name || expectedName != "" && meta.Name != expectedName {
				return 0, archiveFormatError("VOLUME_ARCHIVE_METADATA")
			}
			ownership, e = volumeBackupOwnership(meta.Config.Volume.Config)
			if e != nil {
				return 0, e
			}
			indexSeen = true
			if output != nil {
				if len(index) == 0 || int64(len(index)) > backupMetadataLimit {
					return 0, ErrNativeUnsupported
				}
				if e = output.WriteHeader(&tar.Header{Name: n, Typeflag: tar.TypeReg, Mode: 0600, Size: int64(len(index))}); e != nil {
					return 0, e
				}
				if _, e = output.Write(index); e != nil {
					return 0, e
				}
			}
			continue
		}
		if n != "backup" && n != volumeBackupRoot && !strings.HasPrefix(n, volumeBackupRoot+"/") {
			return 0, archiveFormatError("ARCHIVE_LAYOUT")
		}
		if n == "backup" || n == volumeBackupRoot {
			if h.Typeflag != tar.TypeDir {
				return 0, archiveFormatError("ARCHIVE_LAYOUT")
			}
			if n == volumeBackupRoot {
				rootSeen = true
			}
		}
		if h.Uid < 0 || h.Gid < 0 || h.Uid > 2147483647 || h.Gid > 2147483647 || h.Mode < 0 || h.Mode&^int64(01777) != 0 {
			return 0, archiveFormatError("VOLUME_ARCHIVE_PERMISSIONS")
		}
		uid, gid := h.Uid, h.Gid
		if n != "backup" {
			// Native Volume exports write index.yaml first. A different
			// order cannot be interpreted without buffering ownership.
			if !indexSeen {
				return 0, archiveFormatError("VOLUME_ARCHIVE_METADATA")
			}
			if ownership != nil {
				var uok, gok bool
				uid, uok = mapBackupOwner(ownership.uid, h.Uid)
				gid, gok = mapBackupOwner(ownership.gid, h.Gid)
				if !uok || !gok {
					return 0, archiveFormatError("ARCHIVE_IDMAP")
				}
			}
		}
		switch h.Typeflag {
		case tar.TypeReg, tar.TypeDir, tar.TypeSymlink, tar.TypeLink:
		default:
			return 0, archiveFormatError("ARCHIVE_ENTRY_TYPE")
		}
		if h.Typeflag != tar.TypeReg && h.Size != 0 {
			return 0, archiveFormatError("ARCHIVE_ENTRY_TYPE")
		}
		switch h.Typeflag {
		case tar.TypeLink:
			link, e := backupCanonical(h.Linkname)
			if e != nil || !strings.HasPrefix(link, volumeBackupRoot+"/") || seen[link] != tar.TypeReg {
				return 0, archiveFormatError("ARCHIVE_LINK_GRAPH")
			}
			h.Linkname = link
		case tar.TypeSymlink:
			dest := path.Clean(path.Join(path.Dir(n), h.Linkname))
			if h.Linkname == "" || path.IsAbs(h.Linkname) || strings.ContainsRune(h.Linkname, 0) || (dest != volumeBackupRoot && !strings.HasPrefix(dest, volumeBackupRoot+"/")) {
				return 0, archiveFormatError("ARCHIVE_LINK")
			}
		default:
			if h.Linkname != "" {
				return 0, archiveFormatError("ARCHIVE_LINK")
			}
		}
		for key := range h.Xattrs {
			if !strings.HasPrefix(key, "user.") {
				return 0, archiveFormatError("VOLUME_ARCHIVE_XATTR")
			}
		}
		// PAX path and link overrides have already been interpreted by
		// tar.Reader. Do not forward any opaque source PAX record.
		for key := range h.PAXRecords {
			switch key {
			case "path", "linkpath", "size", "uid", "gid", "uname", "gname", "mtime", "atime", "ctime":
			default:
				if !strings.HasPrefix(key, "SCHILY.xattr.user.") {
					return 0, archiveFormatError("VOLUME_ARCHIVE_PAX")
				}
			}
		}
		logical, e = addArchiveLogicalBytes(logical, h.Size)
		if e != nil {
			return 0, e
		}
		var dst io.Writer = io.Discard
		if output != nil {
			header := *h
			header.Name = n
			header.Uid, header.Gid = uid, gid
			header.Format = tar.FormatPAX
			header.PAXRecords = nil
			header.Uname, header.Gname = "", ""
			if e = output.WriteHeader(&header); e != nil {
				return 0, e
			}
			dst = output
		}
		if h.Typeflag == tar.TypeReg {
			copied, e := io.Copy(dst, backupContextReader{ctx, tr})
			if e != nil || copied != h.Size {
				return 0, archiveFormatError("ARCHIVE_CONTENT")
			}
		}
	}
	for name := range seen {
		if err = ctx.Err(); err != nil {
			return 0, err
		}
		for parent := path.Dir(name); parent != "."; parent = path.Dir(parent) {
			if typ, ok := seen[parent]; ok && typ != tar.TypeDir {
				return 0, archiveFormatError("ARCHIVE_LINK_GRAPH")
			}
		}
	}
	var tail [32768]byte
	for {
		if err = ctx.Err(); err != nil {
			return 0, err
		}
		n, e := limited.Read(tail[:])
		for _, b := range tail[:n] {
			if b != 0 {
				return 0, archiveFormatError("ARCHIVE_TRAILER")
			}
		}
		if e == io.EOF {
			break
		}
		if e != nil {
			return 0, archiveFormatError("ARCHIVE_TRAILER")
		}
	}
	if limited.N <= 0 {
		return 0, archiveFormatError("ARCHIVE_TRAILER")
	}
	if _, e := buffered.Peek(1); !errors.Is(e, io.EOF) {
		return 0, archiveFormatError("ARCHIVE_TRAILER")
	}
	if !indexSeen || !rootSeen {
		return 0, archiveFormatError("ARCHIVE_LAYOUT")
	}
	return logical, nil
}
