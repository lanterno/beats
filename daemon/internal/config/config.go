// Package config handles daemon configuration from ~/.config/beats/daemon.toml.
package config

import (
	"os"
	"path/filepath"

	"github.com/BurntSushi/toml"
)

// Config is the top-level daemon configuration.
type Config struct {
	API       APIConfig       `toml:"api"`
	UI        UIConfig        `toml:"ui"`
	Collector CollectorConfig `toml:"collector"`
	Scoring   ScoringConfig   `toml:"scoring"`
}

// APIConfig holds API connection settings.
type APIConfig struct {
	BaseURL     string `toml:"base_url"`
	DeviceToken string `toml:"-"` // Set at runtime from keychain, not config file
	// Named reports whether the file says BaseURL, rather than the default.
	// `beatsd pair` writes it, so a stored token beside an unnamed server was
	// paired before v0.10.0, with some server this version cannot know.
	Named bool `toml:"-"`
}

// UIConfig holds the web UI URL — used by `beatsd open` to deep-link
// the analytics page in the system browser. Distinct from API.BaseURL
// because deployments commonly host the API and the SPA on different
// hosts (api.example.com vs app.example.com).
type UIConfig struct {
	BaseURL string `toml:"base_url"`
}

// CollectorConfig controls signal collection timing.
type CollectorConfig struct {
	PollIntervalSec  int `toml:"poll_interval_sec"`  // How often to sample (default 5s)
	FlushIntervalSec int `toml:"flush_interval_sec"` // How often to compute + send a FlowWindow (default 60s)
}

// ScoringConfig tunes the flow-score formula. All values default to the
// shipped ones — a stock daemon.toml without a [scoring] section runs
// identically to before this section was introduced. Lifted from
// constants in collector/scorer.go because tuning these for individual
// users (e.g. higher idle threshold for editors that pause typing
// during long compiles) shouldn't require a recompile.
//
// The three weights MUST sum to ~1.0 — the formula clamps the final
// score to [0,1] so weights summing higher just compress the scale.
// Values are documented at their definition site (scorer.go).
type ScoringConfig struct {
	CadenceWeight    float64 `toml:"cadence_weight"`     // default 0.4
	CoherenceWeight  float64 `toml:"coherence_weight"`   // default 0.4
	CategoryWeight   float64 `toml:"category_weight"`    // default 0.2
	IdleThresholdSec float64 `toml:"idle_threshold_sec"` // default 30
}

// DefaultConfig returns a Config that talks to lifepete.com.
func DefaultConfig() *Config {
	return &Config{
		API: APIConfig{
			BaseURL: HostedAPI,
		},
		UI: UIConfig{
			BaseURL: HostedWeb,
		},
		Collector: CollectorConfig{
			PollIntervalSec:  5,
			FlushIntervalSec: 60,
		},
		Scoring: ScoringConfig{
			CadenceWeight:    0.4,
			CoherenceWeight:  0.4,
			CategoryWeight:   0.2,
			IdleThresholdSec: 30,
		},
	}
}

// ConfigPath returns the default path to the daemon config file.
func ConfigPath() string {
	home, err := os.UserHomeDir()
	if err != nil {
		return ""
	}
	return filepath.Join(home, ".config", "beats", "daemon.toml")
}

// Load reads the daemon config from disk. If the file does not exist,
// it returns DefaultConfig without error (first-run before pairing).
func Load() (*Config, error) {
	return LoadFrom(ConfigPath())
}

// LoadFrom reads config from a specific path.
func LoadFrom(path string) (*Config, error) {
	cfg := DefaultConfig()
	hosted := *cfg

	data, err := os.ReadFile(path)
	if err != nil {
		if os.IsNotExist(err) {
			return cfg, nil
		}
		return nil, err
	}

	cfg.API.BaseURL, cfg.UI.BaseURL = "", ""
	if err := toml.Unmarshal(data, cfg); err != nil {
		return nil, err
	}
	cfg.API.Named = cfg.API.BaseURL != ""
	if !cfg.API.Named {
		cfg.API.BaseURL = hosted.API.BaseURL
	}
	if cfg.UI.BaseURL == "" {
		_, cfg.UI.BaseURL = Addresses(cfg.API.BaseURL)
	}

	return cfg, nil
}
