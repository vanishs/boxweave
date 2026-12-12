//go:build boxweave_lab

package main

import (
	"strings"
	"testing"
	"time"
)

func TestUnknownLabReviewBinding(t *testing.T) {
	now := time.Now().UnixNano()
	review := labReview{Version: 1, Entry: "lab-unknown-enroll", IssuedNS: now, NativeSHA256: strings.Repeat("a", 64)}
	review.ReviewSHA256 = labReviewDigest(review)
	if !validLabReview(review, now) {
		t.Fatal("exact review refused")
	}
	for _, mutate := range []func(*labReview){
		func(r *labReview) { r.Entry = "lab-unknown-inject" },
		func(r *labReview) { r.Scope.Project = "user-1002" },
		func(r *labReview) { r.NativeSHA256 = strings.Repeat("b", 64) },
		func(r *labReview) { r.Identity.Inode = 100 },
		func(r *labReview) { r.Scope.ActorID = strings.Repeat("b", 32) },
		func(r *labReview) { r.Reason = "CHANGED" },
	} {
		r := review
		mutate(&r)
		if validLabReview(r, now) {
			t.Fatal("altered review accepted")
		}
	}
	if validLabReview(review, now+int64(labReviewDuration)) || validLabReview(review, now-1) {
		t.Fatal("stale or future review accepted")
	}
	for _, command := range []string{"lab-unknown-enroll", "lab-unknown-inject", "lab-unknown-developer", "lab-unknown-worker"} {
		handled, e := unknownLabCommand(command, []string{"--not-a-command"})
		if !handled || e == nil {
			t.Fatal("invalid request accepted", command)
		}
	}
}
