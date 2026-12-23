package control

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"log/slog"
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
	"golang.org/x/sys/unix"
)

func execMode(mode string) (string, error) {
	switch mode {
	case "", "recorded":
		return "", nil
	case "attached":
		return "attached", nil
	default:
		return "", inputFieldFailure("mode", "Use recorded or attached.")
	}
}

func attachedExecIntent(raw []byte) bool {
	var saved struct {
		Mode string `json:"mode"`
	}
	return json.Unmarshal(raw, &saved) == nil && saved.Mode == "attached"
}

func attachedExecDirectory(st *state.Store, create bool) (string, error) {
	root, err := execArchiveDirectory(st, create)
	if err != nil {
		return "", err
	}
	dir := filepath.Join(root, "attached")
	if create {
		if err := os.Mkdir(dir, 0700); err != nil && !errors.Is(err, os.ErrExist) {
			return "", err
		}
	}
	info, err := os.Lstat(dir)
	if err != nil {
		return "", err
	}
	owner, ok := info.Sys().(*syscall.Stat_t)
	if !ok || !info.IsDir() || info.Mode().Perm()&0077 != 0 || owner.Uid != uint32(os.Geteuid()) {
		return "", errors.New("attached exec directory must be private and owned by the service")
	}
	return dir, nil
}

func attachedExecFile(dir, opID, stream string) (string, error) {
	if !execArchiveID.MatchString(opID) || (stream != "stdout" && stream != "stderr") {
		return "", state.ErrInvalid
	}
	return filepath.Join(dir, opID+"."+stream), nil
}

func (s *Service) prepareAttachedExecFiles(opID string) (string, string, error) {
	dir, err := attachedExecDirectory(s.Store, true)
	if err != nil {
		return "", "", err
	}
	stdout, err := attachedExecFile(dir, opID, "stdout")
	if err != nil {
		return "", "", err
	}
	stderr, err := attachedExecFile(dir, opID, "stderr")
	if err != nil {
		return "", "", err
	}
	return stdout, stderr, nil
}

func checkedAttachedFile(info os.FileInfo) error {
	stat, ok := info.Sys().(*syscall.Stat_t)
	if !ok || !info.Mode().IsRegular() || info.Mode().Perm()&0077 != 0 ||
		stat.Nlink != 1 || stat.Uid != uint32(os.Geteuid()) ||
		info.Size() < 0 || info.Size() > native.MaxRecordedOutputBytes {
		return errors.New("unsafe attached exec file")
	}
	return nil
}

func (s *Service) readAttachedExecOutput(opID, stream string, offset, limit int64, tail bool) ([]byte, int64, bool, bool, error) {
	dir, err := attachedExecDirectory(s.Store, false)
	if errors.Is(err, os.ErrNotExist) {
		return nil, offset, false, false, native.ErrRecordedOutputUnavailable
	}
	if err != nil {
		return nil, offset, false, false, err
	}
	path, err := attachedExecFile(dir, opID, stream)
	if err != nil {
		return nil, offset, false, false, err
	}
	fd, err := unix.Open(path, unix.O_RDONLY|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0)
	if errors.Is(err, unix.ENOENT) {
		return nil, offset, false, false, native.ErrRecordedOutputUnavailable
	}
	if err != nil {
		return nil, offset, false, false, err
	}
	f := os.NewFile(uintptr(fd), path)
	defer f.Close()
	info, err := f.Stat()
	if err != nil {
		return nil, offset, false, false, err
	}
	if err := checkedAttachedFile(info); err != nil {
		return nil, offset, false, false, err
	}
	if tail {
		offset = info.Size() - limit
		if offset < 0 {
			offset = 0
		}
	}
	if offset >= info.Size() {
		return []byte{}, offset, info.Size() >= native.MaxRecordedOutputBytes, true, nil
	}
	n := limit
	if n > info.Size()-offset {
		n = info.Size() - offset
	}
	buf := make([]byte, n)
	count, err := f.ReadAt(buf, offset)
	if err != nil && !errors.Is(err, io.EOF) {
		return nil, offset, false, false, err
	}
	buf = buf[:count]
	return buf, offset, info.Size() >= native.MaxRecordedOutputBytes, true, nil
}

