# Recipes

Put your hours where you already look: the bar at the top of your screen, or the bottom of a terminal. Each recipe reads the [REST API](api.html) with a key, and a key only reads.

## Before you start

1. In LifePete, open Settings → Integrations → API keys and make a key for this alone, so that you can revoke it and leave the rest. If others can see the screen, give the key only the projects they may see.
2. Put the key into a file that only you can read:

```sh
mkdir -p ~/.config/lifepete
(umask 077; cat > ~/.config/lifepete/key)
```

Paste the key, press Enter, then Ctrl-D. `ls -l ~/.config/lifepete/key` should begin with `-rw-------`.

Keep the key out of the script and out of a bar's own settings, which other accounts on the computer can often read.

## One line for a status bar

One small script asks for the running timer and the week, and prints one line:

```
Harbour 1:12 · 19.5 of 25.6 h · +4.25 h
```

- **The timer comes first**, where one runs: its project and the time so far.
- **Then the week** of that project: the hours worked, and its goal where it has one. With no timer, it is the first project by name that has a goal. If none has, it is the week's total.
- **Then the overtime balance**, on a day job with a contract.

It needs `curl` and `jq`. `jq --version` says whether you have `jq`. If not, install it as you install other programs: `brew install jq` on a Mac, `sudo apt install jq` on Debian and Ubuntu.

Run `cat > ~/.config/lifepete/hours.sh`, paste the script below, press Enter, then Ctrl-D, as you did with the key. Then run `chmod +x ~/.config/lifepete/hours.sh`. If you run your own LifePete, put your own address into the line that begins with `API=`.

```sh
#!/bin/sh
# The running timer and this week's hours in one line, for a status bar.
# Needs curl and jq. For another shape, add one word: menu, waybar or tmux.

API="https://api.lifepete.com"
KEY_FILE="$HOME/.config/lifepete/key"
PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"

shape="${1:-plain}"

say() {
    if [ "$shape" = waybar ]; then
        printf '{"text": "%s", "class": "off"}\n' "$1"
    else
        printf '%s\n' "$1"
    fi
    exit 0
}

command -v curl >/dev/null && command -v jq >/dev/null || say "hours: needs curl and jq"
[ -r "$KEY_FILE" ] || say "hours: no key"
read -r key <"$KEY_FILE"
key=${key%"$(printf '\r')"}
[ -n "$key" ] || say "hours: no key"

# The key reaches curl on its standard input, so it is in no list of processes.
ask() {
    printf 'header = "Authorization: Bearer %s"\n' "$key" |
        curl --disable --silent --max-time 8 --config - --write-out '\n%{http_code}' \
            "${API%/}/api/v1/$1"
}

get() {
    answer=$(ask "$1") || say "hours: offline"
    case ${answer##*[!0-9]} in
    200) answer=${answer%???} ;;
    401 | 403) say "hours: key refused" ;;
    429) say "hours: too many requests" ;;
    *) say "hours: server error" ;;
    esac
}

get timer
timer=$answer
get week
week=$answer

jq --null-input --raw-output --arg shape "$shape" \
    --argjson timer "$timer" --argjson week "$week" '
    def hours: (. * 100 | round) / 100 | if . == 0 then 0 else . end;
    def signed: hours | if . > 0 then "+\(.) h" else "\(.) h" end;
    def clock: (. / 60 | floor) as $m | "\($m / 60 | floor):\($m % 60 + 100 | tostring | .[1:])";
    def name: (.project_name // "?") | gsub("[[:cntrl:]|]"; " ") | sub("^-+"; "")
        | if $shape == "tmux" then gsub("#"; "##") else . end;
    def figures:
        "\((.worked_hours // 0) + (.counted_from_other_projects_hours // 0) | hours)"
        + (if (.goal_hours // 0) > 0 then " of \(.goal_hours | hours)" else "" end) + " h"
        + (if .balance_hours != null then " · \(.balance_hours | signed)" else "" end);

    ($week.projects // [] | sort_by(.project_name // "" | ascii_downcase)) as $projects
    | $timer.timer as $running
    | ($projects | map(select(.project_id == $running.project_id)) | first) as $timed
    | ($timed // ($projects | map(select((.goal_hours // 0) > 0)) | first)
        // ($projects | map(select(.goal_hours != null)) | first)) as $main
    | ( if $running then "\($running | name) \($running.seconds_so_far // 0 | clock)" else null end ) as $clock
    | ( if $main == null then "\($projects | map(.worked_hours // 0) | add // 0 | hours) h this week"
        elif $timed then $main | figures
        else "\($main | name) \($main | figures)" end ) as $week_part
    | ([$clock, $week_part] | map(select(. != null)) | join(" · ")) as $line
    | ($projects | map("\(name): \(figures)")) as $rows
    | if $shape == "menu" then $line, "---", $rows[]
      elif $shape == "waybar" then
        { text: $line, tooltip: ($rows | join("\n")), class: (if $running then "running" else "idle" end) } | tojson
      else $line end
' 2>/dev/null || say "hours: odd answer"
```

