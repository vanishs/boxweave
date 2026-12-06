package native

import (
	"fmt"
	"net/http"
	"regexp"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
)

// Only a trusted Incus simplestreams catalog or an existing local alias may be
// selected. The MCP caller cannot choose a server, path, fingerprint or URL.
const defaultCatalogURL = "https://images.linuxcontainers.org"
const defaultCatalogAlias = "ubuntu/24.04"

var imageAliasPattern = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$`)

func validImageAlias(name string) bool {
	if !imageAliasPattern.MatchString(name) {
		return false
	}
	for _, part := range strings.Split(name, "/") {
		if part == "." || part == ".." || part == "" {
			return false
		}
	}
	return true
}

// ValidImageChoice deliberately permits no user-provided URL or foreign
// Incus remote. A missing choice uses native operator aliases or the catalog.
func ValidImageChoice(choice string) bool {
	if choice == "" {
		return true
	}
	name := strings.TrimPrefix(strings.TrimPrefix(choice, "local:"), "images:")
	return validImageAlias(name) && !strings.Contains(name, ":")
}

func catalogImageSource(alias string) api.InstanceSource {
	return api.InstanceSource{Type: "image", Protocol: "simplestreams", Server: defaultCatalogURL, Alias: alias}
}

// Both catalog discovery and selection use the same identity eligibility.
// An empty alias Type is allowed for older native responses; an explicit
// non-container alias is not. The exact image must always be a container.
func catalogAliasEligible(alias *api.ImageAliasesEntry) bool {
	return alias != nil && validImageAlias(alias.Name) &&
		(alias.Type == "" || alias.Type == "container") && imageFingerprintPattern.MatchString(alias.Target)
}
func catalogImageEligible(image *api.Image, fingerprint string) bool {
	return image != nil && imageFingerprintPattern.MatchString(fingerprint) &&
		image.Fingerprint == fingerprint && image.Type == "container" && image.Properties[imagePublicationKey] == ""
}

type localImageReader interface {
	GetImageAlias(string) (*api.ImageAliasesEntry, string, error)
	GetImage(string) (*api.Image, string, error)
}

// Use the exact returned image, not a second unrelated metadata read.
// A missing alias is the only ordinary miss; invalid existing aliases must
// not trigger fallback to an unrelated default or remote image.
func readLocalCatalogImage(c localImageReader, name string) (*api.Image, bool, error) {
	if !validImageAlias(name) {
		return nil, false, ErrNativeUnsupported
	}
	alias, _, err := c.GetImageAlias(name)
	if api.StatusErrorCheck(err, http.StatusNotFound) {
		return nil, false, nil
	}
	if err != nil {
		return nil, false, fmt.Errorf("read local image alias: %v: %w", err, ErrNativeUnsupported)
	}
	if !catalogAliasEligible(alias) || alias.Name != name {
		return nil, false, ErrNativeUnsupported
	}
	image, _, err := c.GetImage(alias.Target)
	if err != nil || !catalogImageEligible(image, alias.Target) {
		return nil, false, ErrNativeUnsupported
	}
	return image, true, nil
}
func localImageSource(c localImageReader, name string) (api.InstanceSource, bool, error) {
	image, found, err := readLocalCatalogImage(c, name)
	if err != nil || !found {
		return api.InstanceSource{}, found, err
	}
	return api.InstanceSource{Type: "image", Fingerprint: image.Fingerprint}, true, nil
}

func resolveInstanceImage(c localImageReader, choice string) (api.InstanceSource, error) {
	if !ValidImageChoice(choice) {
		return api.InstanceSource{}, ErrNativeUnsupported
	}
	if strings.HasPrefix(choice, "images:") {
		return catalogImageSource(strings.TrimPrefix(choice, "images:")), nil
	}
	if choice != "" {
		name := strings.TrimPrefix(choice, "local:")
		source, found, err := localImageSource(c, name)
		if err != nil {
			return api.InstanceSource{}, err
		}
		if !found {
			return api.InstanceSource{}, fmt.Errorf("selected local image alias not found in the confined Incus Project: %w", ErrNativeUnsupported)
		}
		return source, nil
	}
	for _, name := range []string{"boxweave-default", "boxweave-ubuntu-24.04"} {
		source, found, err := localImageSource(c, name)
		if err != nil {
			return api.InstanceSource{}, err
		}
		if found {
			return source, nil
		}
	}
	return catalogImageSource(defaultCatalogAlias), nil
}