func (s *Service) captureAttachedArchive(ctx context.Context, opID string) {
	for _, stream := range []string{"stdout", "stderr"} {
		path := state.AttachedExecPath(opID, stream)
		if err := s.captureExecStream(ctx, opID, stream, path, func(_ context.Context, _ string, offset, length int64) ([]byte, bool, error) {
			data, _, _, found, err := s.readAttachedExecOutput(opID, stream, offset, length, false)
			if err != nil {
				return nil, false, err
			}
			if !found {
				return nil, false, native.ErrRecordedOutputUnavailable
			}
			return data, int64(len(data)) < length, nil
		}); err != nil {
			slog.WarnContext(context.Background(), "exec_archive_capture_unavailable",
				"operation_id", opID, "stream", stream, "reason", "BOUNDED_ARCHIVE_UNAVAILABLE")
		}
	}
}

func (s *Service) submitAttachedExec(r state.Receipt, box state.OwnedBox, spec native.ExecSpec) (*mcp.CallToolResult, state.Receipt, error) {
	var nativeID string
	effect := func(ctx context.Context) (string, error) {
		stdoutPath, stderrPath, e := s.prepareAttachedExecFiles(r.ID)
		if e != nil {
			return "", state.PreDispatchError{Class: "ATTACHED_EXEC_OUTPUT_UNAVAILABLE"}
		}
		session, e := s.Native.StartAttachedExec(ctx, box.Name, box.UUID, spec, stdoutPath, stderrPath)
		if e != nil {
			_ = os.Remove(stdoutPath)
			_ = os.Remove(stderrPath)
			return "", preflightNative(e)
		}
		s.attachedExecs.Store(r.ID, session)
		nativeID = session.NativeID
		if e = s.Store.SaveExecOutput(ctx, r.ID, state.AttachedExecPath(r.ID, "stdout"), state.AttachedExecPath(r.ID, "stderr"), nil); e != nil {
			abandonAttachedSession(session)
			s.attachedExecs.Delete(r.ID)
			return nativeID, e
		}
		return nativeID, nil
	}
	verify := func(ctx context.Context) error {
		session := s.attachedSession(r.ID)
		if session == nil {
			return state.VerificationUncertain{Class: "EXEC_NATIVE_READ_UNVERIFIED"}
		}
		defer func() {
			session.Close()
			s.attachedExecs.Delete(r.ID)
		}()
		final, err := session.Wait(ctx)
		if err != nil {
			_ = session.Kill()
			class := "EXEC_NATIVE_READ_UNVERIFIED"
			if errors.Is(err, context.DeadlineExceeded) || errors.Is(ctx.Err(), context.DeadlineExceeded) {
				class = "EXEC_NATIVE_OBSERVATION_DEADLINE"
			}
			return state.VerificationUncertain{Class: class}
		}
		if final == nil || final.ID != nativeID {
			return state.VerificationUncertain{Class: "EXEC_NATIVE_IDENTITY_UNVERIFIED"}
		}
		if native.IsWaitForWSTimeout(final) {
			return state.VerifiedEffectFailure{Class: "NATIVE_EXEC_WAIT_FOR_WS_TIMEOUT"}
		}
		out, err := native.ExecAttachedEvidenceFromFinal(final)
		if err != nil || out.Exit == nil {
			return state.VerificationUncertain{Class: "EXEC_TERMINAL_EVIDENCE_UNVERIFIED"}
		}
		if session.Truncated() {
			if err := s.Store.MarkExecOutputTruncated(ctx, r.ID); err != nil {
				return state.VerificationUncertain{Class: "EXEC_TRUNCATION_UNVERIFIED"}
			}
		}
		s.captureAttachedArchive(ctx, r.ID)
		if err := s.Store.FinalizeVerifiedExec(ctx, r.ID, box, nativeID,
			state.AttachedExecPath(r.ID, "stdout"), state.AttachedExecPath(r.ID, "stderr"), *out.Exit); err != nil {
			return state.VerificationUncertain{Class: "EXEC_SQLITE_FINALIZATION_UNVERIFIED"}
		}
		return state.ErrVerifiedExecCommitted
	}
	out, err := s.submitNativeBudget(r, effect, verify, attachedExecBudget(spec.TimeoutMS))
	return &mcp.CallToolResult{}, out, err
}

