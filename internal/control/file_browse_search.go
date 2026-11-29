package control

import (
	"context"
	"encoding/json"
	"regexp"
	"sort"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

type fileSearchInput struct {
	Mode  string `json:"mode"`
	BoxID string `json:"box_id"`
	Path  string `json:"path"`
	Query string `json:"query"`
	Depth int    `json:"depth,omitempty"`
	Limit int    `json:"limit,omitempty"`
}
type fileWalk struct {
	q                     fileWorkflowScope
	ctx                   context.Context
	root                  string
	depth, limit, covered int
	bytes                 int64
	wire                  int
	reason                string
	rows                  []workflowMap
	links                 []*mcp.ResourceLink
}

func (w *fileWalk) stop(reason string) {
	if w.reason == "" {
		w.reason = reason
	}
}
func (w *fileWalk) walk(dir string, depth int, visit func(string, string, native.GuestFileMetadata) bool) bool {
	if w.ctx.Err() != nil {
		w.stop("time_budget")
		return false
	}
	if w.covered >= native.MaxGuestFileEntries {
		w.stop("entry_budget")
		return false
	}
	obs, e := w.q.svc.Native.ScanGuestDirectory(w.ctx, w.q.box.Name, w.q.box.UUID, dir, native.MaxGuestFileEntries-w.covered)
	if e != nil {
		w.stop("directory_unavailable")
		return false
	}
	w.covered += obs.CoveredEntries
	if !obs.Complete {
		w.stop(obs.IncompleteReason)
	}
	for _, m := range obs.Entries {
		full := dir + "/" + m.Name
		if !validWorkflowPath(full) {
			w.stop("invalid_path")
			continue
		}
		rel := strings.TrimPrefix(full, w.root+"/")
		if !visit(full, rel, m) {
			return false
		}
		if m.Type == "directory" {
			if depth >= w.depth {
				w.stop("depth_budget")
				continue
			}
			if !w.walk(full, depth+1, visit) {
				return false
			}
		}
	}
	return true
}
func (w *fileWalk) appendRow(row workflowMap, link *mcp.ResourceLink) bool {
	if len(w.rows) >= w.limit {
		w.stop("result_budget")
		return false
	}
	// Conservative encoded-wire accounting includes duplicated JSON text
	// and typed links. Stop with honest incomplete coverage before overflow.
	raw, e := json.Marshal(row)
	if e != nil {
		w.stop("response_encoding")
		return false
	}
	quoted, e := json.Marshal(string(raw))
	if e != nil {
		w.stop("response_encoding")
		return false
	}
	linkJSON, e := json.Marshal(link)
	if e != nil {
		w.stop("response_encoding")
		return false
	}
	cost := len(raw) + len(quoted) + len(linkJSON) + 16
	if cost > (512<<10)-8192-w.wire {
		w.stop("response_budget")
		return false
	}
	w.wire += cost
	w.rows = append(w.rows, row)
	if link != nil {
		w.links = append(w.links, link)
	}
	return true
}
func (w *fileWalk) finish(out workflowMap, key string) {
	sort.SliceStable(w.rows, func(i, j int) bool { return w.rows[i]["path"].(string) < w.rows[j]["path"].(string) })
	out[key] = w.rows
	out["complete"] = w.reason == ""
	out["covered_entries"] = w.covered
	out["covered_bytes"] = w.bytes
	if w.reason != "" {
		out["incomplete_reason"] = w.reason
	}
}
func (s *Service) fileBrowse(ctx context.Context, req *mcp.CallToolRequest, p RequestPrincipal, in fileListInput) (*mcp.CallToolResult, workflowMap, error) {
	if in.Mode != "batch_stat" && !validWorkflowPath(in.Path) {
		return nil, nil, state.ErrInvalid
	}
	if in.Mode == "batch_stat" {
		for _, v := range in.Paths {
			if !validWorkflowPath(v) {
				return nil, nil, state.ErrInvalid
			}
		}
	}
	parent := ctx
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	q, e := s.beginFileWorkflow(ctx, p, in.BoxID, "")
	if e != nil {
		return nil, nil, e
	}
	out, e := q.result(in.Path, in.Mode)
	if e != nil {
		return nil, nil, e
	}
	var links []*mcp.ResourceLink
	switch in.Mode {
	case "list":
		limit := in.Limit
		if limit == 0 {
			limit = 20
		}
		if len(in.Cursor) > 255 || strings.ContainsAny(in.Cursor, "/\\\x00\r\n") || in.Cursor == "." || in.Cursor == ".." {
			return nil, nil, state.ErrInvalid
		}
		obs, e := s.Native.ScanGuestDirectory(ctx, q.box.Name, q.box.UUID, in.Path, native.MaxGuestFileEntries)
		if e != nil {
			return nil, nil, e
		}
		rows := []workflowMap{}
		next := ""
		for _, m := range obs.Entries {
			if m.Name <= in.Cursor {
				continue
			}
			if len(rows) == limit {
				if obs.Complete {
					next = rows[len(rows)-1]["name"].(string)
				}
				break
			}
			row := metadataMap(m)
			row["name"] = m.Name
			rows = append(rows, row)
			if l := q.link(in.Path+"/"+m.Name, m); l != nil {
				links = append(links, l)
			}
		}
		out["entries"] = rows
		out["covered_entries"] = obs.CoveredEntries
		out["complete"] = obs.Complete && next == ""
		if next != "" {
			out["next_cursor"] = next
			out["incomplete_reason"] = "result_budget"
		} else if !obs.Complete {
			out["incomplete_reason"] = obs.IncompleteReason
		}
	case "stat":
		m, e := s.Native.StatGuestFile(ctx, q.box.Name, q.box.UUID, in.Path)
		if e != nil {
			return nil, nil, e
		}
		out["metadata"] = metadataMap(m)
		out["complete"] = true
		if l := q.link(in.Path, m); l != nil {
			links = append(links, l)
		}
	case "batch_stat":
		rows := make([]workflowMap, 0, len(in.Paths))
		complete := true
		for _, v := range in.Paths {
			m, e := s.Native.StatGuestFile(ctx, q.box.Name, q.box.UUID, v)
			if e != nil {
				rows = append(rows, workflowMap{"path": v, "complete": false, "error": "FILE_UNAVAILABLE"})
				complete = false
				continue
			}
			rows = append(rows, workflowMap{"path": v, "metadata": metadataMap(m), "complete": true})
			if l := q.link(v, m); l != nil {
				links = append(links, l)
			}
		}
		out["items"] = rows
		out["complete"] = complete
	case "tree":
		d, l := in.Depth, in.Limit
		if d == 0 {
			d = 3
		}
		if l == 0 {
			l = 50
		}
		w := fileWalk{q: q, ctx: ctx, root: in.Path, depth: d, limit: l, rows: []workflowMap{}}
		w.walk(in.Path, 1, func(full, rel string, m native.GuestFileMetadata) bool {
			return w.appendRow(workflowMap{"path": rel, "metadata": metadataMap(m)}, q.link(full, m))
		})
		w.finish(out, "entries")
		links = w.links
	default:
		return nil, nil, state.ErrInvalid
	}
	verifyCtx, stop := context.WithTimeout(parent, 5*time.Second)
	defer stop()
	if e = q.verify(verifyCtx); e != nil {
		return nil, nil, e
	}
	return workflowReply(verifyCtx, s, req, p, out, links)
}

func (s *Service) registerFileSearch(server *mcp.Server) {
	addStrictTool(server, &mcp.Tool{Name: "box_file_search", Description: "Search owned Guest files by literal filename, literal UTF-8 text line or Go RE2 regex. Bounded depth, entries, bytes and result coverage; incomplete is not zero-match proof. No symlink traversal.", Annotations: readToolAnnotations()}, s.searchFile)
}
func (s *Service) searchFile(ctx context.Context, req *mcp.CallToolRequest, in fileSearchInput) (*mcp.CallToolResult, workflowMap, error) {
	p, e := s.requestPrincipal(req)
	if e != nil {
		return nil, nil, e
	}
	if !validWorkflowPath(in.Path) || in.Query == "" || len(in.Query) > 512 || !utf8.ValidString(in.Query) {
		return nil, nil, state.ErrInvalid
	}
	var match func(string) bool
	switch in.Mode {
	case "filename", "text":
		match = func(s string) bool { return strings.Contains(s, in.Query) }
	case "regex":
		re, e := regexp.Compile(in.Query)
		if e != nil {
			return nil, nil, state.ErrInvalid
		}
		match = re.MatchString
	default:
		return nil, nil, state.ErrInvalid
	}
	parent := ctx
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	q, e := s.beginFileWorkflow(ctx, p, in.BoxID, "")
	if e != nil {
		return nil, nil, e
	}
	out, e := q.result(in.Path, in.Mode)
	if e != nil {
		return nil, nil, e
	}
	d, l := in.Depth, in.Limit
	if d == 0 {
		d = 16
	}
	if l == 0 {
		l = 20
	}
	w := fileWalk{q: q, ctx: ctx, root: in.Path, depth: d, limit: l, rows: []workflowMap{}}
	returned := 0
	w.walk(in.Path, 1, func(full, rel string, m native.GuestFileMetadata) bool {
		if in.Mode == "filename" {
			if match(m.Name) {
				return w.appendRow(workflowMap{"path": rel, "metadata": metadataMap(m)}, q.link(full, m))
			}
			return true
		}
		if m.Type != "file" {
			return true
		}
		budget := native.MaxGuestScanBytes - w.bytes
		if budget <= 0 {
			w.stop("byte_budget")
			return false
		}
		badText := false
		startRows, startLinks, startWire, startReturned := len(w.rows), len(w.links), w.wire, returned
		_, covered, _, complete, reason, err := s.Native.VisitGuestLines(ctx, q.box.Name, q.box.UUID, full, budget, func(n int64, b []byte) bool {
			if !utf8.Valid(b) {
				badText = true
				return false
			}
			if !match(string(b)) {
				return true
			}
			if len(b) > native.MaxGuestFileBytes-returned {
				w.stop("result_byte_budget")
				return false
			}
			if !w.appendRow(workflowMap{"path": rel, "line": n, "text": string(b)}, q.link(full, m)) {
				return false
			}
			returned += len(b)
			return true
		})
		if err != nil {
			w.rows = w.rows[:startRows]
			w.links = w.links[:startLinks]
			w.wire = startWire
			returned = startReturned
			w.stop("file_unavailable")
			return false
		}
		w.bytes += covered
		if badText {
			w.stop("invalid_utf8")
			return false
		}
		if !complete {
			w.stop(reason)
			return false
		}
		return true
	})
	w.finish(out, "matches")
	verifyCtx, stop := context.WithTimeout(parent, 5*time.Second)
	defer stop()
	if e = q.verify(verifyCtx); e != nil {
		return nil, nil, e
	}
	return workflowReply(verifyCtx, s, req, p, out, w.links)
}
