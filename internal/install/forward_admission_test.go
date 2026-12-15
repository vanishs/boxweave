package install

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"
)

func testForwardAdmission() forwardAdmissionV1 {
	return forwardAdmissionV1{
		Version: forwardAdmissionVersion, Lineage: ForwardBaseline, Phase: "STARTING",
		HostSHA256: strings.Repeat("a", 64), Project: "user-1002",
		ReviewSHA256: strings.Repeat("b", 64), SourceSHA256: strings.Repeat("c", 64),
		TargetSHA256: strings.Repeat("d", 64), CoordinatorSHA256: strings.Repeat("c", 64),
		TargetManifestSHA256: strings.Repeat("e", 64), TargetSchema: 10, TargetLayout: 2,
	}
}

func TestForwardAdmissionOpaqueFutureBody(t *testing.T) {
	// A baseline target need not understand the new coordinator's format.
	body := []byte(`{"schema":912,"future_route":{"unrecognized":true}}`)
	h := testForwardAdmission()
	raw, err := encodeForwardAdmission(h, body)
	if err != nil {
		t.Fatal(err)
	}
	e, err := decodeForwardAdmission(raw)
	h.BodySHA256 = diagnosticHash(body)
	if err != nil || e.Admission != h || !bytes.Equal(e.Body, body) {
		t.Fatal("opaque body was not preserved", err)
	}
	if !e.Admission.permitsStartup(h.HostSHA256, h.Project, h.TargetSHA256, h.TargetManifestSHA256, 10, 2) {
		t.Fatal("exact target refused")
	}
	for _, change := range []func(*forwardAdmissionV1){
		func(v *forwardAdmissionV1) { v.Phase = "ACTIVATING" },
		func(v *forwardAdmissionV1) { v.HostSHA256 = strings.Repeat("f", 64) },
		func(v *forwardAdmissionV1) { v.Project = "user-1003" },
		func(v *forwardAdmissionV1) { v.TargetSHA256 = strings.Repeat("f", 64) },
		func(v *forwardAdmissionV1) { v.TargetManifestSHA256 = strings.Repeat("f", 64) },
		func(v *forwardAdmissionV1) { v.TargetSchema = 11 },
		func(v *forwardAdmissionV1) { v.TargetLayout = 3 },
	} {
		x := h
		change(&x)
		if x.permitsStartup(h.HostSHA256, h.Project, h.TargetSHA256, h.TargetManifestSHA256, 10, 2) {
			t.Fatal("changed startup identity accepted", x)
		}
	}
}

func TestForwardAdmissionRejectsAmbiguousAndDamagedWire(t *testing.T) {
	h := testForwardAdmission()
	raw, err := encodeForwardAdmission(h, []byte("future-body"))
	if err != nil {
		t.Fatal(err)
	}
	for _, damaged := range [][]byte{
		nil, raw[:len(raw)-1], append(append([]byte{}, raw...), '\n'),
		bytes.Replace(raw, []byte(`"version":1`), []byte(`"version":1,"version":1`), 1),
		bytes.Replace(raw, []byte(`"version":1`), []byte(`"version":2`), 1),
		bytes.Replace(raw, []byte(`"version":1`), []byte(`"unknown":true,"version":1`), 1),
		bytes.Replace(raw, []byte(`"body":"`), []byte(`"body":"A`), 1),
		bytes.Replace(raw, []byte(ForwardBaseline), []byte("scoped-v2-schema10-endpoint-forward-v1"), 1),
		bytes.Repeat([]byte("x"), forwardAdmissionWireLimit+1),
	} {
		if _, err := decodeForwardAdmission(damaged); err == nil {
			t.Fatal("accepted damaged wire")
		}
	}
	for _, change := range []func(*forwardAdmissionV1){
		func(v *forwardAdmissionV1) { v.Version++ },
		func(v *forwardAdmissionV1) { v.Lineage = "foreign" },
		func(v *forwardAdmissionV1) { v.Project = "default" },
		func(v *forwardAdmissionV1) { v.Phase = "ROLLBACK" },
		func(v *forwardAdmissionV1) { v.CoordinatorSHA256 = strings.Repeat("f", 64) },
		func(v *forwardAdmissionV1) { v.SourceSHA256 = v.TargetSHA256 },
	} {
		x := h
		change(&x)
		if _, err := encodeForwardAdmission(x, []byte("future-body")); err == nil {
			t.Fatal("accepted invalid header", x)
		}
	}
	for _, body := range [][]byte{nil, bytes.Repeat([]byte("x"), forwardAdmissionBodyLimit+1)} {
		if _, err := encodeForwardAdmission(h, body); err == nil {
			t.Fatal("accepted invalid body size")
		}
	}
}

func TestForwardReceiptWireBindsFullOriginal(t *testing.T) {
	r := testForwardReceipt()
	raw, err := encodeForwardReceiptWire(r)
	if err != nil {
		t.Fatal(err)
	}
	e, err := decodeForwardAdmission(raw)
	if err != nil {
		t.Fatal(err)
	}
	got, err := decodeForwardReceiptBody(e)
	if err != nil || got.Review.ReviewSHA256 != r.Review.ReviewSHA256 {
		t.Fatal(err)
	}
	// A correctly encoded but inconsistent header must not authorize the
	// coordinator to reinterpret an original.
	e.Admission.ReviewSHA256 = strings.Repeat("f", 64)
	if _, err := decodeForwardReceiptBody(e); err == nil {
		t.Fatal("mismatched header accepted")
	}
	old, err := json.Marshal(r)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := decodeForwardAdmission(old); err == nil {
		t.Fatal("pre-baseline flat receipt accepted")
	}
}
