package control

import "testing"

func TestPausedBoxFailureIsNotAdmitted(t *testing.T) {
	f := pausedBoxFailure()
	if f.Code != "BOX_PAUSED" || f.Admission != "NOT_ADMITTED" || f.Category != "RESOURCE_PRECONDITION" {
		t.Fatal(f)
	}
	if f.Next.Tool != "box_get" {
		t.Fatal(f.Next)
	}
}

func TestStoppedBoxFailureIsNotAdmitted(t *testing.T) {
	f := stoppedBoxFailure()
	if f.Code != "BOX_REQUIRES_STOPPED" || f.Admission != "NOT_ADMITTED" || f.Category != "RESOURCE_PRECONDITION" {
		t.Fatal(f)
	}
	if f.Next.Tool != "box_get" {
		t.Fatal(f.Next)
	}
}
