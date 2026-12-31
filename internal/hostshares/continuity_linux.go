package hostshares

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"maps"
	"slices"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"golang.org/x/sys/unix"
)

// Continuity is a read-only Forward witness. It binds the exact registered
// generation roots and same-boot child topology, never operator file bytes.
// A new boot may legitimately recreate mount IDs; it must keep the exact
// generation source inode and native power/ownership witness.
type Continuity struct {
	Count           int
	StructureSHA256 string
	RuntimeSHA256   string
}

type continuityRoot struct {
	Generation    string
	Device, Inode uint64
}

type continuityEntry struct {
	Source, View           mountProof
	SourceMount, ViewMount uint64
}

type continuityView struct {
	Root      continuityRoot
	Entry     continuityEntry
	Children  map[string]continuityEntry
	MountRows string
}

func continuityDigest(v any) (string, error) {
	raw, err := json.Marshal(v)
	if err != nil {
		return "", err
	}
	h := sha256.Sum256(raw)
	return hex.EncodeToString(h[:]), nil
}

func continuityPair(src, pub identity) (continuityEntry, error) {
	if !sameObject(src, pub) || src.unique == 0 || pub.unique == 0 || src.unique == pub.unique {
		return continuityEntry{}, errors.New("SHARES_CONTINUITY_IDENTITY_UNVERIFIED")
	}
	return continuityEntry{proofFor(src), proofFor(pub), src.mount, pub.mount}, nil
}

func (v View) continuity(raw, rows string) (continuityView, error) {
	var out continuityView
	d, err := v.open(false)
	if err != nil {
		return out, err
	}
	defer d.close()
	if err = v.checkChildJournalFormat(d.root); err != nil {
		return out, err
	}
	fd, mounted, err := v.check(d)
	if err != nil {
		return out, err
	}
	defer unix.Close(fd)
	if !mounted {
		return out, errors.New("SHARES_VIEW_NOT_PUBLISHED")
	}
	root, err := fileIdentity(d.source)
	if err != nil {
		return out, err
	}
	view, err := fileIdentity(fd)
	if err != nil {
		return out, err
	}
	out.Root = continuityRoot{v.uuid, root.dev, root.ino}
	out.Entry, err = continuityPair(root, view)
	if err != nil {
		return out, err
	}
	if err = verifyShareMounts(raw, v.Published(), view.mount, true); err != nil {
		return out, err
	}
	src, _, err := v.sources(raw, d)
	if err != nil {
		return out, err
	}
	pub, err := observedChildren(raw, v.Published(), fd)
	if err != nil {
		return out, err
	}
	if len(src) != len(pub) {
		return out, errors.New("SHARES_CONTINUITY_CHILD_INVENTORY_MISMATCH")
	}
	if err = v.verifyCurrentChildren(d, fd, true); err != nil {
		return out, err
	}
	out.Children = map[string]continuityEntry{}
	for rel, id := range src {
		p, ok := pub[rel]
		if !ok {
			return out, errors.New("SHARES_CONTINUITY_CHILD_INVENTORY_MISMATCH")
		}
		pair, e := continuityPair(id, p)
		if e != nil {
			return out, e
		}
		out.Children[rel] = pair
	}
	out.MountRows = rows
	return out, nil
}

func observeContinuity(root string, authorize func([]string) error) (Continuity, error) {
	var zero Continuity
	names, err := checkedViews(root, authorize)
	if err != nil {
		return zero, err
	}
	if names == nil {
		return zero, errors.New("SHARES_NAMESPACE_MISSING")
	}
	if len(names) == 0 {
		return zero, nil
	}
	var before Continuity
	for pass := 0; pass < 2; pass++ {
		raw, err := mountSnapshot()
		if err != nil {
			return zero, err
		}
		stamps := watchFingerprints(raw, root)
		structure := make([]continuityRoot, 0, len(names))
		runtime := make([]continuityView, 0, len(names))
		for _, name := range names {
			v, e := newView(root, name)
			if e != nil {
				return zero, e
			}
			w, e := v.continuity(raw, stamps[name])
			if e != nil {
				return zero, e
			}
			structure = append(structure, w.Root)
			runtime = append(runtime, w)
		}
		after, e := mountSnapshot()
		if e != nil || !maps.Equal(stamps, watchFingerprints(after, root)) {
			return zero, errors.New("SHARES_CONTINUITY_TOPOLOGY_CHANGED")
		}
		again, e := checkedViews(root, authorize)
		if e != nil || !slices.Equal(names, again) {
			return zero, errors.New("SHARES_CONTINUITY_INVENTORY_CHANGED")
		}
		st, e := continuityDigest(structure)
		if e != nil {
			return zero, e
		}
		rt, e := continuityDigest(runtime)
		if e != nil {
			return zero, e
		}
		now := Continuity{len(names), st, rt}
		if pass == 0 {
			before = now
		} else if before != now {
			return zero, errors.New("SHARES_CONTINUITY_CHANGED")
		}
	}
	return before, nil
}

// ObserveContinuity does not create, attach, withdraw or adopt mounts.
func ObserveContinuity(authorize func([]string) error) (Continuity, error) {
	return observeContinuity(hostlayout.V2SharesDir, authorize)
}
