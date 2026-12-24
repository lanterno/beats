package main

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/zalando/go-keyring"

	"github.com/ahmedElghable/beats/daemon/internal/config"
	"github.com/ahmedElghable/beats/daemon/internal/pair"
)

// aMachine gives run a home folder and a keychain of its own.
func aMachine(t *testing.T, file, token string) (path string) {
	t.Helper()
	home := t.TempDir()
	t.Setenv("HOME", home)
	t.Setenv("USERPROFILE", home) // on Windows
	keyring.MockInit()
	if token != "" {
		if err := pair.StoreToken(token); err != nil {
			t.Fatal(err)
		}
	}
	path = filepath.Join(home, ".config", "beats", "daemon.toml")
	if file != "" {
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(file), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return path
}

// aServer answers a pairing, and counts whatever else it is asked.
func aServer(t *testing.T) (url string, asked *[]string) {
	t.Helper()
	asked = &[]string{}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		*asked = append(*asked, r.URL.Path)
		if r.URL.Path != "/api/device/pair/exchange" {
			w.WriteHeader(http.StatusNotFound)
			return
		}
		_, _ = w.Write([]byte(`{"device_token":"tok_new","device_id":"d1"}`))
	}))
	t.Cleanup(srv.Close)
	return srv.URL, asked
}

func TestRun_AnOldPairingSendsNothingUntilItIsPairedAgain(t *testing.T) {
	// Paired by v0.9.1 with a server on this computer, which was the default and
	// written nowhere. The default is lifepete.com now.
	for _, file := range []string{"", "[collector]\npoll_interval_sec = 5\n", "[ui]\nbase_url = \"http://localhost:8080\"\n"} {
		aMachine(t, file, "tok_old")
		for _, args := range [][]string{
			{"run"}, {"doctor"}, {"doctor", "--json"}, {"status"}, {"recent"}, {"stats"}, {"top"},
			{"open", "--print", "--repo", "/secret"}, {"start", "acme"}, {"stop"}, {"note", "hi"},
		} {
			code, stdout, stderr := captureStd(t, func() int { return run(args) })
			if code != 1 || !strings.Contains(stderr, "beatsd pair <code> --server <url>") || stdout != "" {
				t.Errorf("%v with %q: exit %d, stdout %q, stderr %q", args, file, code, stdout, stderr)
			}
		}
		if code, _, _ := captureStd(t, func() int { return run([]string{"config"}) }); code != 0 {
			t.Errorf("config needs no server, got exit %d", code)
		}
	}
}

func TestRun_PairWritesTheServerDown(t *testing.T) {
	server, asked := aServer(t)
	path := aMachine(t, "# mine\n[collector]\npoll_interval_sec = 7\n", "tok_old")
	code, _, stderr := captureStd(t, func() int { return run([]string{"pair", "ABC123", "--server", server + "/"}) })
	if code != 0 {
		t.Fatalf("exit %d: %s", code, stderr)
	}
	cfg, err := config.LoadFrom(path)
	if err != nil || cfg.API.BaseURL != server || cfg.UI.BaseURL != server || cfg.Collector.PollIntervalSec != 7 {
		t.Errorf("got %+v, %v", cfg, err)
	}
	if token, _ := pair.LoadToken(); token != "tok_new" {
		t.Errorf("token %q", token)
	}

	// A new code without an address goes to the same server.
	*asked = nil
	if code, _, stderr := captureStd(t, func() int { return run([]string{"pair", "DEF456"}) }); code != 0 || len(*asked) != 1 {
		t.Errorf("exit %d, asked %v: %s", code, *asked, stderr)
	}
}

func TestRun_PairSpendsNoCodeItCannotKeepTheServerOf(t *testing.T) {
	server, asked := aServer(t)
	aMachine(t, "api = { base_url = \"http://old\" }\n", "tok_old")
	code, _, _ := captureStd(t, func() int { return run([]string{"pair", "ABC123", "--server", server}) })
	if token, _ := pair.LoadToken(); code != 1 || len(*asked) != 0 || token != "tok_old" {
		t.Errorf("exit %d, asked %v, token %q", code, *asked, token)
	}
}

func TestParsePairArgs(t *testing.T) {
	fresh := config.DefaultConfig()
	mine := config.DefaultConfig()
	mine.API.BaseURL, mine.UI.BaseURL, mine.API.Named = "https://mine", "https://mine", true
	for _, c := range []struct {
		args     string
		cfg      *config.Config
		api, web string // empty: refused
	}{
		{"ABC123", fresh, "https://api.lifepete.com", "https://lifepete.com"},
		{"ABC123", mine, "https://mine", "https://mine"},
		{"ABC123 --server https://lifepete.com", mine, "https://api.lifepete.com", "https://lifepete.com"},
		{"--server=http://localhost:7999 --web http://localhost:8080 ABC123", fresh, "http://localhost:7999", "http://localhost:8080"},
		{"", fresh, "", ""},
		{"ABC123 DEF456", fresh, "", ""},
		{"ABC123 --server", fresh, "", ""},
		{"ABC123 --server mine", fresh, "", ""},
		{"ABC123 --sever https://mine", fresh, "", ""},
	} {
		got, err := parsePairArgs(strings.Fields(c.args), c.cfg)
		if c.api == "" {
			if err == nil {
				t.Errorf("%q: expected a refusal, got %+v", c.args, got)
			}
			continue
		}
		if err != nil || got.Code != "ABC123" || got.API != c.api || got.Web != c.web {
			t.Errorf("%q: got %+v, %v", c.args, got, err)
		}
	}
}
