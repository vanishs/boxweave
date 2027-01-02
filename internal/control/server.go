// Package control exposes the exact S1 public MCP surface using the official SDK.
package control

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"log/slog"
	"net"
	"net/http"
	"os"
	"runtime"
	"strings"
	"sync"
	"time"

	"github.com/modelcontextprotocol/go-sdk/auth"
	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/vanishs/boxweave/internal/install"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

// privateMCPWriter applies the actor-private policy at the actual response
// commit boundary. The pinned MCP SDK writes "no-cache, no-transform" AFTER
// our handler sets headers; no-cache alone permits storage in shared caches.
// Preserve the SDK no-transform intent and keep flushing/ResponseController
// capabilities, without buffering guest output in the controller.
type privateMCPWriter struct {
	http.ResponseWriter
}

func (w *privateMCPWriter) applyPolicy() {
	w.Header().Set("Cache-Control", "private, no-store, no-cache, no-transform")
	// An SSE response may flush many times. Never append duplicate Vary
	// values on each chunk, and preserve any other SDK-supplied Vary keys.
	if !strings.Contains(strings.ToLower(strings.Join(w.Header().Values("Vary"), ",")),
		"authorization") {
		w.Header().Add("Vary", "Authorization")
	}
}

func (w *privateMCPWriter) WriteHeader(status int) {
	w.applyPolicy()
	w.ResponseWriter.WriteHeader(status)
}

func (w *privateMCPWriter) Write(p []byte) (int, error) {
	w.applyPolicy()
	return w.ResponseWriter.Write(p)
}

func (w *privateMCPWriter) Flush() {
	w.applyPolicy()
	if flusher, ok := w.ResponseWriter.(http.Flusher); ok {
		flusher.Flush()
	}
}

func (w *privateMCPWriter) Unwrap() http.ResponseWriter {
	return w.ResponseWriter
}

type Service struct {
	runtimeSamples           metricHistory
	automaticRecoveryEnabled bool
	attachedExecs            sync.Map
	attachedExecScanMu       sync.Mutex
	attachedExecScanAfter    string
	attachedExecSettleAfter  string
	reviewedDiscardInFlight  sync.Map
	reviewedDiscardCall      func(context.Context, state.RecoveryRequest, state.Receipt) (state.RecoveryRecord, error)
	reviewedProjectCall      func(context.Context, state.ProjectRepairRequest, state.Receipt) (install.ReviewedProjectRepairResult, error)
	Store                    *state.Store
	Native                   native.Reader
	BuildVersion             string
	BuildCommit              string
	Listener                 string
}

type HostStatus struct {
	Runtime                 map[string]any                `json:"runtime,omitempty"`
	GPUInventory            *native.GPUInventory          `json:"gpu_inventory,omitempty"`
	HostResources           *native.HostResourceSummary   `json:"host_resources,omitempty"`
	StageCapacityStatus     string                        `json:"stage_capacity_status"`
	StageCapacity           *state.StageCapacityReport    `json:"stage_capacity,omitempty"`
	TrackingID              string                        `json:"tracking_id"`
	Version                 string                        `json:"version"`
	Commit                  string                        `json:"commit"`
	BinarySHA256            string                        `json:"binary_sha256,omitempty"`
	GoVersion               string                        `json:"go_version"`
	SchemaVersion           int                           `json:"schema_version"`
	MCPReady                bool                          `json:"mcp_ready"`
	Native                  native.Status                 `json:"native"`
	Ready                   bool                          `json:"ready"`
	Attention               *attentionSnapshot            `json:"attention,omitempty"`
	ProjectCapacity         *state.ProjectBoxCapacity     `json:"project_capacity,omitempty"`
	AddressCapacity         *native.AddressCapacity       `json:"address_capacity,omitempty"`
	AddressRetirement       *state.IPv4RetirementStatus   `json:"address_retirement,omitempty"`
	AddressCapacityStatus   string                        `json:"address_capacity_status,omitempty"`
	ScopedIdentityCapacity  *state.ScopedIdentityCapacity `json:"scoped_identity_capacity,omitempty"`
	ScopedPeerCapacity      *state.DiagnosticPeerCapacity `json:"scoped_peer_capacity,omitempty"`
	ReadinessClass          string                        `json:"readiness_class"`
	PeerMode                string                        `json:"peer_mode"`
	Navigation              state.NextAction              `json:"next_action"`
	AddressRetirementPolicy string                        `json:"address_retirement_policy,omitempty"`
}

