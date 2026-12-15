package install

import (
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func TestEndpointFreshBaselineIdentity(t *testing.T) {
	current := BuildIdentity{StateSchema: state.SchemaVersion, ForwardBaseline: ForwardBaseline}
	if current.StateSchema != 10 || !forwardKnownSchemaLineage(current) {
		t.Fatal("current build not recognized", current)
	}
	manifest := Manifest{StateSchema: state.SchemaVersion, ForwardBaseline: ForwardBaseline}
	if !forwardManifestSchemaMatches(manifest, current) {
		t.Fatal("current manifest not recognized")
	}
	for _, old := range []BuildIdentity{
		{StateSchema: 8, ForwardBaseline: legacyForwardBaseline},
		{StateSchema: 9, ForwardBaseline: "scoped-v2-schema9-unknown-forward-v1"},
		{StateSchema: 9, ForwardBaseline: ForwardBaseline},
		{StateSchema: 10, ForwardBaseline: "scoped-v2-schema10-endpoint-forward-v1"},
	} {
		if forwardKnownSchemaLineage(old) || forwardManifestSchemaMatches(manifest, old) {
			t.Fatal("pre-baseline identity accepted", old)
		}
		for _, pair := range [][2]BuildIdentity{{old, current}, {current, old}, {old, old}} {
			if route, err := forwardSchemaRouteFor(ForwardUpgradeIdentity{Build: pair[0]}, ForwardUpgradeIdentity{Build: pair[1]}); err == nil {
				t.Fatal("pre-baseline route accepted", route)
			}
		}
	}
	missing := manifest
	missing.StateSchema = 0
	if forwardManifestSchemaMatches(missing, current) {
		t.Fatal("missing schema accepted")
	}
	if route, err := forwardSchemaRouteFor(ForwardUpgradeIdentity{Build: current}, ForwardUpgradeIdentity{Build: current}); err != nil || len(route) != 0 {
		t.Fatal(route, err)
	}
}
