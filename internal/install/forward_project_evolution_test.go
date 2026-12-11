package install

import (
	"reflect"
	"strings"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestForwardProjectEvolutionTargetPolicyAndEndpoints(t *testing.T) {
	bridge := "incusbr-1001"
	for _, settings := range []api.ConfigMap{
		{"restricted": "true", "features.networks": "false", "restricted.networks.access": bridge},
		{"restricted": "true", "features.networks": "false", "restricted.networks.access": bridge, "backups.compression_algorithm": "gzip", "restricted.containers.interception": "block", "images.remote_cache_expiry": "17", "user.keep": "untouched"},
	} {
		before := api.ProjectPut{Description: "original", Config: settings}
		stages := recordedProjectPolicyStages(before)
		for _, actual := range stages[:len(stages)-1] {
			pre := scopedRetirementPreimage{BeforeProject: before, AfterProject: actual}
			e, err := planForwardProjectEvolution(pre, actual, bridge)
			if err != nil || e == nil || !e.valid() {
				t.Fatal(e, err)
			}
			target, source, err := e.endpoint(pre, actual, bridge, "source")
			if err != nil || !source || !reflect.DeepEqual(target, nativePrepareProject(actual)) {
				t.Fatal(target, source, err)
			}
			if !reflect.DeepEqual(target, stages[len(stages)-1]) {
				t.Fatal("target is not the current policy")
			}
			for _, k := range []string{"backups.compression_algorithm", "restricted.containers.interception", "images.remote_cache_expiry", "user.keep"} {
				if v, ok := actual.Config[k]; ok && target.Config[k] != v {
					t.Fatal("explicit or unmanaged value overwritten", k)
				}
			}
			if target.Config["restricted.devices.gpu"] != "allow" {
				t.Fatal("required target permission not applied")
			}
			if _, _, err := e.endpoint(pre, actual, bridge, "target"); err == nil {
				t.Fatal("source accepted as completed")
			}
			if _, _, err := e.endpoint(pre, target, bridge, "source"); err == nil {
				t.Fatal("target accepted before migration intent")
			}
			if next, source, err := e.endpoint(pre, target, bridge, "either"); err != nil || source || !reflect.DeepEqual(next, target) {
				t.Fatal("already applied target not recognized", err)
			}
			bad := nativePrepareProject(target)
			bad.Config["restricted.networks.access"] = "foreign"
			if _, _, err := e.endpoint(pre, bad, bridge, "either"); err == nil {
				t.Fatal("foreign scope accepted")
			}
			bad = nativePrepareProject(target)
			bad.Config["user.drift"] = "unexpected"
			if _, _, err := e.endpoint(pre, bad, bridge, "either"); err == nil {
				t.Fatal("unreviewed drift accepted")
			}
			if next, err := planForwardProjectEvolution(pre, target, bridge); err != nil || next != nil {
				t.Fatal("target must be no-op", next, err)
			}
			receipt := testForwardReceipt()
			original := receipt.Review.ReviewSHA256
			receipt.Review.ProjectEvolution = e
			receipt.Review.Schema = forwardReviewSchemaFor(nil, true)
			receipt.Schema = forwardReceiptSchemaFor(nil, true)
			receipt.Review.ReviewSHA256 = forwardReviewDigest(receipt.Review)
			if original == receipt.Review.ReviewSHA256 || validateForwardReceipt(receipt) != nil {
				t.Fatal("project plan not bound to reviewed original")
			}
			changed := *e
			changed.Changes = append([]ProjectPolicySetting(nil), e.Changes...)
			changed.Changes[0].Expected = "unexpected"
			receipt.Review.ProjectEvolution = &changed
			receipt.Review.ReviewSHA256 = forwardReviewDigest(receipt.Review)
			if validateForwardReceipt(receipt) == nil {
				t.Fatal("invalid target policy accepted")
			}
		}
	}
}

func TestForwardProjectEvolutionPhaseBoundary(t *testing.T) {
	for phase, want := range map[string]string{"DRAINING": "source", "SEALED": "source", "MIGRATING": "either", "ACTIVATING": "target", "STARTING": "target", "COMPLETE": "target"} {
		if got := forwardProjectRequired(phase); got != want {
			t.Fatal(phase, got)
		}
	}
}

func TestForwardNativeOnlyEvolutionReceipt(t *testing.T) {
	bridge := "incusbr-1001"
	before := api.ProjectPut{Config: api.ConfigMap{"restricted": "true", "features.networks": "false", "restricted.networks.access": bridge}}
	old := recordedProjectPolicyStages(before)[0]
	e, err := planForwardProjectEvolution(scopedRetirementPreimage{BeforeProject: before, AfterProject: old}, old, bridge)
	if err != nil || e == nil {
		t.Fatal(e, err)
	}
	r := testForwardReceipt()
	r.Review.ProjectEvolution = e
	r.Review.Schema = forwardReviewSchemaFor(nil, true)
	r.Schema = forwardReceiptSchemaFor(nil, true)
	r.Review.ReviewSHA256 = forwardReviewDigest(r.Review)
	if err := validateForwardReceipt(r); err != nil {
		t.Fatal(err)
	}
	if got := forwardReceiptSchemaEndpoints(r); !reflect.DeepEqual(got, []int{ForwardStateSchema}) {
		t.Fatal(got)
	}
	r.Phase = "SEALED"
	ran := false
	if err := advanceForwardSchemaActivation(&r, ForwardStateSchema, func(next ForwardUpgradeReceipt) error { return nil }, func() error { return nil }, func() error {
		if r.Phase != "MIGRATING" || forwardCancellationAllowed(r) {
			t.Fatal("no durable native intent")
		}
		ran = true
		return nil
	}); err != nil || !ran || r.Phase != "ACTIVATING" {
		t.Fatal(err, r.Phase, ran)
	}
}

func TestForwardProjectCompressionPrerequisite(t *testing.T) {
	for _, tc := range []struct {
		name        string
		config      api.ConfigMap
		state, want string
		calls       int
	}{
		{"missing backup", api.ConfigMap{"backups.compression_algorithm": "zstd"}, "MISSING", "UPGRADE_PROJECT_ZSTD_MISSING", 1},
		{"missing image", api.ConfigMap{"images.compression_algorithm": "zstd"}, "MISSING", "UPGRADE_PROJECT_ZSTD_MISSING", 1},
		{"unverified", api.ConfigMap{"images.compression_algorithm": "zstd"}, "UNVERIFIED", "UPGRADE_PROJECT_ZSTD_UNVERIFIED", 1},
		{"both verified", api.ConfigMap{"backups.compression_algorithm": "zstd", "images.compression_algorithm": "zstd"}, "PRESENT", "", 1},
		{"preserved choices", api.ConfigMap{"backups.compression_algorithm": "gzip", "images.compression_algorithm": "none"}, "MISSING", "", 0},
		{"no settings", nil, "MISSING", "", 0},
	} {
		t.Run(tc.name, func(t *testing.T) {
			calls := 0
			err := verifyForwardProjectCompression(api.ProjectPut{Config: tc.config}, func(path string, uid uint32) string {
				calls++
				if path != "/usr/bin/zstd" || uid != 0 {
					t.Fatal(path, uid)
				}
				return tc.state
			})
			if calls != tc.calls || (tc.want == "" && err != nil) || (tc.want != "" && (err == nil || !strings.HasPrefix(err.Error(), tc.want+":"))) {
				t.Fatal(calls, err)
			}
		})
	}
}
