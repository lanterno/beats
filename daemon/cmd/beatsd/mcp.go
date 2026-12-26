package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/ahmedElghable/beats/daemon/internal/client"
	"github.com/ahmedElghable/beats/daemon/internal/config"
	"github.com/ahmedElghable/beats/daemon/internal/editor"
	"github.com/ahmedElghable/beats/daemon/internal/focus"
	"github.com/ahmedElghable/beats/daemon/internal/places"
)

// `beatsd mcp` is an MCP server over stdio for an assistant on this computer.
// It is a process of its own, started by the assistant in the folder it works
// in, and asks the running daemon over loopback. Its two tools carry the names
// of the API's server (docs/mcp.md) where they answer the same question, in the
// same words.

const mcpInstructions = "LifePete on this computer. Before you interrupt the person with a question or " +
	"news that can wait, ask get_focus_now. get_project_here says which of their projects the folder you " +
	"work in belongs to. Neither changes anything."

// focusNow is what get_focus_now answers.
type focusNow struct {
	Now           time.Time  `json:"now"`
	InFlow        *bool      `json:"in_flow" jsonschema:"True when the person has been concentrating over the last ten minutes. Null when the daemon measured too little to tell, which says nothing either way."`
	LastReadingAt *time.Time `json:"last_reading_at" jsonschema:"The daemon's latest reading in those ten minutes. Null without one."`
}

type projectHere struct {
	ID   string `json:"project_id"`
	Name string `json:"project_name"`
}

// projectsHere is what get_project_here answers.
type projectsHere struct {
	Projects []projectHere `json:"projects" jsonschema:"Empty when none is set to this place, and several when they are set to the same one."`
}

func runMCP(ctx context.Context) error {
	if in, err := os.Stdin.Stat(); err == nil && in.Mode()&os.ModeCharDevice != 0 {
		fmt.Fprintln(os.Stderr, "beatsd mcp is started by an assistant, not by hand. In Claude Code:\n"+
			"  claude mcp add --scope user beatsd -- beatsd mcp")
	}
	err := mcpServer(editor.DefaultPort).Run(ctx, &mcp.StdioTransport{})
	if errors.Is(err, context.Canceled) {
		return nil
	}
	return err
}

func mcpServer(port int) *mcp.Server {
	server := mcp.NewServer(
		&mcp.Implementation{Name: "beatsd", Title: "LifePete on this computer", Version: version},
		&mcp.ServerOptions{Instructions: mcpInstructions, Capabilities: &mcp.ServerCapabilities{}},
	)
	closed := false
	reads := &mcp.ToolAnnotations{ReadOnlyHint: true, IdempotentHint: true, OpenWorldHint: &closed}

	mcp.AddTool(server, &mcp.Tool{
		Name:  "get_focus_now",
		Title: "In flow right now?",
		Description: "Whether the person is deep in concentration right now, by the last ten minutes the " +
			"daemon on this computer measured. For an assistant that works by itself and has a question, or " +
			"news that can wait: call it before you interrupt, not while the person is talking with you. " +
			"Says so when it is not known.",
		Annotations: reads,
	}, func(ctx context.Context, _ *mcp.CallToolRequest, _ struct{}) (*mcp.CallToolResult, focusNow, error) {
		answer, problem := askFocus(ctx, port)
		data := focusNow{Now: time.Now().Truncate(time.Second), InFlow: answer.InFlow}
		if answer.LastReadingAt != nil {
			at := answer.LastReadingAt.Local()
			data.LastReadingAt = &at
		}
		return said(focusText(data, problem)), data, nil
	})

	mcp.AddTool(server, &mcp.Tool{
		Name:  "get_project_here",
		Title: "The project of this folder",
		Description: "Which of the person's LifePete projects the folder this server was started in belongs " +
			"to, by the folders and the GitHub repository set on each project. The projects are read from the " +
			"person's LifePete server; the folder is compared on this computer and not sent. It starts no timer.",
		Annotations: reads,
	}, func(context.Context, *mcp.CallToolRequest, struct{}) (*mcp.CallToolResult, projectsHere, error) {
		found, err := findProjectsHere()
		if err != nil {
			return nil, projectsHere{}, err
		}
		data := projectsHere{Projects: []projectHere{}}
		for _, p := range found {
			data.Projects = append(data.Projects, projectHere{ID: p.ID, Name: p.Name})
		}
		return said(projectText(data.Projects)), data, nil
	})
	return server
}

