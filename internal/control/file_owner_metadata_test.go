package control

import (
	"testing"
	"time"

	"github.com/vanishs/boxweave/internal/native"
)

func TestMetadataMapOwnerFields(t *testing.T) {
	uid, gid := uint32(1000), uint32(1001)
	m := native.GuestFileMetadata{Type: "file", Size: 4, Mode: 0644, ModTime: time.Unix(10, 0).UTC(), UID: &uid, GID: &gid}
	list := metadataMap(m)
	if _, ok := list["uid"]; ok {
		t.Fatal("ordinary list metadata must omit uid/gid", list)
	}
	stat := metadataMapOwner(m)
	if stat["uid"] != uint32(1000) || stat["gid"] != uint32(1001) {
		t.Fatal(stat)
	}
	plain := metadataMapOwner(native.GuestFileMetadata{Type: "file", Size: 4, Mode: 0644, ModTime: time.Unix(10, 0).UTC()})
	if _, ok := plain["uid"]; ok {
		t.Fatal("missing owner ids must stay omitted", plain)
	}
}
