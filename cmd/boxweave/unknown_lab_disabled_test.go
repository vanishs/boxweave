//go:build !boxweave_lab

package main

import "testing"

func TestUnknownLabUnavailableInOrdinaryBuild(t *testing.T) {
	for _, command := range []string{"lab-unknown-enroll", "lab-unknown-inject", "lab-unknown-developer", "lab-unknown-worker"} {
		if handled, e := unknownLabCommand(command, nil); handled || e != nil {
			t.Fatal("unexpected lab route", command)
		}
		if _, ok := cliCommands[command]; ok {
			t.Fatal("lab route in ordinary CLI catalog", command)
		}
	}
}
