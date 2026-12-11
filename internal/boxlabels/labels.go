// Package boxlabels defines bounded, instance-local discovery metadata.
// It does not store labels, authorize resources, or interpret native filters.
package boxlabels

import (
	"errors"
	"maps"
	"regexp"
	"strings"
	"unicode"
	"unicode/utf8"
)

const (
	Prefix        = "user.boxweave.label."
	MaxLabels     = 32
	MaxFilters    = 16
	MaxKeyBytes   = 64
	MaxValueBytes = 256
)

var ErrInvalid = errors.New("invalid or unverified Box labels")
var keyPattern = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$`)

type Patch struct {
	Set    map[string]string `json:"set,omitempty"`
	Remove []string          `json:"remove,omitempty"`
}

func ValidKey(key string) bool { return len(key) <= MaxKeyBytes && keyPattern.MatchString(key) }
func validValue(value string) bool {
	return value != "" && len(value) <= MaxValueBytes && utf8.ValidString(value) && strings.IndexFunc(value, unicode.IsControl) < 0
}
func Valid(labels map[string]string) bool {
	if len(labels) > MaxLabels {
		return false
	}
	for k, v := range labels {
		if !ValidKey(k) || !validValue(v) {
			return false
		}
	}
	return true
}
func ValidFilter(filter map[string]string) bool {
	if len(filter) > MaxFilters {
		return false
	}
	for k, v := range filter {
		if !ValidKey(k) || (v != "" && !validValue(v)) {
			return false
		}
	}
	return true
}
func (p *Patch) Valid() bool {
	if p == nil {
		return true
	}
	if !Valid(p.Set) || len(p.Remove) > MaxLabels || len(p.Set)+len(p.Remove) == 0 {
		return false
	}
	seen := map[string]bool{}
	for _, k := range p.Remove {
		if _, overlap := p.Set[k]; !ValidKey(k) || seen[k] || overlap {
			return false
		}
		seen[k] = true
	}
	return true
}

// Read only the instance-local namespace. Out-of-contract native values
// are explicitly unverified, never truncated or silently filtered away.
func Read(config map[string]string) (map[string]string, error) {
	labels := map[string]string{}
	for k, v := range config {
		if strings.HasPrefix(k, Prefix) {
			labels[strings.TrimPrefix(k, Prefix)] = v
			if len(labels) > MaxLabels {
				return nil, ErrInvalid
			}
		}
	}
	if !Valid(labels) {
		return nil, ErrInvalid
	}
	return labels, nil
}

// Initial labels are written only into the new instance's own config.
func ApplyInitial(config map[string]string, labels map[string]string) error {
	if !Valid(labels) {
		return ErrInvalid
	}
	for k, v := range labels {
		config[Prefix+k] = v
	}
	return nil
}

// Apply atomically validates the projected final map before mutating the
// caller's private writable config. Non-label keys are untouched.
func (p *Patch) Apply(config map[string]string) error {
	if p == nil {
		return nil
	}
	if !p.Valid() {
		return ErrInvalid
	}
	labels, err := Read(config)
	if err != nil {
		return err
	}
	for _, k := range p.Remove {
		delete(labels, k)
	}
	maps.Copy(labels, p.Set)
	if !Valid(labels) {
		return ErrInvalid
	}
	for _, k := range p.Remove {
		delete(config, Prefix+k)
	}
	for k, v := range p.Set {
		config[Prefix+k] = v
	}
	return nil
}
func (p *Patch) Matches(actual map[string]string, verified bool) bool {
	if p == nil {
		return true
	}
	if !verified || actual == nil || !p.Valid() || !Valid(actual) {
		return false
	}
	for k, v := range p.Set {
		if actual[k] != v {
			return false
		}
	}
	for _, k := range p.Remove {
		if _, ok := actual[k]; ok {
			return false
		}
	}
	return true
}
func MatchFilter(actual, filter map[string]string) bool {
	if !Valid(actual) || !ValidFilter(filter) {
		return false
	}
	for k, v := range filter {
		a, ok := actual[k]
		if !ok || (v != "" && a != v) {
			return false
		}
	}
	return true
}
func Equal(a, b map[string]string) bool { return Valid(a) && Valid(b) && maps.Equal(a, b) }
