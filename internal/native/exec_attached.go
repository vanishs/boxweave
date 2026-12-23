package native

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"os"
	"sync"
	"time"

	"github.com/gorilla/websocket"
	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

// AttachedExec holds the WaitForWS sockets for one non-interactive command.
// Secrets stay in this process; callers never receive them.
type AttachedExec struct {
	NativeID string
	op       incus.Operation
	done     chan bool
	mu       sync.Mutex
	control  *websocket.Conn
	stdout   *cappedFile
	stderr   *cappedFile
}

type cappedFile struct {
	f         *os.File
	n, cap    int64
	truncated bool
}

func (c *cappedFile) Write(p []byte) (int, error) {
	if c == nil || c.f == nil {
		return 0, io.ErrClosedPipe
	}
	if c.n >= c.cap {
		c.truncated = true
		return len(p), nil
	}
	remain := c.cap - c.n
	if int64(len(p)) > remain {
		if _, err := c.f.Write(p[:remain]); err != nil {
			return 0, err
		}
		c.n = c.cap
		c.truncated = true
		return len(p), nil
	}
	n, err := c.f.Write(p)
	c.n += int64(n)
	return n, err
}

func (c *cappedFile) Close() error {
	if c == nil || c.f == nil {
		return nil
	}
	err := c.f.Sync()
	if closeErr := c.f.Close(); err == nil {
		err = closeErr
	}
	c.f = nil
	return err
}

func openAttachedOutput(path string) (*cappedFile, error) {
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_EXCL, 0600)
	if err != nil {
		return nil, err
	}
	return &cappedFile{f: f, cap: MaxRecordedOutputBytes}, nil
}

// StartAttachedExec starts a non-interactive WaitForWS command. stdin is
// closed immediately. stdout/stderr are written to the supplied private files.
func (r Reader) StartAttachedExec(ctx context.Context, name, uuid string, spec ExecSpec, stdoutPath, stderrPath string) (*AttachedExec, error) {
	c, inst, _, err := r.confinedExactBox(ctx, name, uuid)
	if err != nil {
		return nil, err
	}
	if inst.Status != "Running" && inst.Status != "Ready" {
		return nil, ErrNativeUnsupported
	}
	if field, _ := ExecInputIssue(spec); field != "" {
		return nil, ErrNativeUnsupported
	}
	argv, err := boundedGuestCommand(spec)
	if err != nil {
		return nil, err
	}
	stdout, err := openAttachedOutput(stdoutPath)
	if err != nil {
		return nil, err
	}
	stderr, err := openAttachedOutput(stderrPath)
	if err != nil {
		_ = stdout.Close()
		_ = os.Remove(stdoutPath)
		return nil, err
	}
	session := &AttachedExec{done: make(chan bool), stdout: stdout, stderr: stderr}
	args := &incus.InstanceExecArgs{
		Stdin:    bytes.NewReader(nil),
		Stdout:   stdout,
		Stderr:   stderr,
		DataDone: session.done,
		Control: func(conn *websocket.Conn) {
			session.mu.Lock()
			session.control = conn
			session.mu.Unlock()
		},
	}
	op, err := c.ExecInstance(name, api.InstanceExecPost{
		Command: argv, Cwd: spec.Cwd, User: spec.UID, Group: spec.GID,
		Environment: spec.Environment, RecordOutput: false, WaitForWS: true, Interactive: false,
	}, args)
	if err != nil {
		session.Close()
		_ = os.Remove(stdoutPath)
		_ = os.Remove(stderrPath)
		return nil, err
	}
	session.op = op
	id := op.Get().ID
	if id == "" {
		_ = session.Kill()
		session.Close()
		return nil, ErrUnverified
	}
	session.NativeID = id
	return session, nil
}

func (s *AttachedExec) Wait(ctx context.Context) (*api.Operation, error) {
	if s == nil || s.op == nil {
		return nil, ErrUnverified
	}
	select {
	case <-ctx.Done():
		return nil, ctx.Err()
	case <-s.done:
	}
	if err := s.op.WaitContext(ctx); err != nil {
		return nil, err
	}
	current := s.op.Get()
	_ = s.stdout.Close()
	_ = s.stderr.Close()
	return &current, nil
}

func (s *AttachedExec) Signal(sig int) error {
	if s == nil {
		return ErrUnverified
	}
	deadline := time.Now().Add(2 * time.Second)
	for {
		s.mu.Lock()
		conn := s.control
		s.mu.Unlock()
		if conn != nil {
			payload, err := json.Marshal(api.InstanceExecControl{Command: "signal", Signal: sig})
			if err != nil {
				return err
			}
			return conn.WriteMessage(websocket.TextMessage, payload)
		}
		if time.Now().After(deadline) {
			return ErrUnverified
		}
		time.Sleep(50 * time.Millisecond)
	}
}

func (s *AttachedExec) Kill() error {
	if s == nil || s.op == nil {
		return ErrUnverified
	}
	if err := s.Signal(9); err == nil {
		return nil
	}
	return s.op.Cancel()
}

func (s *AttachedExec) Truncated() bool {
	return s != nil && ((s.stdout != nil && s.stdout.truncated) || (s.stderr != nil && s.stderr.truncated))
}

func (s *AttachedExec) Close() {
	if s == nil {
		return
	}
	_ = s.stdout.Close()
	_ = s.stderr.Close()
	s.mu.Lock()
	if s.control != nil {
		_ = s.control.Close()
		s.control = nil
	}
	s.mu.Unlock()
}

func execReturnCode(op *api.Operation) (*int, error) {
	exit, ok := op.Metadata["return"]
	if !ok {
		return nil, ErrUnverified
	}
	switch v := exit.(type) {
	case float64:
		if v < -2147483648 || v > 2147483647 || float64(int(v)) != v {
			return nil, ErrUnverified
		}
		e := int(v)
		return &e, nil
	case int:
		if int64(v) < -2147483648 || int64(v) > 2147483647 {
			return nil, ErrUnverified
		}
		e := v
		return &e, nil
	default:
		return nil, ErrUnverified
	}
}

// ExecAttachedEvidenceFromFinal accepts WaitForWS terminal metadata, which
// typically contains only the guest return code.
func ExecAttachedEvidenceFromFinal(op *api.Operation) (ExecEvidence, error) {
	var out ExecEvidence
	if op == nil || (op.StatusCode != api.Success && op.StatusCode != api.Failure) {
		return out, ErrUnverified
	}
	exit, err := execReturnCode(op)
	if err != nil {
		return out, err
	}
	out.Exit = exit
	if op.StatusCode == api.Failure &&
		!(*out.Exit == 126 && op.Err == "Command not executable" ||
			*out.Exit == 127 && op.Err == "Command not found" ||
			*out.Exit == 129 || *out.Exit == 137 || *out.Exit == 143 ||
			(*out.Exit >= 0 && *out.Exit <= 255)) {
		return ExecEvidence{}, ErrUnverified
	}
	return out, nil
}

func IsWaitForWSTimeout(op *api.Operation) bool {
	if op == nil || !op.StatusCode.IsFinal() {
		return false
	}
	if _, err := execReturnCode(op); err == nil {
		return false
	}
	return op.Err == "Timed out waiting for websockets to connect" ||
		op.Err == "Failed to connect to unused websockets"
}
