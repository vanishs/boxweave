package install

import (
	"bytes"
	"encoding/json"
	"errors"
	"regexp"
)

// forwardAdmissionV1 is the stable startup projection. Its body is opaque to
// older target readers; only the exact coordinator understands its semantics.
// Keep this version, field order and wire encoding frozen once published.
const forwardAdmissionVersion = 1
const forwardAdmissionBodyLimit = 65536
const forwardAdmissionWireLimit = 96 * 1024

var forwardAdmissionProject = regexp.MustCompile(`^user-[1-9][0-9]{0,9}$`)
var errForwardAdmission = errors.New("UPGRADE_ADMISSION_HEADER_UNVERIFIED")

type forwardAdmissionV1 struct {
	Version              int    `json:"version"`
	Lineage              string `json:"lineage"`
	Phase                string `json:"phase"`
	HostSHA256           string `json:"host_sha256"`
	Project              string `json:"project"`
	ReviewSHA256         string `json:"review_sha256"`
	SourceSHA256         string `json:"source_sha256"`
	TargetSHA256         string `json:"target_sha256"`
	CoordinatorSHA256    string `json:"coordinator_sha256"`
	TargetManifestSHA256 string `json:"target_manifest_sha256"`
	TargetSchema         int    `json:"target_schema"`
	TargetLayout         int    `json:"target_layout"`
	BodySHA256           string `json:"body_sha256"`
}

// A byte slice uses standard padded base64 in JSON. The stable reader can
// authenticate the exact body bytes without parsing any future body fields.
// Root path/owner, host and installed-executable checks are separate from
// this pure codec: a digest is not an authorization token.
type forwardAdmissionEnvelope struct {
	Admission forwardAdmissionV1 `json:"admission"`
	Body      []byte             `json:"body"`
}

func (h forwardAdmissionV1) valid() bool {
	if h.Version != forwardAdmissionVersion || h.Lineage != ForwardBaseline ||
		!forwardAdmissionProject.MatchString(h.Project) || h.TargetSchema <= 0 || h.TargetLayout <= 0 ||
		h.SourceSHA256 == h.TargetSHA256 ||
		(h.CoordinatorSHA256 != h.SourceSHA256 && h.CoordinatorSHA256 != h.TargetSHA256) {
		return false
	}
	switch h.Phase {
	case "DRAINING", "SEALED", "MIGRATING", "ACTIVATING", "STARTING", "COMPLETE":
	default:
		return false
	}
	for _, digest := range []string{h.HostSHA256, h.ReviewSHA256, h.SourceSHA256, h.TargetSHA256,
		h.CoordinatorSHA256, h.TargetManifestSHA256, h.BodySHA256} {
		if !validRetirementReviewSHA(digest) {
			return false
		}
	}
	return true
}

func encodeForwardAdmission(h forwardAdmissionV1, body []byte) ([]byte, error) {
	if len(body) == 0 || len(body) > forwardAdmissionBodyLimit {
		return nil, errForwardAdmission
	}
	h.BodySHA256 = diagnosticHash(body)
	if !h.valid() {
		return nil, errForwardAdmission
	}
	raw, err := json.Marshal(forwardAdmissionEnvelope{Admission: h, Body: body})
	if err != nil || len(raw)+1 > forwardAdmissionWireLimit {
		return nil, errForwardAdmission
	}
	return append(raw, '\n'), nil
}

func decodeForwardAdmission(raw []byte) (forwardAdmissionEnvelope, error) {
	var e forwardAdmissionEnvelope
	if len(raw) == 0 || len(raw) > forwardAdmissionWireLimit || json.Unmarshal(raw, &e) != nil ||
		!e.Admission.valid() || len(e.Body) == 0 || len(e.Body) > forwardAdmissionBodyLimit ||
		diagnosticHash(e.Body) != e.Admission.BodySHA256 {
		return forwardAdmissionEnvelope{}, errForwardAdmission
	}
	// Exact canonical round trip rejects duplicate/unknown keys, noncanonical
	// base64 and ambiguous spellings. The opaque body is never unmarshaled.
	canonical, err := json.Marshal(e)
	if err != nil || !bytes.Equal(raw, append(canonical, '\n')) {
		return forwardAdmissionEnvelope{}, errForwardAdmission
	}
	return e, nil
}

// This pure predicate is intentionally ignorant of the transaction body and
// the source schema. The caller must prove the current host, exact process,
// fixed service scope and target manifest before granting STARTING admission.
func (h forwardAdmissionV1) permitsStartup(host, project, executable, manifest string, schema, layout int) bool {
	return h.valid() && (h.Phase == "STARTING" || h.Phase == "COMPLETE") &&
		h.HostSHA256 == host && h.Project == project && h.TargetSHA256 == executable &&
		h.TargetManifestSHA256 == manifest && h.TargetSchema == schema && h.TargetLayout == layout
}
