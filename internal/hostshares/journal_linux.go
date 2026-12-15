package hostshares

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"

	"golang.org/x/sys/unix"
)

const childJournalLimit = 1024 * 1024

// Unique mount IDs are not reused within a kernel boot. A boot ID and the
// exact root publication identity scope every child intent. The ordinary
// mountinfo ID alone is never durable withdrawal authority.
type mountProof struct {
	Device uint64 `json:"device"`
	Inode  uint64 `json:"inode"`
	Unique uint64 `json:"unique_mount"`
}

func proofFor(id identity) mountProof {
	return mountProof{id.dev, id.ino, id.unique}
}

func (p mountProof) valid() bool {
	return p.Inode != 0 && p.Unique != 0
}

type childJournal struct {
	Schema     int                   `json:"schema"`
	Boot       string                `json:"boot"`
	Generation string                `json:"generation"`
	Root       mountProof            `json:"root"`
	Children   map[string]mountProof `json:"children"`
}

type childJournalFile struct {
	dir    int
	name   string
	record childJournal
}

func readShareBoot() (string, error) {
	raw, err := os.ReadFile("/proc/sys/kernel/random/boot_id")
	boot := strings.TrimSpace(string(raw))
	if err != nil || !uuidPattern.MatchString(boot) {
		return "", errors.New("SHARES_BOOT_ID_UNVERIFIED")
	}
	return boot, nil
}

func validChildPath(p string) bool {
	return p != "." && len(p) <= 4096 && filepath.IsLocal(p) &&
		filepath.Clean(p) == p && !strings.ContainsRune(p, 0)
}

func (j childJournal) valid(uuid string) bool {
	if j.Schema != 1 || j.Generation != uuid || !uuidPattern.MatchString(j.Boot) ||
		!j.Root.valid() || j.Children == nil || len(j.Children) > 1024 {
		return false
	}
	seen := map[uint64]bool{j.Root.Unique: true}
	for rel, p := range j.Children {
		if !validChildPath(rel) || !p.valid() || seen[p.Unique] {
			return false
		}
		seen[p.Unique] = true
	}
	return true
}

func trustedJournalFD(fd int) error {
	var st unix.Stat_t
	if err := unix.Fstat(fd, &st); err != nil {
		return err
	}
	if st.Uid != 0 || st.Gid != 0 || st.Nlink != 1 || st.Mode&unix.S_IFMT != unix.S_IFREG || st.Mode&07777 != 0600 {
		return errors.New("SHARES_JOURNAL_UNTRUSTED")
	}
	return nil
}

func openJournalEntry(dir int, name string, flags uint64) (int, error) {
	// openat2 rejects O_NONBLOCK combined with O_PATH. O_PATH itself
	// performs no data open; ordinary reads use NONBLOCK for safety.
	if flags&unix.O_PATH == 0 {
		flags |= unix.O_NONBLOCK
	}
	fd, err := unix.Openat2(dir, name, &unix.OpenHow{
		Flags:   flags | unix.O_CLOEXEC | unix.O_NOFOLLOW,
		Resolve: safeResolve | unix.RESOLVE_NO_XDEV,
	})
	if err != nil {
		return -1, err
	}
	if err = trustedJournalFD(fd); err != nil {
		unix.Close(fd)
		return -1, err
	}
	return fd, nil
}

func readChildJournal(dir int, name, uuid string) (childJournal, error) {
	var record childJournal
	fd, err := openJournalEntry(dir, name, unix.O_RDONLY)
	if err != nil {
		return record, err
	}
	f := os.NewFile(uintptr(fd), "shares-child-record")
	defer f.Close()
	raw, err := io.ReadAll(io.LimitReader(f, childJournalLimit+1))
	if err != nil {
		return record, err
	}
	if len(raw) > childJournalLimit {
		return record, errors.New("SHARES_JOURNAL_LIMIT")
	}
	// The v1 writer emits these exact bytes, without a newline. Do not
	// silently merge duplicate mount identities or ignore new semantics.
	if json.Unmarshal(raw, &record) != nil || !record.valid(uuid) {
		return record, errors.New("SHARES_JOURNAL_INVALID")
	}
	canonical, err := json.Marshal(record)
	if err != nil || !bytes.Equal(raw, canonical) {
		return record, errors.New("SHARES_JOURNAL_INVALID")
	}
	return record, nil
}

