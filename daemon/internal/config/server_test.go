package config

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func write(t *testing.T, content string) string {
	t.Helper()
	path := filepath.Join(t.TempDir(), "daemon.toml")
	if err := os.WriteFile(path, []byte(content), 0o600); err != nil {
		t.Fatal(err)
	}
	return path
}

func TestLoadFrom_WebAddressFollowsTheAPIs(t *testing.T) {
	// daemon/README.md once told people to name [api] alone.
	for _, c := range []struct {
		file, web string
		named     bool
	}{
		{"[api]\nbase_url = \"https://api.lifepete.com\"\n", "https://lifepete.com", true},
		{"[api]\nbase_url = \"https://beats.example.com\"\n", "https://beats.example.com", true},
		{"[api]\nbase_url = \"http://localhost:7999\"\n[ui]\nbase_url = \"http://localhost:8080\"\n", "http://localhost:8080", true},
		{"[collector]\npoll_interval_sec = 5\n", "https://lifepete.com", false},
		{"[ui]\nbase_url = \"http://localhost:8080\"\n", "http://localhost:8080", false},
	} {
		cfg, err := LoadFrom(write(t, c.file))
		if err != nil {
			t.Fatal(err)
		}
		if cfg.UI.BaseURL != c.web || cfg.API.Named != c.named {
			t.Errorf("%q: web %s named %v", c.file, cfg.UI.BaseURL, cfg.API.Named)
		}
	}
}

func TestServerURL(t *testing.T) {
	for typed, want := range map[string]string{
		"https://beats.example.com/":     "https://beats.example.com",
		" http://192.168.1.4:6008 ":      "http://192.168.1.4:6008",
		"https://Example.com/beats/":     "https://example.com/beats",
		"beats.example.com":              "",
		"localhost:7999":                 "",
		"ftp://beats.example.com":        "",
		"https://":                       "",
		"https://beats.example.com/?a=b": "",
	} {
		got, err := ServerURL(typed)
		if got != want || (err == nil) != (want != "") {
			t.Errorf("%q: got %q, %v", typed, got, err)
		}
	}
}

const api, web = "https://a.example", "https://w.example"

func TestPlanServer_ChangesTheTwoAddressesAndNothingElse(t *testing.T) {
	for name, c := range map[string]struct{ before, after string }{
		"empty": {"", "[api]\nbase_url = \"" + api + "\"\n\n[ui]\nbase_url = \"" + web + "\"\n"},
		"both there": {
			"# mine\n[api] # server\n  base_url = 'http://old'\n\n[ui]\nbase_url=\"http://old\"\n\n[scoring]\ncadence_weight = 0.5 # faster\n",
			"# mine\n[api] # server\nbase_url = \"" + api + "\"\n\n[ui]\nbase_url = \"" + web + "\"\n\n[scoring]\ncadence_weight = 0.5 # faster\n",
		},
		"a table without it": {
			"[ui]\n\n[api]\nother = 1\n[collector]\npoll_interval_sec = 7",
			"[ui]\nbase_url = \"" + web + "\"\n\n[api]\nbase_url = \"" + api + "\"\nother = 1\n[collector]\npoll_interval_sec = 7",
		},
		"another table's base_url": {
			"[proxy]\nbase_url = \"http://p\"\n",
			"[proxy]\nbase_url = \"http://p\"\n\n[api]\nbase_url = \"" + api + "\"\n\n[ui]\nbase_url = \"" + web + "\"\n",
		},
	} {
		path := write(t, c.before)
		edit, err := PlanServer(path, api, web)
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if got, _ := os.ReadFile(path); string(got) != c.before {
			t.Errorf("%s: written before it was asked to", name)
		}
		if err := edit.Write(); err != nil {
			t.Fatal(err)
		}
		if got, _ := os.ReadFile(path); string(got) != c.after {
			t.Errorf("%s: got\n%s\nwant\n%s", name, got, c.after)
		}
		if info, _ := os.Stat(path); runtime.GOOS != "windows" && info.Mode().Perm() != 0o600 {
			t.Errorf("%s: mode changed to %v", name, info.Mode())
		}
	}
}

func TestPlanServer_LeavesAFileItCannotEditAlone(t *testing.T) {
	for _, content := range []string{
		"api = { base_url = \"http://old\" }\n",
		"api.base_url = \"http://old\"\n",
		"[[api]]\nbase_url = \"http://old\"\n",
		"not toml [[[",
	} {
		if _, err := PlanServer(write(t, content), api, web); err == nil {
			t.Errorf("%q: expected to be told", content)
		}
	}
}

func TestPlanServer_MakesTheFileAndItsFolder(t *testing.T) {
	path := filepath.Join(t.TempDir(), ".config", "beats", "daemon.toml")
	edit, err := PlanServer(path, api, web)
	if err != nil {
		t.Fatal(err)
	}
	if err := edit.Write(); err != nil {
		t.Fatal(err)
	}
	cfg, err := LoadFrom(path)
	if err != nil || cfg.API.BaseURL != api || cfg.UI.BaseURL != web || !cfg.API.Named {
		t.Errorf("got %+v, %v", cfg, err)
	}
	if got, _ := os.ReadFile(path); strings.HasPrefix(string(got), "\n") {
		t.Errorf("starts with an empty line: %q", got)
	}
}