Try it in a terminal before you give it to a bar: `~/.config/lifepete/hours.sh`. With `menu` after it, it adds a line for each project.

When something is wrong, it says so in the bar:

| It says | What it means |
|---------|---------------|
| `hours: needs curl and jq` | One of the two programs is not installed |
| `hours: no key` | The file with the key is missing or empty |
| `hours: key refused` | The key was revoked or has expired. Make a new one and put it into the file as before. On a copy of your own, a wrong address after `API=` can read the same |
| `hours: too many requests` | The bar asks more often than a key may, which is [[calls_key]] requests a minute. A run makes two |
| `hours: offline` | The computer could not reach the API |
| `hours: server error`, `hours: odd answer` | The API did not answer as it should. Try again later |

The time on the timer is the time at the last run. It does not count on in between. Days and weeks are in the time zone your browser was in when you made the key.

### tmux

In `~/.tmux.conf`:

```
set -g status-right-length 80
set -g status-right '#(while :; do ~/.config/lifepete/hours.sh tmux; sleep 60; done)  %H:%M'
```

Then run `tmux source-file ~/.tmux.conf`. If the file sets `status-right` already, put the `#(...)` part into that line.

The loop keeps it to one run a minute. tmux starts a `#(...)` command again whenever it draws its status line, which can be every second, but it leaves one that is still running alone and shows its latest line.

### Waybar

In Waybar's configuration, `~/.config/waybar/config.jsonc` or `config` in the same folder, add `"custom/hours"` to one of the `modules-` lists, and this beside the other modules:

```json
"custom/hours": {
    "exec": "~/.config/lifepete/hours.sh waybar",
    "return-type": "json",
    "interval": 60,
    "escape": true
}
```

Hold the mouse over it to see every project. The module has the class `running` while a timer runs, `idle` without one and `off` when there are no figures, for your `style.css`:

```css
#custom-hours.running { color: #e0a030; }
```

Then start Waybar again, or run `killall -SIGUSR2 waybar`, which makes it read the file again.

### SwiftBar and xbar on a Mac, Argos on GNOME

All three run every file in their plug-in folder, and read from the file's name how often. xbar's folder is `~/Library/Application Support/xbar/plugins`, Argos's is `~/.config/argos`, and SwiftBar asks you for one when it first starts. Save this as `hours.1m.sh` in that folder, and run `chmod +x` on it:

```sh
#!/bin/sh
exec "$HOME/.config/lifepete/hours.sh" menu
```

The first line is shown in the bar, and a click opens a line for each project. Keep `hours.sh` itself and the key outside the plug-in folder, since these programs try to run whatever is in it.

## If one does not work

These were written from each program's own documentation, and the script was run in `dash`, `bash`, `zsh` and BusyBox's `sh`. If a recipe does not work on your computer, [write to me](mailto:[[contact]]) and say which one.
