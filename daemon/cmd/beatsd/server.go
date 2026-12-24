package main

import (
	"errors"
	"fmt"
	"slices"
	"strings"

	"github.com/ahmedElghable/beats/daemon/internal/config"
	"github.com/ahmedElghable/beats/daemon/internal/pair"
)

const pairUsage = "usage: beatsd pair <code> [--server <url>] [--web <url>]"

// pairTarget is what `beatsd pair` was asked for.
type pairTarget struct {
	Code     string
	API, Web string
	FromFile bool // the address is daemon.toml's, and nobody typed it now
}

// parsePairArgs reads the arguments after `pair`. Without --server the address
// is the file's, else lifepete.com's.
func parsePairArgs(args []string, cfg *config.Config) (pairTarget, error) {
	t := pairTarget{API: cfg.API.BaseURL, Web: cfg.UI.BaseURL, FromFile: cfg.API.Named}
	var server, web string
	for i := 0; i < len(args); i++ {
		name, value, joined := strings.Cut(args[i], "=")
		switch name {
		case "--server", "--web":
			if !joined {
				if i++; i == len(args) {
					return t, fmt.Errorf("%s needs an address", name)
				}
				value = args[i]
			}
			address, err := config.ServerURL(value)
			if err != nil {
				return t, err
			}
			if name == "--server" {
				server = address
			} else {
				web = address
			}
		default:
			if strings.HasPrefix(args[i], "-") {
				return t, fmt.Errorf("unknown flag %s", args[i])
			}
			if t.Code != "" {
				return t, errors.New("one code at a time")
			}
			t.Code = args[i]
		}
	}
	if t.Code == "" {
		return t, errors.New("no pairing code given")
	}
	if server != "" {
		t.API, t.Web = config.Addresses(server)
		t.FromFile = false
	}
	if web != "" {
		t.Web = web
	}
	return t, nil
}

// usesServer reports whether a command sends something to the server or opens
// a page on it.
func usesServer(command string) bool {
	return slices.Contains([]string{
		"run", "doctor", "status", "recent", "stats", "top", "open", "start", "stop", "note",
	}, command)
}

// checkServerKnown refuses a command whose token was made by a server nobody
// can name any more. Until v0.10.0 pairing did not write the address down, and
// a daemon without one talked to localhost. Now it would talk to lifepete.com,
// and somebody who runs their own would send their days there by updating.
func checkServerKnown(cfg *config.Config, command string) error {
	if cfg.API.Named {
		return nil
	}
	token, err := pair.LoadToken()
	if err != nil && command != "open" {
		return nil // says so itself, and sends nothing without a token
	}
	if err != nil {
		return err
	}
	if token == "" {
		return nil
	}
	return errors.New(`this computer was paired by an older beatsd, which did not note with which server.
Nothing was sent. Pair it again with a new code from Settings → Daemon:
  beatsd pair <code>                  with lifepete.com
  beatsd pair <code> --server <url>   with a server of your own`)
}
