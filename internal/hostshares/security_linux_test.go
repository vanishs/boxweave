package hostshares

import (
	"strings"
	"testing"
)

func TestSharePublicationPeerIsolation(t *testing.T) {
	const root = "/test/views/a"
	good := "1 9 0:1 / " + root + " ro,nosuid,nodev shared:10 - tmpfs none rw\n" +
		"2 1 0:2 / " + root + "/child ro,nosuid,nodev shared:11 - tmpfs none rw\n"
	slave := "3 9 0:1 / /native/staging ro,nosuid,nodev shared:12 master:10 - tmpfs none rw\n"
	if err := verifyShareMounts(good+slave, root, 1, true); err != nil {
		t.Fatal(err)
	}
	for name, raw := range map[string]string{
		"writable child":       strings.Replace(good, "/child ro,", "/child rw,", 1),
		"incoming propagation": strings.Replace(good, "shared:11", "shared:11 master:10", 1),
		"duplicate groups":     strings.Replace(good, "shared:11", "shared:10", 1),
		"invalid group":        strings.Replace(good, "shared:10", "shared:0", 1),
		"external peer":        good + "3 9 0:1 / /test/input/a ro,nosuid,nodev shared:10 - tmpfs none rw\n",
		"sibling peer":         good + "4 9 0:1 / /test/views/b ro,nosuid,nodev shared:11 - tmpfs none rw\n",
	} {
		t.Run(name, func(t *testing.T) {
			if err := verifyShareMounts(raw, root, 1, true); err == nil {
				t.Fatal("unverified publication accepted")
			}
		})
	}
	if err := verifyShareMounts(strings.Replace(good, "shared:10", "shared:10 master:9", 1), root, 1, false); err != nil {
		t.Fatal(err)
	}
}