func attachedExecBudget(timeoutMS int) time.Duration {
	if timeoutMS <= 0 {
		return -1
	}
	return time.Duration(timeoutMS)*time.Millisecond + 2*time.Minute
}

func (s *Service) attachedSession(opID string) *native.AttachedExec {
	if v, ok := s.attachedExecs.Load(opID); ok {
		session, _ := v.(*native.AttachedExec)
		return session
	}
	return nil
}

// abandonAttachedSession kills a still-running guest command while this
// controller still holds the WaitForWS sockets, then drops the session.
// Closing the sockets first would leave the command running without a
// verified cancel path.
func abandonAttachedSession(session *native.AttachedExec) {
	if session == nil {
		return
	}
	_ = session.Kill()
	session.Close()
}

func (s *Service) waitAttachedStop(ctx context.Context, layer, actor, opID string) error {
	session := s.attachedSession(opID)
	if session == nil {
		return state.PreDispatchError{Class: "ATTACHED_EXEC_SESSION_UNAVAILABLE"}
	}
	_ = session.Signal(15)
	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		got, err := s.Store.GetScopedOperation(ctx, layer, actor, opID)
		if err == nil && operationTerminal(got.State) {
			return nil
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(100 * time.Millisecond):
		}
	}
	_ = session.Kill()
	deadline = time.Now().Add(8 * time.Second)
	for time.Now().Before(deadline) {
		got, err := s.Store.GetScopedOperation(ctx, layer, actor, opID)
		if err == nil && operationTerminal(got.State) {
			return nil
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(200 * time.Millisecond):
		}
	}
	return errors.New("attached exec cancel unverified")
}

func (s *Service) deleteAttachedExecOutput(opID, stream string) error {
	dir, err := attachedExecDirectory(s.Store, false)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	path, err := attachedExecFile(dir, opID, stream)
	if err != nil {
		return err
	}
	if err := os.Remove(path); err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	return nil
}

func (s *Service) SweepAttachedExec(ctx context.Context, now time.Time) (int, error) {
	dir, err := attachedExecDirectory(s.Store, false)
	if errors.Is(err, os.ErrNotExist) {
		return 0, nil
	}
	if err != nil {
		return 0, err
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return 0, err
	}
	expiredBefore := now.Add(-state.ExecRetention).UnixNano()
	removed := 0
	for _, entry := range entries {
		if ctx.Err() != nil {
			return removed, ctx.Err()
		}
		name := entry.Name()
		opID, stream, ok := strings.Cut(name, ".")
		if !ok || (stream != "stdout" && stream != "stderr") || !execArchiveID.MatchString(opID) {
			return removed, errors.New("unexpected attached exec directory entry")
		}
		info, err := entry.Info()
		if err != nil || checkedAttachedFile(info) != nil {
			return removed, errors.New("unsafe attached exec directory entry")
		}
		witness, e := s.Store.ExecOutput(ctx, opID)
		switch {
		case e == nil:
			if witness.ObservedAt > expiredBefore {
				continue
			}
		case errors.Is(e, state.ErrNotFound):
			if info.ModTime().UnixNano() > expiredBefore {
				continue
			}
		default:
			return removed, e
		}
		if err := os.Remove(filepath.Join(dir, name)); err != nil {
			return removed, err
		}
		removed++
	}
	return removed, nil
}