func newTrackingID() (string, error) {
	b := make([]byte, 16)
	if _, err := rand.Read(b); err != nil {
		return "", err
	}
	return hex.EncodeToString(b), nil
}

// Linux pins the executable of the running process even when a new
// binary replaces the installed pathname. Only cache a successful digest;
// an unavailable procfs observation is omitted and can be retried.
type executableDigestCache struct {
	mu     sync.Mutex
	digest string
}

func (c *executableDigestCache) read(open func() (*os.File, error)) string {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.digest != "" {
		return c.digest
	}
	f, err := open()
	if err != nil {
		return ""
	}
	defer f.Close()
	before, err := f.Stat()
	if err != nil || !before.Mode().IsRegular() || before.Size() <= 0 {
		return ""
	}
	h := sha256.New()
	n, err := io.Copy(h, f)
	if err != nil || n != before.Size() {
		return ""
	}
	after, err := f.Stat()
	if err != nil || !os.SameFile(before, after) || after.Size() != before.Size() || !after.ModTime().Equal(before.ModTime()) {
		return ""
	}
	c.digest = hex.EncodeToString(h.Sum(nil))
	return c.digest
}

var runningExecutableDigest executableDigestCache

func binaryDigest() string {
	return runningExecutableDigest.read(func() (*os.File, error) { return os.Open("/proc/self/exe") })
}
func (s *Service) Status(ctx context.Context) HostStatus {
	v, err := s.Store.Schema(ctx)
	out := HostStatus{Version: s.BuildVersion, Commit: s.BuildCommit, GoVersion: runtime.Version(), MCPReady: err == nil && v == state.SchemaVersion, SchemaVersion: v}
	out.Native = s.Native.Read(ctx)
	if cap, e := s.Store.ReadProjectBoxCapacity(ctx, s.Native.Project); e == nil {
		out.ProjectCapacity = &cap
	}
	out.Ready = out.MCPReady && out.Native.Ready
	out.PeerMode = "SCOPED_V2"
	out.ReadinessClass = "READY_OBSERVED"
	out.Navigation = state.NextAction{Kind: "NONE"}
	if !out.MCPReady {
		out.ReadinessClass = "CONTROLLER_LEDGER_UNVERIFIED"
		out.Navigation = state.NextAction{Kind: "LOCAL_DOCTOR_REVIEW"}
	} else if !out.Native.ServiceReady {
		out.ReadinessClass = "NATIVE_SERVICE_UNVERIFIED"
		out.Navigation = state.NextAction{Kind: "LOCAL_DOCTOR_REVIEW"}
	} else if !out.Ready {
		out.ReadinessClass = "NATIVE_PREREQUISITE_UNVERIFIED"
		out.Navigation = issuesNext()
	}
	s.observeScopedCapacity(ctx, &out)
	if cap, e := s.Store.ReadStageCapacity(ctx, s.Native.Project); e == nil {
		out.StageCapacity = &cap
		out.StageCapacityStatus = "OBSERVED"
	} else {
		out.StageCapacityStatus = "UNVERIFIED"
	}
	if out.Ready {
		holds := s.Store.ReadScopedCreateAddressHolds
		if capacity, e := s.Native.ReadCreateAddressCapacity(ctx, holds); e == nil {
			out.AddressCapacity = &capacity
			out.AddressCapacityStatus = "OBSERVED"
			if capacity.RemainingIPv4UpperBound == 0 {
				out.AddressCapacityStatus = "EXHAUSTED"
			}
		} else {
			out.AddressCapacityStatus = "UNVERIFIED"
		}
	}
	return out
}

