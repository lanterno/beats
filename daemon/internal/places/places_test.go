package places

import (
	"slices"
	"testing"

	"github.com/ahmedElghable/beats/daemon/internal/client"
)

// The cases are those of the API's test_project_places.py.

func names(projects []client.Project) []string {
	var out []string
	for _, p := range projects {
		out = append(out, p.Name)
	}
	return out
}

func TestFind_AFolderIsItsOwnAndEverythingUnderIt(t *testing.T) {
	for _, c := range []struct {
		listed, asked string
		found         bool
	}{
		{"/home/me/acme", "/home/me/acme", true},
		{"/home/me/acme/", "/home/me/acme", true},
		{"/home/me/acme", "/home/me/acme/api/src/", true},
		{"/home/me/acme", "/home/me/acme/../acme/api", true},
		{"/home/me/acme", "/home/me/acme/../other", false},
		{"/home/me/acme", "/home/me/acme-site", false},
		{"/home/me/acme", "/home/me", false},
		{`C:\work\acme`, `C:\work\acme\api`, true},
		{`c:\work\acme`, `C:/work/acme/api`, true},
		{"//home/me/acme", "/home/me/acme", true},
		{"/", "/home/me/acme", false},
		{"  ", "/home/me/acme", false},
		{".", "acme", false},
		{"/home/me/acme", "", false},
	} {
		projects := []client.Project{{Name: "Acme", AutostartRepos: []string{c.listed}}}
		if got := Find(projects, []string{c.asked}, ""); (len(got) == 1) != c.found {
			t.Errorf("%q in %q: got %v, want found=%v", c.asked, c.listed, names(got), c.found)
		}
	}
}

func TestFind_TheNearerWinsAndEqualsAreBothGiven(t *testing.T) {
	projects := []client.Project{
		{Name: "Mono", AutostartRepos: []string{"/w/mono"}},
		{Name: "Pay", AutostartRepos: []string{"/w/mono/billing", "/elsewhere"}},
		{Name: "A", AutostartRepos: []string{"/w/shared"}},
		{Name: "B", AutostartRepos: []string{"/w/shared/"}},
		{Name: "Old", AutostartRepos: []string{"/w/mono/web"}, Archived: true},
	}
	for folder, want := range map[string][]string{
		"/w/mono/billing/api": {"Pay"},
		"/w/mono/web":         {"Mono"},
		"/w/shared/x":         {"A", "B"},
	} {
		if got := names(Find(projects, []string{folder}, "")); !slices.Equal(got, want) {
			t.Errorf("%s: got %v, want %v", folder, got, want)
		}
	}
}

func TestFind_ByRepositoryOnlyWhenNoFolderIsListed(t *testing.T) {
	projects := []client.Project{
		{Name: "Works", GithubRepo: "acme/works"},
		{Name: "Part", AutostartRepos: []string{"/w/works/part"}},
		{Name: "None"},
	}
	const address = "git@github.com:acme/works.git"
	if got := names(Find(projects, []string{"/w/works/part"}, address)); !slices.Equal(got, []string{"Part"}) {
		t.Errorf("the folder comes first: got %v", got)
	}
	if got := names(Find(projects, []string{"/w/works"}, address)); !slices.Equal(got, []string{"Works"}) {
		t.Errorf("then the repository: got %v", got)
	}
}

func TestRepository(t *testing.T) {
	for _, address := range []string{
		"acme/works", "Acme/Works", "https://github.com/acme/works", "https://github.com/acme/works.git",
		"https://user:secret@github.com/acme/works.git/", "git@github.com:acme/works.git",
		"ssh://git@github.com/acme/works.git", "ssh://git@ssh.github.com:443/acme/works.git", "github.com/acme/works",
	} {
		if got := repository(address); got != "acme/works" {
			t.Errorf("%s: got %q", address, got)
		}
	}
	for _, address := range []string{
		"git@gitlab.com:acme/works.git", "https://gitlab.com/acme/works",
		"https://github.com.evil.example/acme/works", "https://github.com/acme", "works", "",
	} {
		if got := repository(address); got != "" {
			t.Errorf("%s is no GitHub repository: got %q", address, got)
		}
	}
	if got := repository("git@github.com:acme/site.io.git"); got != "acme/site.io" {
		t.Errorf("a name with a dot keeps it: got %q", got)
	}
}
