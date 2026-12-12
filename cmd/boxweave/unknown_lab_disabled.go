//go:build !boxweave_lab

package main

const unknownLabEnabled = false

func unknownLabCommand(command string, args []string) (bool, error) { return false, nil }
