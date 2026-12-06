package native

import (
	"context"
	"errors"
	"net/http"
	"strings"
	"testing"
	"time"

	"github.com/lxc/incus/v7/shared/api"
)

func p6Alias(name, fp, kind string) api.ImageAliasesEntry {
	return api.ImageAliasesEntry{Name: name, Type: kind, ImageAliasesEntryPut: api.ImageAliasesEntryPut{Target: fp}}
}

type p6LocalCatalog struct {
	aliases                map[string]api.ImageAliasesEntry
	images                 map[string]api.Image
	aliasReads, imageReads int
}

func (f *p6LocalCatalog) GetImageAlias(name string) (*api.ImageAliasesEntry, string, error) {
	f.aliasReads++
	a, ok := f.aliases[name]
	if !ok {
		return nil, "", api.StatusErrorf(http.StatusNotFound, "fixture absent")
	}
	return &a, "", nil
}
func (f *p6LocalCatalog) GetImage(fp string) (*api.Image, string, error) {
	f.imageReads++
	i, ok := f.images[fp]
	if !ok {
		return nil, "", api.StatusErrorf(http.StatusNotFound, "fixture absent")
	}
	return &i, "", nil
}
func TestP6LocalCatalogDefaultAndExplicitChoices(t *testing.T) {
	a, b := strings.Repeat("a", 64), strings.Repeat("b", 64)
	f := &p6LocalCatalog{aliases: map[string]api.ImageAliasesEntry{}, images: map[string]api.Image{a: {Fingerprint: a, Type: "container"}, b: {Fingerprint: b, Type: "container"}}}
	source, e := resolveInstanceImage(f, "")
	if e != nil || source.Server != defaultCatalogURL || source.Alias != defaultCatalogAlias || f.imageReads != 0 {
		t.Fatal(source, e, f)
	}
	// Cache-only images do not become discoverable or owned.
	f.aliases["boxweave-ubuntu-24.04"] = p6Alias("boxweave-ubuntu-24.04", b, "")
	source, e = resolveInstanceImage(f, "")
	if e != nil || source.Fingerprint != b || source.Server != "" {
		t.Fatal(source, e)
	}
	f.aliases["boxweave-default"] = p6Alias("boxweave-default", a, "container")
	source, e = resolveInstanceImage(f, "")
	if e != nil || source.Fingerprint != a {
		t.Fatal(source, e)
	}
	source, e = resolveInstanceImage(f, "local:boxweave-ubuntu-24.04")
	if e != nil || source.Fingerprint != b {
		t.Fatal(source, e)
	}
	before := f.aliasReads
	source, e = resolveInstanceImage(f, "images:debian/13")
	if e != nil || source.Server != defaultCatalogURL || source.Alias != "debian/13" || f.aliasReads != before {
		t.Fatal(source, e)
	}
	if _, e = resolveInstanceImage(f, "local:missing"); !errors.Is(e, ErrNativeUnsupported) {
		t.Fatal(e)
	}
	// An invalid existing preferred alias must not silently select fallback.
	f.aliases["boxweave-default"] = p6Alias("wrong-name", a, "container")
	if _, e = resolveInstanceImage(f, ""); !errors.Is(e, ErrNativeUnsupported) {
		t.Fatal("incorrect default fallback", e)
	}
}
func TestP6PinnedCatalogExactIdentityAndExpiry(t *testing.T) {
	a, b := strings.Repeat("a", 64), strings.Repeat("b", 64)
	f := &p6LocalCatalog{aliases: map[string]api.ImageAliasesEntry{"base": p6Alias("base", a, "container")}, images: map[string]api.Image{a: {Fingerprint: a, Type: "container"}}}
	choice := PinnedImageChoice{CatalogAlias: "base", Fingerprint: a}
	im, e := resolvePinnedCatalogImage(f, choice)
	if e != nil || im.Fingerprint != a || f.imageReads != 1 {
		t.Fatal(im, e, f.imageReads)
	}
	for _, tc := range []struct {
		name  string
		alias api.ImageAliasesEntry
		image api.Image
	}{
		{"wrong-name", p6Alias("other", a, "container"), api.Image{Fingerprint: a, Type: "container"}},
		{"wrong-type", p6Alias("base", a, "virtual-machine"), api.Image{Fingerprint: a, Type: "container"}},
		{"partial", p6Alias("base", a[:12], "container"), api.Image{Fingerprint: a, Type: "container"}},
		{"different-fingerprint", p6Alias("base", a, "container"), api.Image{Fingerprint: b, Type: "container"}},
		{"owned", p6Alias("base", a, "container"), api.Image{Fingerprint: a, Type: "container", ImagePut: api.ImagePut{Properties: map[string]string{imagePublicationKey: strings.Repeat("d", 32)}}}},
		{"vm", p6Alias("base", a, "container"), api.Image{Fingerprint: a, Type: "virtual-machine"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f.aliases["base"] = tc.alias
			f.images[a] = tc.image
			if _, e := resolvePinnedCatalogImage(f, choice); e == nil {
				t.Fatal("invalid pin accepted")
			}
		})
	}
	f.aliases["base"] = p6Alias("base", b, "container")
	f.images[b] = api.Image{Fingerprint: b, Type: "container"}
	if _, e = resolvePinnedCatalogImage(f, choice); !errors.Is(e, ErrNotOwned) {
		t.Fatal("stale pin accepted", e)
	}
	delete(f.aliases, "base")
	if _, e = resolvePinnedCatalogImage(f, choice); !errors.Is(e, ErrNotOwned) {
		t.Fatal(e)
	}
	now := time.Unix(2000000000, 0)
	for _, tc := range []struct {
		expiry time.Time
		want   bool
	}{
		{time.Time{}, true}, {time.Unix(0, 0), true}, {now.Add(time.Second), true}, {now, false}, {now.Add(-time.Second), false},
	} {
		if catalogPromotionExpiryOK(&api.Image{ImagePut: api.ImagePut{ExpiresAt: tc.expiry}}, now) != tc.want {
			t.Fatal(tc)
		}
	}
}
func TestP6CatalogPagesDoNotExposeCacheOrPublication(t *testing.T) {
	a, b, c, d := strings.Repeat("a", 64), strings.Repeat("b", 64), strings.Repeat("c", 64), strings.Repeat("d", 64)
	images := []api.Image{{Fingerprint: a, Type: "container"}, {Fingerprint: b, Type: "container"}, {Fingerprint: c, Type: "container", ImagePut: api.ImagePut{Properties: map[string]string{imagePublicationKey: strings.Repeat("a", 32)}}}, {Fingerprint: d, Type: "virtual-machine"}}
	aliases := []api.ImageAliasesEntry{p6Alias("z", a, ""), p6Alias("a", a, "container"), p6Alias("owned", c, "container"), p6Alias("vm", d, "virtual-machine"), p6Alias("wrong-type", a, "virtual-machine"), p6Alias("partial", a[:12], "container"), p6Alias("duplicate", a, "container"), p6Alias("duplicate", b, "container")}
	ctx := context.Background()
	page, next, e := catalogEntries(ctx, aliases, images, "", 1)
	if e != nil || len(page) != 1 || page[0].Alias != "a" || next != "a" {
		t.Fatal(page, next, e)
	}
	page, next, e = catalogEntries(ctx, aliases, images, next, 1)
	if e != nil || len(page) != 1 || page[0].Alias != "z" || next != "" {
		t.Fatal(page, next, e)
	}
	page, next, e = catalogEntries(ctx, nil, images, "", 20)
	if e != nil || len(page) != 0 || next != "" {
		t.Fatal(page, next, e)
	}
	page, next, e = catalogEntries(ctx, aliases, append(images, images[0]), "", 20)
	if e != nil || len(page) != 0 || next != "" {
		t.Fatal("ambiguous image accepted", page, next, e)
	}
	cancelCtx, cancel := context.WithCancel(ctx)
	cancel()
	if page, next, e = catalogEntries(cancelCtx, aliases, images, "", 20); !errors.Is(e, context.Canceled) || page != nil || next != "" {
		t.Fatal(page, next, e)
	}
}