// Scoped capacity is advisory and never credits Legacy retirement.
func (s *Service) observeScopedCapacity(ctx context.Context, out *HostStatus) {
	out.AddressRetirementPolicy = "SCOPED_RETAIN_IDENTITIES"
	if cap, e := s.Store.ReadScopedIdentityCapacity(ctx, s.Native.Project); e == nil {
		out.ScopedIdentityCapacity = &cap
	}
	if cap, e := s.Store.ReadDiagnosticPeerCapacity(ctx, s.Native.Project); e == nil {
		out.ScopedPeerCapacity = &cap
	}
}

func (s *Service) TokenVerifier(ctx context.Context, raw string, _ *http.Request) (*auth.TokenInfo, error) {
	t, err := s.Store.VerifyToken(ctx, raw)
	if err != nil {
		return nil, auth.ErrInvalidToken
	}
	return &auth.TokenInfo{UserID: t.ActorID, Expiration: t.Expires, Extra: map[string]any{"token_id": t.ID}}, nil
}
func (s *Service) Handler() http.Handler {
	server := mcp.NewServer(&mcp.Implementation{Name: "boxweave", Version: s.BuildVersion},
		&mcp.ServerOptions{Instructions: serverContinuityInstructions, SetCacheable: func(_ context.Context, _ mcp.Request, c *mcp.Cacheable) {
			// Every resource and Operation is project/actor-private and
			// status changes while work is in flight. Never cache publicly.
			c.CacheScope = "private"
			c.TTLMs = 0
		}})
	server.AddReceivingMiddleware(func(next mcp.MethodHandler) mcp.MethodHandler {
		return func(ctx context.Context, method string, req mcp.Request) (mcp.Result, error) {
			start := time.Now()
			resourceRequest := method == "resources/list" || method == "resources/templates/list" || method == "resources/read"
			if resourceRequest {
				principal, err := s.principalFromExtra(req.GetExtra())
				if err != nil || s.Store.RequireActiveTokenID(ctx, principal.TokenID) != nil {
					return nil, errors.New("UNAUTHENTICATED")
				}
			}
			result, err := next(ctx, method, req)
			if resourceRequest {
				principal, e := s.principalFromExtra(req.GetExtra())
				if e != nil || s.Store.RequireActiveTokenID(ctx, principal.TokenID) != nil {
					return nil, errors.New("UNAUTHENTICATED")
				}
			}
			if method == "tools/call" {
				s.redactToolError(ctx, req, result)
			}
			actor := "unauthenticated"
			if extra := req.GetExtra(); extra != nil && extra.TokenInfo != nil {
				// Redacted immutable credential reference, NOT token, params,
				// argv, env, guest output, prompt or private native message.
				h := sha256.Sum256([]byte(extra.TokenInfo.UserID))
				actor = hex.EncodeToString(h[:4])
			}
			outcome := "ok"
			if err != nil {
				outcome = "error"
			} else if r, ok := result.(*mcp.CallToolResult); ok && r.IsError {
				outcome = "tool_error"
			}
			slog.InfoContext(ctx, "mcp_request", "method", method,
				"actor", actor, "duration_ms", time.Since(start).Milliseconds(),
				"result", outcome)
			return result, err
		}
	})
	addStrictTool(server, &mcp.Tool{Name: "host_status", Description: "Discover the authenticated build/schema, confined Incus Project, readiness and native permissions. native.host_apparmor reports this controller process AppArmor observation; native.project_permissions reports nesting and lowlevel. attention reports bounded ledger blockers; project/address capacity includes unresolved claims, not allocation guarantees. Scoped identity/direction/history budgets warn before exhaustion. stage_capacity separates Project Artifact and controller file-stage reservations from observed storage; stage_capacity_status identifies incomplete observation. gpu_inventory reports eligible exact PCI devices with controller-visible DRM render nodes and exclusion counts, not reserved hardware or workload proof. host_resources is a redacted CPU/memory/disk/NIC summary of this controller host; nested controllers may observe the outer host. runtime samples controller-visible Linux CPU, memory, pressure, IO, thermal and watchdog state. Rates require repeated calls. Serials, MACs, UUIDs, WWNs and firmware serials are omitted. No foreign inventory.", Annotations: readToolAnnotations()},
		func(ctx context.Context, req *mcp.CallToolRequest, _ struct{}) (*mcp.CallToolResult, HostStatus, error) {
			principal, err := s.requestPrincipal(req)
			if err != nil {
				return nil, HostStatus{}, err
			}
			// Request-specific actor comes only from req.Extra.TokenInfo.
			result := s.Status(ctx)
			gpu, resources := s.Native.ReadHostInventory(ctx)
			result.GPUInventory = &gpu
			result.HostResources = &resources
			result.Runtime = hostRuntime("/", &s.runtimeSamples)
			id, err := newTrackingID()
			if err != nil {
				return nil, HostStatus{}, errors.New("TRACKING_UNAVAILABLE")
			}
			result.TrackingID = id
			result.BinarySHA256 = binaryDigest()
			attention := s.readAttention(ctx, principal, "")
			result.Attention = &attention
			if result.Ready && (len(attention.Items) > 0 || attention.Coverage == "UNAVAILABLE") {
				result.Navigation = attention.NextAction
			}
			if result.CapacityNeedsReview() && result.Navigation.Kind == "NONE" {
				result.Navigation = state.NextAction{Kind: "REVIEW_CAPACITY"}
			}
			return privateReadReply(ctx, s, principal.TokenID, result)
		})
	s.registerOperationReadTools(server)
	s.registerRecoveryTool(server)
	s.registerActivityTools(server)
	s.registerForwardTools(server)
	s.registerBoxTools(server)
	s.registerBoxLogTool(server)
	s.registerEnvironmentTools(server)
	s.registerVolumeTools(server)
	s.registerArtifactTools(server)
	s.registerArchiveChildTools(server)
	s.registerReadinessTool(server)
	s.registerPeerTools(server)
	s.registerFileTools(server)
	s.registerFileTransfer(server)
	s.registerFileSearch(server)
	s.registerFileResources(server)
	s.registerOperationOutputCancel(server)
	sdk := mcp.NewStreamableHTTPHandler(func(_ *http.Request) *mcp.Server { return server },
		&mcp.StreamableHTTPOptions{Stateless: true, JSONResponse: true, PropagateRequestCancellation: false})
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		release, err := install.AcquireForwardRequest()
		if err != nil {
			http.Error(w, "FORWARD_UPGRADE_IN_PROGRESS", http.StatusServiceUnavailable)
			return
		}
		done := make(chan struct{})
		defer func() { release(); close(done) }()
		r = r.WithContext(context.WithValue(r.Context(), reviewedRequestDoneKey{}, (<-chan struct{})(done)))
		if install.CheckOfflineRetirementFence() != nil {
			http.Error(w, "OFFLINE_RETIREMENT_IN_PROGRESS", http.StatusServiceUnavailable)
			return
		}
		if install.CheckScopedDrainFence() != nil {
			http.Error(w, "SCOPED_DRAIN_IN_PROGRESS", http.StatusServiceUnavailable)
			return
		}

		w = &privateMCPWriter{ResponseWriter: w}
		cfg := state.OAuthSettings{}
		if s.Store != nil {
			var err error
			cfg, err = s.Store.OAuthConfig(r.Context())
			if err != nil {
				http.Error(w, "authorization state unavailable", http.StatusServiceUnavailable)
				return
			}
		}
		// The caller controls neither issuer nor resource identity. Only an
		// exact host configured by a host-local actor can traverse the public
		// route; arbitrary forwarded-proxy headers are deliberately ignored.
		h, _, splitErr := net.SplitHostPort(r.Host)
		local := splitErr == nil && (h == "127.0.0.1" || h == "localhost")
		public := cfg.Enabled && r.Host == strings.TrimPrefix(cfg.Origin, "https://")
		if !local && !public {
			http.Error(w, "invalid Host", http.StatusForbidden)
			return
		}
		if orig := r.Header.Get("Origin"); orig != "" && (orig == "null" || !cfg.Enabled || orig != cfg.Origin) {
			http.Error(w, "invalid Origin", http.StatusForbidden)
			return
		}
		if r.URL.Path != "/mcp" {
			s.oauthRoute(w, r, cfg)
			return
		}
		// Fail closed even for an unconfigured test/local handler; an empty
		// store must never reach typed tools or silently allow anonymous MCP.
		if s.Store == nil {
			http.Error(w, "no bearer token", http.StatusUnauthorized)
			return
		}
		var opts *auth.RequireBearerTokenOptions
		if cfg.Enabled {
			opts = &auth.RequireBearerTokenOptions{ResourceMetadataURL: oauthMetadataURL(cfg.Origin)}
		}
		// The official SDK performs a second localhost Host safety check.
		// After *independently* checking exact public authority and origin,
		// give the SDK its private upstream Host, not any Forwarded header.
		upstream := r.Clone(r.Context())
		upstream.Host = s.Listener
		auth.RequireBearerToken(s.TokenVerifier, opts)(sdk).ServeHTTP(w, upstream)
	})
}
func (s *Service) ListenAndServe() error {
	if s.Store == nil || s.Listener == "" {
		return errors.New("service unconfigured")
	}
	h, p, err := net.SplitHostPort(s.Listener)
	if err != nil || h != "127.0.0.1" || p == "" {
		return errors.New("MCP listener must bind 127.0.0.1")
	}
	if os.Geteuid() == 0 {
		return errors.New("refusing to run MCP service as root")
	}
	s.automaticRecoveryEnabled = true
	s.persistRestartedAttachedExecEvidence()
	server := &http.Server{Addr: s.Listener, Handler: s.Handler(), ReadHeaderTimeout: 5 * time.Second, IdleTimeout: 60 * time.Second, MaxHeaderBytes: 1 << 16}
	gcCtx, gcCancel := context.WithCancel(context.Background())
	defer gcCancel()
	go s.execGCLoop(gcCtx)
	go s.automaticRecoveryLoop(gcCtx)
	go s.watchRestartedAttachedExecEvidence(gcCtx)
	return server.ListenAndServe()
}

// Advisory capacity navigation never grants allocation or recovery authority.
func (s HostStatus) CapacityNeedsReview() bool {
	low := func(v string) bool { return v == "LOW" || v == "EXHAUSTED" || v == "OVER_LIMIT" || v == "UNVERIFIED" }
	if s.StageCapacityStatus == "UNVERIFIED" {
		return true
	}
	if c := s.StageCapacity; c != nil {
		for _, v := range []state.StageCapacity{c.Artifacts, c.FileTransfers} {
			if low(v.FilesystemStatus) || v.ReservedBytes >= v.MaxBytes || v.ReservedObjects >= v.MaxObjects {
				return true
			}
		}
	}
	return s.AddressCapacityStatus == "EXHAUSTED" || s.AddressCapacity != nil && low(s.AddressCapacity.Level) || s.ProjectCapacity != nil && low(s.ProjectCapacity.Level) || s.ScopedIdentityCapacity != nil && low(s.ScopedIdentityCapacity.Level) || s.ScopedPeerCapacity != nil && (low(s.ScopedPeerCapacity.DirectionLevel) || low(s.ScopedPeerCapacity.GrantHistoryLevel))
}
