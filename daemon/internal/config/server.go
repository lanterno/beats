package config

import (
	"errors"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"strings"

	"github.com/BurntSushi/toml"
)

// lifepete.com, the one server whose API and web app have different addresses.
const (
	HostedAPI = "https://api.lifepete.com"
	HostedWeb = "https://lifepete.com"
)

// Addresses returns where the API and the web app of a server are. A server of
// one's own has one address for both.
func Addresses(server string) (api, web string) {
	if server == HostedAPI || server == HostedWeb {
		return HostedAPI, HostedWeb
	}
	return server, server
}

// ServerURL reads an address as somebody typed it: http or https, a host, and
// no trailing slash.
func ServerURL(typed string) (string, error) {
	u, err := url.Parse(strings.TrimSpace(typed))
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Hostname() == "" ||
		u.User != nil || u.RawQuery != "" || u.Fragment != "" {
		return "", fmt.Errorf("%q is no server address: it looks like https://beats.example.com", typed)
	}
	u.Host = strings.ToLower(u.Host)
	u.Path = strings.TrimRight(u.Path, "/")
	return u.String(), nil
}

// ServerEdit is daemon.toml with both addresses set, ready to be written.
type ServerEdit struct {
	path string
	text string
	mode os.FileMode
}

// PlanServer works out daemon.toml with both addresses in it and everything
// else, comments included, as it was. It fails before anything is written if the
// file cannot be read or says the address in a way this does not know.
func PlanServer(path, api, web string) (*ServerEdit, error) {
	if path == "" {
		return nil, errors.New("no home folder to keep the server's address in")
	}
	edit := &ServerEdit{path: path, mode: 0o644}
	var before map[string]any
	if info, err := os.Stat(path); err == nil {
		data, err := os.ReadFile(path)
		if err != nil {
			return nil, err
		}
		edit.text, edit.mode = string(data), info.Mode().Perm()
		if err := toml.Unmarshal(data, &before); err != nil {
			return nil, fmt.Errorf("%s: %w", path, err)
		}
	} else if !os.IsNotExist(err) {
		return nil, err
	}
	edit.text = setBaseURL(edit.text, "api", api)
	edit.text = setBaseURL(edit.text, "ui", web)

	// Read back: both are there, and nothing else has moved.
	want := map[string]any{"api": map[string]any{}, "ui": map[string]any{}}
	for k, v := range before {
		want[k] = v
	}
	var after map[string]any
	apiTable, ok1 := want["api"].(map[string]any)
	uiTable, ok2 := want["ui"].(map[string]any)
	if ok1 && ok2 {
		apiTable["base_url"], uiTable["base_url"] = api, web
	}
	if err := toml.Unmarshal([]byte(edit.text), &after); err != nil || !reflect.DeepEqual(want, after) {
		return nil, fmt.Errorf(
			"can't change the address in %s: write base_url = %q under [api] and base_url = %q under [ui] yourself",
			path, api, web)
	}
	return edit, nil
}

// Write puts the edit on disk, through a link if the file is one.
func (e *ServerEdit) Write() error {
	if err := os.MkdirAll(filepath.Dir(e.path), 0o755); err != nil {
		return err
	}
	return os.WriteFile(e.path, []byte(e.text), e.mode)
}

var (
	tableHeader = regexp.MustCompile(`^\s*\[\s*([^\[\]]+?)\s*\]\s*(#.*)?\r?$`)
	baseURLLine = regexp.MustCompile(`^\s*base_url\s*=`)
)

// setBaseURL sets base_url in one table of a TOML text, line by line.
func setBaseURL(text, table, address string) string {
	line := fmt.Sprintf("base_url = %q", address)
	lines := strings.Split(text, "\n")
	header, inside := -1, false
	for i, l := range lines {
		if m := tableHeader.FindStringSubmatch(l); m != nil {
			inside = m[1] == table
			if inside {
				header = i
			}
			continue
		}
		if inside && baseURLLine.MatchString(l) {
			lines[i] = line
			return strings.Join(lines, "\n")
		}
	}
	if header >= 0 {
		lines[header] += "\n" + line
		return strings.Join(lines, "\n")
	}
	if text != "" {
		text = strings.TrimRight(text, "\n") + "\n\n"
	}
	return text + "[" + table + "]\n" + line + "\n"
}
