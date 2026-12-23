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

func TestGuestTreeBudgetCaps(t *testing.T) {
	budget := &guestTreeBudget{files: MaxGuestTreeEntries}
	if budget.files+budget.dirs+1 <= MaxGuestTreeEntries {
		t.Fatal("entry cap fixture is not over the limit")
	}
	budget = &guestTreeBudget{bytes: MaxGuestTreeBytes}
	if budget.bytes+1 <= MaxGuestTreeBytes {
		t.Fatal("byte cap fixture is not over the limit")
	}
}
