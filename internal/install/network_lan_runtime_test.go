package install

import (
	"context"
	"encoding/json"
	"strings"
	"testing"
)

func (*pr178RootNativeReadDriver) lanBoundary(context.Context, string, string) (*nativeLANBoundary, error) {
	return nil, nil
}

func TestLANRecordRejectsScopeDrift(t *testing.T) {
	const digest = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
	r := nativeLANRecord{HostSHA256: digest, NativeReview: digest, UplinkMAC: "02:00:00:00:00:01"}
	r.Digest = r.digest()
	if r.validate(digest, "user-a", "br0") == nil {
		t.Fatal("empty boundary accepted")
	}
	b := lanTestBoundary()
	r.Boundary = b
	r.Digest = r.digest()
	if err := r.validate(digest, b.Project, b.Owner.Name); err != nil {
		t.Fatal(err)
	}
	if r.validate(digest, "other", b.Owner.Name) == nil || r.validate(digest, b.Project, "other") == nil {
		t.Fatal("wrong scope accepted")
	}
	r.Boundary.Uplinks[0].Index++
	if r.validate(digest, b.Project, b.Owner.Name) == nil {
		t.Fatal("unapproved uplink accepted")
	}
}

func TestLANBootFenceReadback(t *testing.T) {
	b := lanTestBoundary()
	p, err := b.bootFence()
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(p.Ruleset, "meta iif ") || strings.Contains(p.Ruleset, b.Uplinks[0].Name) || strings.Count(p.Ruleset, "counter drop") != 3 {
		t.Fatal("boot fence depends on a live interface")
	}
	objects, debug := nativeLANKernelTestFixture(t, p)
	check := func() error {
		data, e := json.Marshal(map[string]any{"nftables": objects})
		if e != nil {
			t.Fatal(e)
		}
		return nativeLANRouteGuardVerifyKernel(p, append([]byte(debug), data...))
	}
	if err = check(); err != nil {
		t.Fatal(err)
	}
	objects = objects[:len(objects)-1]
	if check() == nil {
		t.Fatal("missing input rule accepted")
	}
}
