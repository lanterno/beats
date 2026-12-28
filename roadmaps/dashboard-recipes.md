# Recipes for dashboards

**Blocks:** nothing. **Blocked by:** a run of each recipe in its program.

The page of recipes ([site/docs/recipes.md](../site/docs/recipes.md), with its reasons in
[docs/public-api.md](../docs/public-api.md), *Recipes*) has the status bars. Two self-hosted dashboards
are to follow on it, and their recipes are drafted here. [add-ons.md](add-ons.md) says why the page
exists at all, and why Dashy has none.

The status bars went out without a bar being started, because they share one script, which was run,
and each bar's part is a line or two. A dashboard's recipe is all configuration that only its program
reads: a template language in Glance, a list of mappings in Homepage. Each draft below was written
from the program's documentation and source on 2026-12-28 and then read again by somebody told to
find faults, and both readers list what only a run can settle. So neither is published before it was
seen on a page.

## Work

- [ ] Run Glance (v0.8.9) and Homepage (2.11.0) as *Before a run* says, against an API with a
  made-up account, settle the list under each draft, and take one picture of each. Downloading
  the two images waits for the owner's yes.
- [ ] Add both to the page, each with: where the key goes, the block to paste, and what to know.
  Say on the page that whoever can open the dashboard reads these hours, and that a key for a
  dashboard should be one for the projects that may be seen there. Name the oldest version with
  every published fix (Glance 0.8.8, Homepage 2.6.0), not the oldest that would draw it.
- [ ] Then, if somebody writes that they use Glance's: its folder for the community list, which
  needs the picture ([add-ons.md](add-ons.md); the pull request is the owner's).

## Before a run

Both programs were looked at on 2026-12-28 without downloading either: their releases, their
published advisories, how each image is built, and the source of the newest release for what it
calls and what it asks of the computer.

| | Glance | Homepage |
|---|---|---|
| First release | April 2024 | August 2022 |
| Use | 38,800 stars, 12.2 million pulls | 34,300 stars, 259 million pulls |
| Who releases | one person | one person |
| Published advisories | 8, all of October and November 2026, fixed by 0.8.8 | 5, the last a login bypass of October 2026, fixed by 2.6.0 |
| Newest | v0.8.9, 25 December 2026, 10 MB | v2.11.0, 22 December 2026, 93 MB |
| Tampered release or telemetry | none found | none found |

Neither image is signed or carries a record of its build, so nothing shows that an image is what
the source says; both run as root unless told otherwise, listen on every interface and have no
login by default. Their own instructions publish the port to the whole network and offer the Docker
socket. So a run here is:

- The image by its digest, never `latest`: Glance
  `sha256:fc61df09f3fcd996df2a860687af6103556bcf88477c9b6a58b2754ef295a24a`, Homepage from
  `ghcr.io/gethomepage` `sha256:4a82cc6e2cd63d709039a9ea8827274751a1bb04575ef354b8f7295c1d5403b3`.
- The port on `127.0.0.1` alone. No Docker socket, no host network, no privileges, and not root
  where the program starts without.
- A new folder with the configuration and nothing else: Glance's read-only; Homepage's writable,
  since it writes its defaults and a log there, with `disableUpdateCheck: true` and empty
  `widgets.yaml` and `bookmarks.yaml`. No icons, which the browser would fetch from a CDN.
- A made-up key against the local API. Afterwards the container, the image and the folder go.

Not looked at: what is inside either image, and the packages each is built on.

## Glance

Its `custom-api` widget calls from Glance's own server and draws the answer with a template, so the
key stays out of the browser. The key is `LIFEPETE_KEY` in the `.env` beside `docker-compose.yml`, or a
Docker secret written `${secret:lifepete_key}`. One widget makes both calls. `config/hours.yml`:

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
        <li class="flex justify-between gap-10">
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

On a page: `- $include: hours.yml` under a column's `widgets:`.

Known from the reading: it needs v0.8.3 (`mod`); Glance fetches only when the page is loaded and the
kept answer is older than `cache`, so the timer's time stands still; each call has five seconds; a
refusal is drawn by the template with the API's own words; a float is compared with `0.0`, never `0`.
The line with the hours was changed after the reading, to count what an employer's contract counts on
other projects and to show a goal of 0 as none, as the status bars' script does. It has not been run
at all.

Only a run settles:

- That Glance loads this file: the template was run in a stand-in built from Glance's source, not in
  Glance.
- How it looks: the room for a project's name in a narrow column, the fold after five projects.
- What is shown when a call takes longer than five seconds, and that no error text carries the key.
- That a Docker secret's file can be read inside the container.

## Homepage

Its `customapi` widget calls from Homepage's own server too. The key is `HOMEPAGE_VAR_LIFEPETE_KEY` in
the environment of its container, or a file named by `HOMEPAGE_FILE_LIFEPETE_KEY`. A row holds one name
and one figure, so the hours and the balance are two cards. `config/services.yaml`:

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

Known from the reading: it needs 1.2.0; a group and a card are found by their names, which must be
new; each open tab makes four calls a minute at these intervals, a hidden one none; with the variable
unset Homepage sends the placeholder as the key. Two things to say on the page: **Homepage does not
check the API's certificate** when it calls, so it belongs on a network one trusts, with a key of its
own; and a list cannot add two fields, so under an employer's contract that counts other projects the
row shows the project's own hours.

Only a run settles:

- The words on screen: the hours with their unit, "none" for a project without a balance, the time of
  a timer, and what an idle timer's card shows.
- What the error box says for a refused key, for too many requests and for no network.
- What happens when the key's file is missing, and whether a secret's file can be read when Homepage
  runs as another user.
- That two cards from two calls list the projects in the same order.
