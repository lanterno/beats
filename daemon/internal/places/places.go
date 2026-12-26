// Package places finds the project a folder belongs to, by the rule of the
// API's domain/project_places.py: the folders set on a project first, then its
// GitHub repository. Here it runs over the person's own list of projects, so
// the folder itself is sent to nobody.
package places

import (
	"path"
	"regexp"
	"slices"
	"strings"

	"github.com/ahmedElghable/beats/daemon/internal/client"
)

var github = regexp.MustCompile(`(?i)^(?:` +
	`(?:(?:https?|ssh|git)://(?:[^@/\s]+@)?)?` + // https://, ssh://git@, or none
	`(?:www\.|ssh\.)?github\.com(?::\d+)?/` +
	`|(?:[^@/\s]+@)?github\.com:` + // git@github.com:
	`)?([\w.-]+)/([\w.-]+?)(?:\.git)?/?$`)

// steps is a path as the directories it goes through. Nil for a blank one and
// for the root, which would claim every directory. Windows' drive letter is the
// same in either case: editors write it small and Windows itself does not.
func steps(p string) []string {
	p = strings.ReplaceAll(strings.TrimSpace(p), `\`, "/")
	if p = path.Clean(p); p == "." || p == "/" {
		return nil
	}
	if len(p) > 1 && p[1] == ':' {
		p = strings.ToLower(p[:1]) + p[1:]
	}
	return strings.Split(p, "/")
}

// atPath gives the projects that list this folder or one around it. The nearer
// of two nested ones wins; several only when they list the same.
func atPath(projects []client.Project, folder string) []client.Project {
	asked, deepest := steps(folder), 0
	var found []client.Project
	for _, p := range projects {
		depth := 0
		for _, listed := range p.AutostartRepos {
			s := steps(listed)
			if len(s) > depth && len(s) <= len(asked) && slices.Equal(asked[:len(s)], s) {
				depth = len(s)
			}
		}
		if depth > deepest {
			deepest, found = depth, nil
		}
		if depth > 0 && depth == deepest {
			found = append(found, p)
		}
	}
	return found
}

// repository is "owner/name" in lower case, from any address git has for it on
// GitHub, or empty.
func repository(address string) string {
	m := github.FindStringSubmatch(strings.TrimSpace(address))
	if m == nil {
		return ""
	}
	return strings.ToLower(m[1] + "/" + m[2])
}

// Find gives the active projects of a place: by the first of `folders` that
// any project lists, else by the address of its repository.
func Find(projects []client.Project, folders []string, address string) []client.Project {
	active := slices.DeleteFunc(slices.Clone(projects), func(p client.Project) bool { return p.Archived })
	for _, folder := range folders {
		if found := atPath(active, folder); len(found) > 0 {
			return found
		}
	}
	asked := repository(address)
	if asked == "" {
		return nil
	}
	return slices.DeleteFunc(active, func(p client.Project) bool { return repository(p.GithubRepo) != asked })
}
