package native

import "testing"

func TestOverlappingTreePaths(t *testing.T) {
	if !overlappingTreePaths("/data/src", "/data/src") || !overlappingTreePaths("/data/src", "/data/src/child") || !overlappingTreePaths("/data/src/child", "/data/src") {
		t.Fatal("overlapping tree paths not detected")
	}
	if overlappingTreePaths("/data/src", "/data/dst") || overlappingTreePaths("/data/src", "/data/src2") {
		t.Fatal("distinct tree paths treated as overlapping")
	}
}