// checkChildJournalFormat is read-only under the existing Shares root flock.
// A generation without a journal is valid; a present record, even from an
// earlier boot, must be recognizable before Forward hands off the controller.
func (v View) checkChildJournalFormat(root int) error {
	dir, err := openDirectory(root, "records", false)
	if errors.Is(err, unix.ENOENT) {
		return nil
	}
	if err != nil {
		return err
	}
	defer unix.Close(dir)
	if err = modeCheck(dir, 0700); err != nil {
		return err
	}
	_, err = readChildJournal(dir, v.uuid+".json", v.uuid)
	if errors.Is(err, unix.ENOENT) {
		return nil
	}
	return err
}

// Caller holds the Shares root flock and has already verified the actual
// root publication. Old epochs never authorize removal of current mounts.
// A current-epoch exact record survives a service restart.
func (v View) openChildJournal(d directories, root identity) (*childJournalFile, error) {
	if root.unique == 0 {
		return nil, errors.New("SHARES_UNIQUE_MOUNT_ID_REQUIRED")
	}
	boot, err := readShareBoot()
	if err != nil {
		return nil, err
	}
	dir, err := ensureDirectory(d.root, "records", 0700)
	if err != nil {
		return nil, err
	}
	j := &childJournalFile{dir: dir, name: v.uuid + ".json", record: childJournal{
		Schema: 1, Boot: boot, Generation: v.uuid, Root: proofFor(root), Children: map[string]mountProof{},
	}}
	old, err := readChildJournal(dir, j.name, v.uuid)
	if err != nil && !errors.Is(err, unix.ENOENT) {
		j.close()
		return nil, err
	}
	if err == nil && old.Boot == boot && old.Root == j.record.Root {
		j.record = old
	}
	return j, nil
}

func (j *childJournalFile) close() { unix.Close(j.dir) }

// Atomic, durable write before a detached mount is attached. The temporary
// file is never authoritative. A crash after unmount but before recording
// completion leaves a harmless old intent, pruned only by exact absence.
func (j *childJournalFile) store() error {
	if !j.record.valid(j.record.Generation) {
		return errors.New("SHARES_JOURNAL_INVALID")
	}
	raw, err := json.Marshal(j.record)
	if err != nil {
		return err
	}
	if len(raw) > childJournalLimit {
		return errors.New("SHARES_JOURNAL_LIMIT")
	}
	tmp := j.name + ".tmp"
	if fd, e := openJournalEntry(j.dir, tmp, unix.O_PATH); e == nil {
		unix.Close(fd)
		if err = unix.Unlinkat(j.dir, tmp, 0); err != nil {
			return err
		}
	} else if !errors.Is(e, unix.ENOENT) {
		return e
	}
	fd, err := unix.Openat(j.dir, tmp, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0600)
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(fd), "shares-child-record-temp")
	committed := false
	defer func() {
		f.Close()
		if !committed {
			_ = unix.Unlinkat(j.dir, tmp, 0)
		}
	}()
	if err = unix.Fchmod(fd, 0600); err != nil {
		return err
	}
	if err = trustedJournalFD(fd); err != nil {
		return err
	}
	if _, err = f.Write(raw); err != nil {
		return err
	}
	if err = f.Sync(); err != nil {
		return err
	}
	if err = f.Close(); err != nil {
		return err
	}
	if err = unix.Renameat(j.dir, tmp, j.dir, j.name); err != nil {
		return err
	}
	committed = true
	return unix.Fsync(j.dir)
}

// Rebuild volatile observations exclusively from durable exact matches,
// or from a current source/view equality for legacy pre-journal mounts.
// A mismatched record never authorizes an unmount, even if mountinfo has
// reused the old numeric ID. An absent target resolves an unperformed or
// completed intent without repeating its native effect.
func (j *childJournalFile) reconcileKnown(src, pub, known map[string]identity) error {
	clear(known)
	changed := false
	for rel := range j.record.Children {
		if _, ok := pub[rel]; !ok {
			delete(j.record.Children, rel)
			changed = true
		}
	}
	for rel, id := range pub {
		proof := proofFor(id)
		if !proof.valid() {
			return errors.New("SHARES_UNIQUE_MOUNT_ID_REQUIRED")
		}
		if recorded, ok := j.record.Children[rel]; ok {
			if recorded != proof {
				return errors.New("SHARES_CHILD_JOURNAL_IDENTITY_CHANGED")
			}
		} else {
			source, ok := src[rel]
			if !ok || !sameObject(source, id) {
				return errors.New("SHARES_STALE_SUBMOUNT_LINEAGE_UNVERIFIED")
			}
			j.record.Children[rel] = proof
			changed = true
		}
		known[rel] = id
	}
	if changed {
		return j.store()
	}
	return nil
}
