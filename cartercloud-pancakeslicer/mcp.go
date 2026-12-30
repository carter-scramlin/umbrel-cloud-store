package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/json"
	"io"
	"mime"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"unicode"
)

const carterMCPHost = "cartercloud-pancakeslicer-mcp"
const carterMCPProtocol = "2025-11-25"

func (s *Server) carterMCP(next http.Handler) http.Handler {
	rawToken, configured := os.LookupEnv("PANCAKE_MCP_TOKEN")
	// Only CarterCloud's explicit Compose setting opts into this adapter.
	// An ordinary upstream server retains its own native MCP/auth behavior.
	// The CarterCloud package always supplies the variable, even if empty,
	// so its opt-in token requirement and narrow tool set are unchanged.
	if !configured {
		return next
	}
	token := strings.TrimSpace(rawToken)
	if len(token) < 32 {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.URL.Path == "/mcp" || r.URL.Path == "/mcp/models" {
				http.Error(w, "MCP requires PANCAKE_MCP_TOKEN", http.StatusForbidden)
				return
			}
			next.ServeHTTP(w, r)
		})
	}
	expected := sha256.Sum256([]byte("Bearer " + token))
	_, port, err := net.SplitHostPort(s.cfg.Listen)
	if err != nil || port == "0" {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.URL.Path == "/mcp" || r.URL.Path == "/mcp/models" {
				http.Error(w, "MCP backend unavailable", http.StatusServiceUnavailable)
				return
			}
			next.ServeHTTP(w, r)
		})
	}
	base := "http://" + net.JoinHostPort("127.0.0.1", port) + strings.TrimRight(s.cfg.BasePath, "/")
	backend := newClientWith(base, s.cfg.BearerToken, true)
	backend.token = s.cfg.BearerToken
	backend.http.CheckRedirect = func(_ *http.Request, _ []*http.Request) error { return http.ErrUseLastResponse }

	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/mcp" && r.URL.Path != "/mcp/models" {
			next.ServeHTTP(w, r)
			return
		}
		w.Header().Set("Cache-Control", "no-store")
		if r.Header.Get("Origin") != "" || !allowedHost(r.Host, []string{carterMCPHost, "localhost", "127.0.0.1", "::1"}) {
			http.Error(w, "MCP requires a local client and the configured Docker hostname", http.StatusForbidden)
			return
		}
		actual := sha256.Sum256([]byte(r.Header.Get("Authorization")))
		if subtle.ConstantTimeCompare(actual[:], expected[:]) != 1 {
			w.Header().Set("WWW-Authenticate", "Bearer")
			http.Error(w, "MCP bearer token required", http.StatusUnauthorized)
			return
		}
		if r.Method != http.MethodPost {
			w.Header().Set("Allow", http.MethodPost)
			w.WriteHeader(http.StatusMethodNotAllowed)
			return
		}
		contentType, _, _ := mime.ParseMediaType(r.Header.Get("Content-Type"))
		if r.URL.Path == "/mcp/models" {
			if contentType != "application/octet-stream" {
				http.Error(w, "Expected application/octet-stream", http.StatusUnsupportedMediaType)
				return
			}
			s.uploadFile(w, r)
			return
		}
		if contentType != "application/json" {
			http.Error(w, "Expected application/json", http.StatusUnsupportedMediaType)
			return
		}
		protocol := r.Header.Get("MCP-Protocol-Version")
		if protocol != "" && !carterMCPVersion(protocol) {
			http.Error(w, "Unsupported MCP protocol version", http.StatusBadRequest)
			return
		}
		var req mcpRequest
		dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 8<<20))
		if dec.Decode(&req) != nil || dec.Decode(new(any)) != io.EOF || req.JSONRPC != "2.0" || req.Method == "" {
			writeJSON(w, http.StatusBadRequest, mcpResponse{JSONRPC: "2.0", ID: json.RawMessage("null"), Error: &mcpError{Code: -32600, Message: "invalid JSON-RPC request"}})
			return
		}
		if len(req.ID) == 0 {
			w.WriteHeader(http.StatusAccepted)
			return
		}
		client := *backend
		client.ctx = r.Context()
		// Use the upstream MCP API for read tools without forwarding back to
		// our own /mcp endpoint. All custom write tools keep the old explicit
		// confirmation and LAN-only contract.
		var native *mcpServer
		names := &mcpNames{}
		connect := func(ctx context.Context) *mcpAPI {
			return &mcpAPI{ctx: ctx, base: base, token: s.cfg.BearerToken,
				transport: backend.http.Transport, names: names}
		}
		response := mcpResponse{JSONRPC: "2.0", ID: req.ID}
		switch req.Method {
		case "initialize":
			response = native.dispatch(r.Context(), connect, req)
			result := response.Result.(map[string]any)
			var in struct {
				Protocol string `json:"protocolVersion"`
			}
			_ = json.Unmarshal(req.Params, &in)
			result["protocolVersion"] = carterMCPProtocol
			if carterMCPVersion(in.Protocol) {
				result["protocolVersion"] = in.Protocol
			}
			result["capabilities"] = map[string]any{"tools": map[string]any{}}
			result["instructions"] = "Slice AD5X models with slice_model, poll get_job, and check printer_status before sending. Ask the user to confirm the printer, print start, leveling, and IFS slots before calling send_job with confirm=true. Use get_transfer to check the upload result."
		case "tools/list":
			var list struct {
				Tools []map[string]any `json:"tools"`
			}
			if json.Unmarshal(mcpToolList(false), &list) != nil {
				response.Error = &mcpError{Code: -32603, Message: "native tools unavailable"}
				break
			}
			tools := make([]any, 0)
			for _, tool := range list.Tools {
				name, _ := tool["name"].(string)
				if carterNativeTool(name) {
					tools = append(tools, tool)
				}
			}
			for _, tool := range carterMCPTools {
				tools = append(tools, tool)
			}
			response.Result = map[string]any{"tools": tools}
		case "tools/call":
			var in struct {
				Name string          `json:"name"`
				Args json.RawMessage `json:"arguments"`
			}
			if json.Unmarshal(req.Params, &in) != nil || in.Name == "" {
				response.Error = &mcpError{Code: -32602, Message: "invalid tools/call params"}
				break
			}
			switch in.Name {
			case "slice_model":
				response.Result = carterSlice(&client, in.Args)
			case "send_job":
				response.Result = s.carterSend(connect(r.Context()), &client, in.Args)
			case "get_transfer":
				var args struct {
					Job string `json:"job_id"`
				}
				if json.Unmarshal(in.Args, &args) != nil || args.Job == "" {
					response.Result = carterMCPError("job_id is required")
					break
				}
				var transfer json.RawMessage
				if _, err := client.do("GET", "/api/v1/slices/"+url.PathEscape(args.Job)+"/send", nil, nil, &transfer); err != nil {
					response.Result = carterMCPError(err.Error())
				} else {
					response.Result = mcpText(transfer)
				}
			default:
				if carterNativeTool(in.Name) {
					if in.Name == "status" || in.Name == "get_job" {
						// Preserve detailed health and job responses used by existing clients.
						var args map[string]any
						_ = json.Unmarshal(in.Args, &args)
						if args == nil {
							args = map[string]any{}
						}
						if _, ok := args["verbose"]; !ok {
							args["verbose"] = true
						}
						req.Params, _ = json.Marshal(map[string]any{"name": in.Name, "arguments": args})
					}
					response = native.dispatch(r.Context(), connect, req)
				} else {
					response.Error = &mcpError{Code: -32602, Message: "unknown tool"}
				}
			}
		case "ping":
			response = native.dispatch(r.Context(), connect, req)
		default:
			response.Error = &mcpError{Code: -32601, Message: "method not found"}
		}
		writeJSON(w, http.StatusOK, response)
	})
}

