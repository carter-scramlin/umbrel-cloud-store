package main

import (
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
)

func TestCarterCloudMCPOptIn(t *testing.T) {
	server := &Server{}
	next := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusNoContent)
	})
	check := func(path string, want int) {
		t.Helper()
		handler := server.carterMCP(next)
		w := httptest.NewRecorder()
		handler.ServeHTTP(w, httptest.NewRequest(http.MethodPost, path, nil))
		if w.Code != want {
			t.Fatalf("%s: HTTP %d, want %d", path, w.Code, want)
		}
	}
	// A generic upstream invocation without the CarterCloud setting leaves
	// upstream's own authenticated native MCP route untouched.
	t.Setenv("PANCAKE_MCP_TOKEN", "")
	if err := os.Unsetenv("PANCAKE_MCP_TOKEN"); err != nil {
		t.Fatal(err)
	}
	check("/mcp", http.StatusNoContent)
	// CarterCloud Compose deliberately always supplies this variable.
	// Empty or invalid tokens must not silently enable native MCP.
	for _, invalid := range []string{"", "too-short"} {
		t.Setenv("PANCAKE_MCP_TOKEN", invalid)
		check("/mcp", http.StatusForbidden)
		check("/mcp/models", http.StatusForbidden)
		check("/api/healthz", http.StatusNoContent)
	}
}
