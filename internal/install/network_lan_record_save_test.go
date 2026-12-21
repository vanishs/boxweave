package install

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestLANRecordPublishFaultLeavesFinalAbsentOrComplete(t *testing.T) {
	payload := []byte(`{"Digest":"complete"}` + "\n")
	for _, step := range []string{"after_create", "during_write"} {
		dir := t.TempDir()
		d, err := os.Open(dir)
		if err != nil {
			t.Fatal(err)
		}
		fault := func(got string) error {
			if got == step {
				return errors.New("injected " + step)
			}
			return nil
		}
		if err = nativeLANPublish(d, payload, fault); err == nil {
			t.Fatal("fault was not injected", step)
		}
		_ = d.Close()
		if _, err = os.Lstat(filepath.Join(dir, lanRecordName)); !os.IsNotExist(err) {
			t.Fatal("final LAN record visible after", step, err)
		}
		if err = nativeLANRepublish(dir, payload); err != nil {
			t.Fatal("resume publish after", step, err)
		}
		got, err := os.ReadFile(filepath.Join(dir, lanRecordName))
		if err != nil || string(got) != string(payload) {
			t.Fatal("complete record missing after resume", step, err, got)
		}
	}

	dir := t.TempDir()
	d, err := os.Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err = nativeLANPublish(d, payload, func(step string) error {
		if step == "after_publish" {
			return errors.New("injected after_publish")
		}
		return nil
	}); err == nil {
		t.Fatal("after_publish fault was not injected")
	}
	_ = d.Close()
	got, err := os.ReadFile(filepath.Join(dir, lanRecordName))
	if err != nil || string(got) != string(payload) {
		t.Fatal("published record incomplete after after_publish fault", err, got)
	}
}

func TestLANRecordPublishRejectsExistingFinalAndForeignTemp(t *testing.T) {
	payload := []byte(`{"Digest":"complete"}` + "\n")
	dir := t.TempDir()
	final := filepath.Join(dir, lanRecordName)
	if err := os.WriteFile(final, []byte("corrupt\n"), 0600); err != nil {
		t.Fatal(err)
	}
	d, err := os.Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err = nativeLANPublish(d, payload, nil); !errors.Is(err, os.ErrExist) {
		t.Fatal("corrupt final was replaced", err)
	}
	got, err := os.ReadFile(final)
	_ = d.Close()
	if err != nil || string(got) != "corrupt\n" {
		t.Fatal("corrupt final changed", err, got)
	}

	dir = t.TempDir()
	foreign := filepath.Join(dir, lanRecordTmpName)
	if err := os.WriteFile(foreign, []byte("foreign\n"), 0644); err != nil {
		t.Fatal(err)
	}
	d, err = os.Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err = nativeLANPublish(d, payload, nil); err == nil {
		t.Fatal("foreign unpublished file was adopted")
	}
	_ = d.Close()
	if _, err = os.Lstat(filepath.Join(dir, lanRecordName)); !os.IsNotExist(err) {
		t.Fatal("final record appeared after foreign leftover", err)
	}
	got, err = os.ReadFile(foreign)
	if err != nil || string(got) != "foreign\n" {
		t.Fatal("foreign leftover was replaced", err, got)
	}
}

func nativeLANRepublish(dir string, payload []byte) error {
	d, err := os.Open(dir)
	if err != nil {
		return err
	}
	defer d.Close()
	return nativeLANPublish(d, payload, nil)
}

func TestLANMigrationPartialSeal(t *testing.T) {
	dir := t.TempDir()
	m := &lanMigrationState{phase: "ACTIVATING"}
	data, err := json.Marshal(m.record)
	if err != nil {
		t.Fatal(err)
	}
	tmp := filepath.Join(dir, lanRecordTmpName)
	if err = os.WriteFile(tmp, data[:10], 0600); err != nil {
		t.Fatal(err)
	}
	if err = m.verifyPartial(dir); err != nil {
		t.Fatal(err)
	}
	m.down = true
	if m.verifyPartial(dir) == nil {
		t.Fatal("accepted downgrade residue")
	}
	m.down, m.phase = false, "SEALED"
	if m.verifyPartial(dir) == nil {
		t.Fatal("accepted residue before activation")
	}
	m.phase = "ACTIVATING"
	if err = os.WriteFile(tmp, []byte("foreign"), 0600); err != nil {
		t.Fatal(err)
	}
	if m.verifyPartial(dir) == nil || nativeLANRepublish(dir, data) == nil {
		t.Fatal("accepted unrelated root-owned temporary file")
	}
	if got, err := os.ReadFile(tmp); err != nil || string(got) != "foreign" {
		t.Fatal("foreign temporary file changed")
	}
}

func TestLANJournalTmpSealRequiresConversion(t *testing.T) {
	dir := t.TempDir()
	m := &lanMigrationState{phase: "ACTIVATING"}
	data, err := json.Marshal(m.record)
	if err != nil {
		t.Fatal(err)
	}
	tmp := filepath.Join(dir, lanRecordTmpName)
	if err = os.WriteFile(tmp, data[:10], 0600); err != nil {
		t.Fatal(err)
	}
	if err = lanJournalTmpSeal(context.Background(), dir); err == nil {
		t.Fatal("accepted LAN publication residue without conversion")
	}
	ctx := context.WithValue(context.Background(), lanConversionKey{}, m)
	if err = lanJournalTmpSeal(ctx, dir); err != nil {
		t.Fatal(err)
	}
	if got, err := os.ReadFile(tmp); err != nil || string(got) != string(data[:10]) {
		t.Fatal("conversion seal changed the original prefix", err, got)
	}
}