func carterMCPVersion(version string) bool {
	switch version {
	case "2025-03-26", "2025-06-18", carterMCPProtocol:
		return true
	}
	return false
}

func carterNativeTool(name string) bool {
	switch name {
	case "status", "list_printers", "list_profiles", "profile_search", "get_job", "list_jobs", "slice_inspect", "printer_status":
		return true
	}
	return false
}

type carterMCPTool struct {
	Name string `json:"name"`
	Description string `json:"description"`
	InputSchema map[string]any `json:"inputSchema"`
}

var carterMCPTools = []carterMCPTool{
	{Name: "slice_model", Description: "Slice an AD5X model using a PancakeSlicer profile. Supply model_base64 for a small model or model_sha256 returned by POST /mcp/models. Poll get_job for completion.", InputSchema: carterSchema(`{
		"model_name":{"type":"string","description":"Filename with extension, e.g. bracket.stl"},
		"model_base64":{"type":"string","description":"Base64-encoded model bytes (small files)"},
		"model_sha256":{"type":"string","description":"SHA-256 from the raw model upload"},
		"printer":{"type":"string","description":"AD5X slicer profile ID or name including nozzle size"},
		"process":{"type":"string"},
		"filaments":{"type":"array","items":{"type":"string"}},
		"plate_index":{"type":"integer","minimum":1},
		"wait_seconds":{"type":"integer","minimum":0,"maximum":55}
	}`, "model_name", "printer")},
	{Name: "send_job", Description: "Send a finished slice to a saved FlashForge LAN printer. Confirm with the user before calling. Set start=true to start the print. Poll get_transfer for the result.", InputSchema: carterSchema(`{
		"job_id":{"type":"string"},
		"printer":{"type":"string","description":"Saved printer name or ID"},
		"confirm":{"type":"boolean","const":true},
		"start":{"type":"boolean","default":false},
		"bed_leveling":{"type":"boolean","description":"Level before starting the print (default true)"},
		"flashforge_ifs":{"type":"boolean","description":"Use IFS (default automatic)"},
		"ifs_slots":{"type":"object","description":"G-code tool to physical IFS slot, e.g. {\"0\":2,\"1\":4}. Omit for automatic matching.","propertyNames":{"pattern":"^[0-3]$"},"additionalProperties":{"type":"integer","minimum":1,"maximum":4}}
	}`, "job_id", "printer", "confirm")},
	{Name: "get_transfer", Description: "Check the transfer state and result of a print sent with send_job.", InputSchema: carterSchema(`{"job_id":{"type":"string"}}`, "job_id")},
}