type catalogPageFixture struct {
	aliases []api.ImageAliasesEntry
	images  []api.Image
	reads   int
}

func (f *catalogPageFixture) GetImageAliases() ([]api.ImageAliasesEntry, error) {
	return f.aliases, nil
}
func (f *catalogPageFixture) GetImages() ([]api.Image, error) { f.reads++; return f.images, nil }
func TestPremergeCatalogSkipsUnneededInventory(t *testing.T) {
	fp := strings.Repeat("a", 64)
	f := &catalogPageFixture{images: []api.Image{{Fingerprint: fp, Type: "container"}}}
	for _, tc := range []struct {
		aliases []api.ImageAliasesEntry
		after   string
	}{
		{nil, ""}, {[]api.ImageAliasesEntry{p6Alias("vm", fp, "virtual-machine")}, ""}, {[]api.ImageAliasesEntry{p6Alias("a", fp, "container")}, "a"},
	} {
		f.aliases = tc.aliases
		page, next, e := readLocalCatalogPage(context.Background(), f, tc.after, 20)
		if e != nil || len(page) != 0 || next != "" || f.reads != 0 {
			t.Fatal(page, next, e, f.reads)
		}
	}
	f.aliases = []api.ImageAliasesEntry{p6Alias("a", fp, "container")}
	page, next, e := readLocalCatalogPage(context.Background(), f, "", 20)
	if e != nil || len(page) != 1 || page[0].Fingerprint != fp || next != "" || f.reads != 1 {
		t.Fatal(page, next, e, f.reads)
	}
}