func said(text string) *mcp.CallToolResult {
	return &mcp.CallToolResult{Content: []mcp.Content{&mcp.TextContent{Text: text}}}
}

// askFocus asks the daemon that runs on this computer. Whatever goes wrong is
// an answer too, "not known", with the reason in words: the assistant should
// go on as it would without this.
func askFocus(ctx context.Context, port int) (answer focus.Now, problem string) {
	ctx, cancel := context.WithTimeout(ctx, 2*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet,
		fmt.Sprintf("http://127.0.0.1:%d/focus-now", port), nil)
	if err != nil {
		return focus.Now{}, "the daemon could not be asked."
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return focus.Now{}, "the daemon does not answer. It may not be running on this computer (`beatsd run`)."
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusNotFound {
		return focus.Now{}, "the daemon that runs is older than this command. Restarting it helps."
	}
	if resp.StatusCode != http.StatusOK || json.NewDecoder(resp.Body).Decode(&answer) != nil {
		return focus.Now{}, "the daemon gave no answer that can be read."
	}
	return answer, ""
}

func focusText(data focusNow, problem string) string {
	at := data.Now.Format("15:04")
	switch {
	case problem != "":
		return fmt.Sprintf("Not known at %s: %s Ask as you would without this.", at, problem)
	case data.InFlow == nil:
		return fmt.Sprintf("Not known at %s: the daemon measured too little in the last ten minutes to tell. "+
			"The computer may have been asleep, or the daemon only just started. Ask as you would without this.", at)
	case *data.InFlow:
		return fmt.Sprintf("Yes, in flow at %s: the person has been concentrating over the last ten minutes. "+
			"Keep a question that can wait, and look again in ten minutes or so. What cannot wait, ask now.", at)
	default:
		return fmt.Sprintf("Not in flow at %s, so a question interrupts no deep work. That does not say the "+
			"person is free, or at the computer.", at)
	}
}

// findProjectsHere's errors are read by the assistant, so they name no address
// and repeat nothing a server said. Those details go to stderr.
func findProjectsHere() ([]client.Project, error) {
	// Read at each call, like the token: an assistant stays open for days, and
	// the token of a server paired with since must not go to the one before.
	cfg, err := config.Load()
	if err != nil {
		fmt.Fprintf(os.Stderr, "config: %v\n", err)
		return nil, errors.New("the daemon's configuration can't be read. `beatsd config` says why")
	}
	if err := checkServerKnown(cfg, "mcp"); err != nil {
		return nil, err
	}
	dir, err := os.Getwd()
	if err != nil {
		return nil, fmt.Errorf("could not determine current directory: %w", err)
	}
	c, ctx, cancel, err := authedClient(cfg, 10*time.Second)
	if err != nil {
		return nil, err
	}
	defer cancel()
	projects, err := c.GetProjects(ctx)
	if err != nil {
		fmt.Fprintf(os.Stderr, "%v\n", err)
		var refused *client.APIError
		if errors.As(err, &refused) {
			return nil, fmt.Errorf("the LifePete server refused with HTTP %d. `beatsd status` says more", refused.StatusCode)
		}
		return nil, errors.New("the LifePete server can't be reached. `beatsd status` says more")
	}
	folders := []string{dir}
	if real, err := filepath.EvalSymlinks(dir); err == nil {
		folders = append(folders, real)
	}
	return places.Find(projects, folders, gitOrigin(dir)), nil
}

// gitOrigin is the address of the repository's `origin`, or empty.
func gitOrigin(dir string) string {
	out, err := exec.Command("git", "-C", dir, "remote", "get-url", "origin").Output()
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(out))
}

func projectText(found []projectHere) string {
	switch len(found) {
	case 0:
		return "No project is set to this folder or its GitHub repository. The person can add the folder in " +
			"LifePete, in the project's settings, under Folders on your computer."
	case 1:
		return fmt.Sprintf("This folder belongs to %q (id %s).", found[0].Name, found[0].ID)
	}
	var list []string
	for _, p := range found {
		list = append(list, fmt.Sprintf("%q (id %s)", p.Name, p.ID))
	}
	return "Several projects are set to this folder: " + strings.Join(list, ", ") + ". Ask which one is meant."
}