func carterSchema(propertiesJSON string, required ...string) map[string]any {
	return map[string]any{
		"type": "object", "properties": json.RawMessage(propertiesJSON),
		"required": required, "additionalProperties": false,
	}
}

func carterMCPError(message string) mcpCallResult {
	result := mcpText(message)
	result.IsError = true
	return result
}

func carterSlice(c *client, raw json.RawMessage) mcpCallResult {
	var in struct {
		Name      string   `json:"model_name"`
		Bytes     []byte   `json:"model_base64"`
		SHA       string   `json:"model_sha256"`
		Printer   string   `json:"printer"`
		Process   string   `json:"process"`
		Filaments []string `json:"filaments"`
		Plate     *int     `json:"plate_index"`
		Wait      *int     `json:"wait_seconds"`
	}
	if json.Unmarshal(raw, &in) != nil || in.Printer == "" || (len(in.Bytes) == 0) == (in.SHA == "") {
		return carterMCPError("printer, model_name, and exactly one model_base64 or model_sha256 are required")
	}
	if filepath.Base(in.Name) != in.Name || strings.ContainsAny(in.Name, "/\\") || strings.IndexFunc(in.Name, unicode.IsControl) >= 0 || len(in.Name) > 240 {
		return carterMCPError("model_name must be a plain filename")
	}
	switch strings.ToLower(filepath.Ext(in.Name)) {
	case ".stl", ".obj", ".3mf", ".step", ".stp", ".drc":
	default:
		return carterMCPError("unsupported model filename extension")
	}
	file := SpecFile{Name: in.Name, SHA256: in.SHA}
	if len(in.Bytes) > 0 {
		if _, err := c.do("POST", "/api/v1/files", bytes.NewReader(in.Bytes), nil, &file); err != nil {
			return carterMCPError(err.Error())
		}
	}
	if !blobDigest.MatchString(file.SHA256) {
		return carterMCPError("model_sha256 must be 64 lowercase hex characters")
	}
	spec := SliceSpec{Files: []SpecFile{file}, Printer: &ProfileRef{Name: in.Printer}, Output: "gcode", PlateIndex: in.Plate}
	if in.Process != "" {
		spec.Process = &ProfileRef{Name: in.Process}
	}
	if len(in.Filaments) > 0 {
		spec.Filaments = &FilamentRefs{}
		for _, filament := range in.Filaments {
			spec.Filaments.List = append(spec.Filaments.List, ProfileRef{Name: filament})
		}
	}
	headers := map[string]string{"Idempotency-Key": "mcp-" + randomText(12)}
	wait := 25
	if in.Wait != nil {
		wait = max(0, min(*in.Wait, 55))
	}
	if wait > 0 {
		headers["Prefer"] = "wait=" + strconv.Itoa(wait)
	}
	var view SliceView
	if _, err := c.do("POST", "/api/v1/slices", spec, headers, &view); err != nil {
		return carterMCPError(err.Error())
	}
	return mcpText(view)
}

func (s *Server) carterSend(api *mcpAPI, c *client, raw json.RawMessage) mcpCallResult {
	var in struct {
		Job      string      `json:"job_id"`
		Printer  string      `json:"printer"`
		Confirm  bool        `json:"confirm"`
		Start    bool        `json:"start"`
		Leveling *bool       `json:"bed_leveling"`
		IFS      *bool       `json:"flashforge_ifs"`
		Slots    map[int]int `json:"ifs_slots"`
	}
	if json.Unmarshal(raw, &in) != nil || in.Job == "" || in.Printer == "" || !in.Confirm {
		return carterMCPError("job_id, printer and explicit user confirmation are required")
	}
	for tool, slot := range in.Slots {
		if tool < 0 || tool > 3 || slot < 1 || slot > 4 {
			return carterMCPError("IFS tool numbers are 0–3 and physical slots are 1–4")
		}
	}
	if len(in.Slots) > 0 && in.IFS != nil && !*in.IFS {
		return carterMCPError("IFS must be enabled when manual slots are supplied")
	}
	id, err := api.printer(in.Printer)
	if err != nil {
		return carterMCPError(err.Error())
	}
	if p := s.sends.printer(id); p == nil || p.Kind != "flashforge" {
		return carterMCPError("choose a saved FlashForge LAN printer")
	}
	body := map[string]any{"printer": id, "start": in.Start}
	if in.IFS != nil {
		body["flashforge_ifs"] = *in.IFS
	}
	if len(in.Slots) > 0 {
		body["ifs_slots"], body["flashforge_ifs"] = in.Slots, true
	}
	if in.Start {
		body["bed_leveling"] = in.Leveling == nil || *in.Leveling
	}
	var out json.RawMessage
	if _, err := c.do("POST", "/api/v1/slices/"+url.PathEscape(in.Job)+"/send", body, nil, &out); err != nil {
		return carterMCPError(err.Error())
	}
	return mcpText(out)
}
