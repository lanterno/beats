package notify

import (
	"encoding/xml"
	"strings"
	"testing"
)

// The line of the script that holds the text, and the XML between its quotes.
func toastXML(t *testing.T, script string) string {
	t.Helper()
	for line := range strings.Lines(script) {
		if quoted, found := strings.CutPrefix(strings.TrimSpace(line), "$xml = '"); found {
			return strings.TrimSuffix(quoted, "'")
		}
	}
	t.Fatalf("no $xml line in %q", script)
	return ""
}

// What a project is called is not the daemon's to trust, and PowerShell ends a
// '…' string at each of these quotes. None may reach the script as itself, and
// the person still reads the text as it was written.
func TestToastScript_TextStaysText(t *testing.T) {
	cases := []string{
		"plain text 123",
		"It's done",
		"Sam\u2019s project",
		"\u2018 \u2019 \u201a \u201b",
		"x\u2019; Start-Process calc; \u2019",
		"R&D <b>\"now\"</b> $(whoami) `n",
		`C:\Users\me\file.txt`,
		"caf\u00e9 \u2713 \U0001f600 \u65e5\u672c",
	}
	for _, in := range cases {
		inside := toastXML(t, toastScript("Start timer?", in))
		if strings.ContainsAny(inside, "'\u2018\u2019\u201a\u201b$`") {
			t.Errorf("%q leaves a character PowerShell reads: %s", in, inside)
		}
		var toast struct {
			Text []string `xml:"visual>binding>text"`
		}
		if err := xml.Unmarshal([]byte(inside), &toast); err != nil {
			t.Fatalf("%q does not make a toast: %v", in, err)
		}
		if len(toast.Text) != 2 || toast.Text[0] != "Start timer?" || toast.Text[1] != in {
			t.Errorf("shown as %q, want %q", toast.Text, in)
		}
	}
}

func TestToastScript_ControlCharactersAreSpaces(t *testing.T) {
	// XML has no way to write most of them, and one would lose the whole toast.
	if got := toastText("a\nb\x00c"); got != "a b c" {
		t.Errorf("got %q", got)
	}
}
