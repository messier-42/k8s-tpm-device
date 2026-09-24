package cmd

import (
	"bytes"
	"strings"
	"testing"
)

func TestCLIIdentity(t *testing.T) {
	var output bytes.Buffer
	rootCmd.SetOut(&output)
	rootCmd.SetErr(&output)
	t.Cleanup(func() {
		rootCmd.SetOut(nil)
		rootCmd.SetErr(nil)
		rootCmd.SetArgs(nil)
	})
	rootCmd.SetArgs([]string{"--help"})
	Execute("1.0.0")
	if !strings.Contains(output.String(), "M42 TPM Device Plugin") {
		t.Fatalf("help does not identify M42 TPM Device Plugin:\n%s", output.String())
	}
	output.Reset()
	rootCmd.Flags().Set("help", "false")
	rootCmd.SetArgs([]string{"--version"})
	Execute("1.0.0")
	if got := output.String(); got != "k8s-tpm-device version 1.0.0\n" {
		t.Fatalf("unexpected version output: %q", got)
	}
}

func TestCompatibleRunFlags(t *testing.T) {
	if got := runCmd.Flags().Lookup("namespace").DefValue; got != "tpm.boxboat.io" {
		t.Fatalf("default resource namespace changed: %s", got)
	}
	if got := runCmd.Flags().Lookup("capacity").DefValue; got != "1" {
		t.Fatalf("default device capacity changed: %s", got)
	}
}
