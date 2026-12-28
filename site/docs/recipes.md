# Recipes

Put your hours where you already look: the bar at the top of your screen, the bottom of a terminal, or a dashboard you run at home. Each recipe reads the [REST API](api.html) with a key, and a key only reads.

## Before you start

1. In LifePete, open Settings → Integrations → API keys and make a key for this alone, so that you can revoke it and leave the rest. If others can see the screen, give the key only the projects they may see.
2. For a status bar, put the key into a file that only you can read:

```sh
mkdir -p ~/.config/lifepete
(umask 077; cat > ~/.config/lifepete/key)
```

Paste the key, press Enter, then Ctrl-D. `ls -l ~/.config/lifepete/key` should begin with `-rw-------`.

Keep the key out of the script and out of a bar's own settings, which other accounts on the computer can often read.

For a dashboard, do step 1 only, and go on to [On a dashboard you run yourself](#on-a-dashboard-you-run-yourself).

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

The time on the timer is the time at the last run. It stays as it is until the next run. Days and weeks are in the time zone your browser was in when you made the key.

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

## On a dashboard you run yourself

[Glance](https://github.com/glanceapp/glance) and [Homepage](https://gethomepage.dev/) are dashboards that people run on a computer at home. Each program calls the API itself, from the computer it runs on. The key stays on that computer and never reaches your browser. Three things first:

- **Whoever can open the dashboard reads these hours.** Neither program asks for a password unless you set one up. Make a key for the dashboard alone, as in step 1 of [Before you start](#before-you-start), and give it only the projects that may be seen there. Skip step 2: each program has its own place for the key, named below.
- **Use a current version.** Both programs fixed security faults in 2026. Glance should be 0.8.8 or later, and Homepage 2.6.0 or later. Each program shows its version at the bottom of its page. For a newer one, run `docker compose pull` and then `docker compose up -d` in its folder.
- If you run your own LifePete, write your own address in place of `https://api.lifepete.com`, and in Homepage in place of `https://lifepete.com/` too. Use an address that the dashboard's container can reach: `localhost` there is the container itself.

### Glance

Glance takes the key from an environment variable named `LIFEPETE_KEY`. Look into your `docker-compose.yml`.

**If it has the line `env_file: .env`**, as Glance's own template has, add one line to the `.env` file in the same folder, with your key in place of `lpk_your_key`:

```
LIFEPETE_KEY=lpk_your_key
```

**If it has no such line**, a `.env` file does not reach Glance. In that case, add these two lines to the `glance` service in `docker-compose.yml`. The first begins in the same column as `volumes:`:

```yaml
    environment:
      LIFEPETE_KEY: lpk_your_key
```

If the service has an `environment:` already, add only the second line under it, or `- LIFEPETE_KEY=lpk_your_key` if its lines begin with `-`.

Then run `chmod 600` on the file that now holds the key, so that other accounts on the computer cannot read it. Keep that file out of places that others can read, such as a public repository.

Save this as `hours.yml` in Glance's `config` folder:

```yaml
- type: custom-api
  title: Hours this week
  cache: 1m
  url: https://api.lifepete.com/api/v1/timer
  headers:
    Authorization: Bearer ${LIFEPETE_KEY}
    Accept: application/json
  subrequests:
    week:
      url: https://api.lifepete.com/api/v1/week
      headers:
        Authorization: Bearer ${LIFEPETE_KEY}
        Accept: application/json
  template: |
    {{ $week := .Subrequest "week" }}

    {{ if ne .Response.StatusCode 200 }}
      <p class="color-negative">Timer: {{ .Response.StatusCode }} {{ .JSON.String "detail" }}</p>
    {{ else if .JSON.Exists "timer.project_name" }}
      {{ $seconds := .JSON.Int "timer.seconds_so_far" }}
      <div class="flex justify-between gap-10">
        <span class="size-h3 color-highlight text-truncate">{{ .JSON.String "timer.project_name" }}</span>
        <span class="size-h3 color-primary shrink-0">{{ printf "%d:%02d" (div $seconds 3600) (mod (div $seconds 60) 60) }}</span>
      </div>
    {{ else }}
      <div class="size-h3 color-subdue">No timer</div>
    {{ end }}

    {{ if ne $week.Response.StatusCode 200 }}
      <p class="color-negative margin-top-15">Week: {{ $week.Response.StatusCode }} {{ $week.JSON.String "detail" }}</p>
    {{ else }}
      <ul class="list list-gap-10 collapsible-container margin-top-15" data-collapse-after="5">
      {{ range $week.JSON.Array "projects" | sortByString "project_name" "asc" }}
        <li class="flex flex-wrap justify-between gap-5">
          <span class="color-highlight text-truncate">{{ .String "project_name" }}</span>
          <ul class="list-horizontal-text shrink-0">
            <li>{{ add (.Float "worked_hours") (.Float "counted_from_other_projects_hours") | printf "%.2f" }}{{ if gt (.Float "goal_hours") 0.0 }} of {{ .Float "goal_hours" | printf "%.2f" }}{{ end }} h</li>
            {{ if ne (.String "balance_hours") "" }}
              {{ $balance := add (.Float "balance_hours") 0.0 }}
              <li class="{{ if lt $balance 0.0 }}color-negative{{ else }}color-positive{{ end }}">{{ printf "%+.2f" $balance }} h</li>
            {{ end }}
          </ul>
        </li>
      {{ else }}
        <li class="color-subdue">No projects</li>
      {{ end }}
      </ul>
    {{ end }}
```

Open the file that holds your page. It is `home.yml` in the `config` folder if you started from Glance's template, and `glance.yml` if not. Under the `widgets:` of the column where you want it, add this line. It begins in the same column as the `- type:` lines of the other widgets:

```yaml
- $include: hours.yml
```

Then run `docker compose up -d`, so that Glance starts again with the key.

It shows the running timer first, and then a line for each project: the hours this week, the goal where there is one, and the overtime balance of a day job. It shows five projects, and a click on `Show more` opens the rest.

- Glance asks the API when you open or reload the page, and at most once a minute. The time on the timer stays as it is until Glance asks again.
- When the API refuses, the widget says why in the API's own words, for example `Week: 401 Invalid or revoked API key`. `401` means that the key was revoked or has expired: make a new one, write it in place of the old one and run `docker compose up -d` again. `429` means too many requests: wait a minute.
- If Glance cannot reach the API, it keeps the last figures and puts a small mark beside the widget's title. Hold the mouse over the mark to read why. If it has no figures yet, it shows a box of its own with the word `ERROR`.
- If the widget does not appear, or the whole dashboard is gone, run `docker compose logs glance`. The last lines say what is wrong. `LIFEPETE_KEY not found` means that Glance did not get the variable: check its name where you wrote it, and run `docker compose up -d` again. Any other error names a file or a line: check that `hours.yml` is in the `config` folder, and that the `$include` line begins in the same column as the other widgets. Glance keeps its old page while the files have an error, and does not start with one.
- If you keep keys in Docker secrets, name the secret `lifepete_key` and write `${secret:lifepete_key}` in both places where `hours.yml` says `${LIFEPETE_KEY}`. The user that Glance runs as must be able to read the secret's file, or Glance does not start.

### Homepage

Homepage takes the key from an environment variable of its container, named `HOMEPAGE_VAR_LIFEPETE_KEY`. In Homepage's `docker-compose.yml`, find the line that begins with `HOMEPAGE_ALLOWED_HOSTS`, under `environment:`. Add one line below it. The new line begins in the same column as that line, and has your key in place of `lpk_your_key`:

```yaml
HOMEPAGE_VAR_LIFEPETE_KEY: lpk_your_key
```

If the lines there begin with `-`, write `- HOMEPAGE_VAR_LIFEPETE_KEY=lpk_your_key`. The file now holds the key. Run `chmod 600 docker-compose.yml`, and keep the file out of places that others can read, such as a public repository.

Add this at the end of `services.yaml` in Homepage's `config` folder. Its first line starts at the left edge:

```yaml
- Hours:
    - This week:
        href: https://lifepete.com/
        description: Hours worked on each project since Monday
        widget:
          type: customapi
          url: https://api.lifepete.com/api/v1/week
          refreshInterval: 60000
          headers:
            Authorization: Bearer {{HOMEPAGE_VAR_LIFEPETE_KEY}}
          display: dynamic-list
          mappings:
            items: projects
            name: project_name
            label: worked_hours
            format: float
            suffix: h

    - Balance (hours):
        href: https://lifepete.com/
        description: Overtime balance of each day job
        widget:
          type: customapi
          url: https://api.lifepete.com/api/v1/week
          refreshInterval: 60000
          headers:
            Authorization: Bearer {{HOMEPAGE_VAR_LIFEPETE_KEY}}
          display: dynamic-list
          mappings:
            items: projects
            name: project_name
            label: balance_hours
            remap:
              - value: ""
                to: none

    - Timer:
        href: https://lifepete.com/
        widget:
          type: customapi
          url: https://api.lifepete.com/api/v1/timer
          refreshInterval: 30000
          headers:
            Authorization: Bearer {{HOMEPAGE_VAR_LIFEPETE_KEY}}
          mappings:
            - field: timer.project_name
              label: Project
              remap:
                - value: null
                  to: No timer
            - field: timer.seconds_so_far
              label: Running
              format: duration
```

Then run `docker compose up -d`.

It shows three cards: the hours on each project this week, the overtime balance of each, and the running timer. A list in Homepage shows one figure in each row. So the hours and the balance are two cards.

- **Homepage does not check the API's certificate** when it calls, so it cannot tell the real API from a server that pretends to be it. Such a server, anywhere between Homepage and the API, could read the key. Give this key only projects whose hours others may see, and revoke it if you are in doubt.
- For a project without a balance, the card shows `none`. A balance has no plus sign: `3` means three hours of overtime, and `-3.5` means that you owe three and a half hours.
- Each row shows the hours worked on that project alone. If your employer's contract also counts your hours on other projects, Glance and the status bar add them, and Homepage does not.
- With no timer, the last card shows `No timer`, and the time is empty.
- When the API refuses, a card shows a red box, and a click on it opens the API's own words. `Invalid or revoked API key` means that the key was revoked or has expired: make a new one, write it in place of the old one and run `docker compose up -d` again. `The API takes a key` means that Homepage did not get the variable: check its name in `docker-compose.yml` and run `docker compose up -d` again.
- Each open page asks the API four times a minute. A key may make [[calls_key]] requests a minute.
- If you keep the key in a file, give the container the file, with a line under `volumes:` or as a Compose secret. Set `HOMEPAGE_FILE_LIFEPETE_KEY` to the file's path inside the container, for example `/run/secrets/lifepete_key`. Then write `{{HOMEPAGE_FILE_LIFEPETE_KEY}}` in the three places where `services.yaml` says `{{HOMEPAGE_VAR_LIFEPETE_KEY}}`. If Homepage cannot read that file, it shows no cards at all, not even your own, and its log names the file.

## If one does not work

The status bars were written from each program's own documentation, and their script was run in `dash`, `bash`, `zsh` and BusyBox's `sh`. The two dashboards were run with Docker Compose as they are written here, in Glance 0.8.9 and Homepage 2.11.0. If a recipe does not work on your computer, [write to me](mailto:[[contact]]) and say which one.
