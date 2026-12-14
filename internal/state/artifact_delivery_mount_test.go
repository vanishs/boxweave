package state

import (
	"strings"
	"testing"
)

func TestDeliverySelfBindOnlyCanonicalMount(t *testing.T) {
	const raw = "10 1 0:38 /srv/fixture/rootfs / ro - btrfs /dev/sda rw\n11 10 0:38 /srv/fixture/rootfs/var/lib/boxweave/delivery /var/lib/boxweave/delivery rw - btrfs /dev/sda rw\n"
	if !deliverySelfBindMatches(raw, 10, 11, LocalArtifactDeliveryDirectory) {
		t.Fatal("exact self bind refused")
	}
	for _, bad := range []string{
		strings.Replace(raw, "/srv/fixture/rootfs/var/lib/boxweave/delivery", "/srv/fixture/rootfs/var/lib/boxweave/state", 1),
		strings.Replace(raw, "11 10 0:38", "11 10 0:39", 1),
		strings.Replace(raw, "/var/lib/boxweave/delivery rw", "/tmp/other rw", 1),
		raw + raw,
	} {
		if deliverySelfBindMatches(bad, 10, 11, LocalArtifactDeliveryDirectory) {
			t.Fatal("accepted alias", bad)
		}
	}
}
