package native

import (
	"testing"

	"github.com/pkg/sftp"
)

type ownerFileInfo struct {
	fileInfoFixture
	sys any
}

func (i ownerFileInfo) Sys() any { return i.sys }

func TestGuestOwnerIDsFromSFTPStat(t *testing.T) {
	plain := fileInfoFixture{name: "plain", size: 1, mode: 0644}
	if uid, gid := guestOwnerIDs(plain); uid != nil || gid != nil {
		t.Fatal("fixture without FileStat must omit owner ids", uid, gid)
	}
	st := &sftp.FileStat{UID: 1000, GID: 1001}
	info := ownerFileInfo{fileInfoFixture{name: "owned", size: 1, mode: 0644}, st}
	uid, gid := guestOwnerIDs(info)
	if uid == nil || gid == nil || *uid != 1000 || *gid != 1001 {
		t.Fatal(uid, gid)
	}
	root := ownerFileInfo{fileInfoFixture{name: "root", size: 1, mode: 0644}, &sftp.FileStat{UID: 0, GID: 0}}
	uid, gid = guestOwnerIDs(root)
	if uid == nil || gid == nil || *uid != 0 || *gid != 0 {
		t.Fatal("reported root ids must be kept", uid, gid)
	}
	meta := guestMetadata(info)
	if meta.UID == nil || meta.GID == nil || *meta.UID != 1000 || *meta.GID != 1001 {
		t.Fatal(meta)
	}
	if !guestOwnerUnchanged(info, info) || guestOwnerUnchanged(info, plain) {
		t.Fatal("owner change must be detected")
	}
	changed := ownerFileInfo{fileInfoFixture{name: "owned", size: 1, mode: 0644}, &sftp.FileStat{UID: 1000, GID: 7}}
	if guestMetadataUnchanged(info, changed) {
		t.Fatal("gid change must fail unchanged check")
	}
	first := guestMetadata(info)
	second := guestMetadata(info)
	if first == second {
		t.Fatal("independent owner pointers must not compare equal as structs")
	}
	if !guestFileMetadataEqual(first, second) {
		t.Fatal("same observed owners must compare equal by value")
	}
	if guestFileMetadataEqual(first, guestMetadata(changed)) {
		t.Fatal("changed gid must not compare equal")
	}
}
