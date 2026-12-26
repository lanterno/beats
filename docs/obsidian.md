# The Obsidian plug-in

`integrations/obsidian/` is *Work Hours*, a plug-in for the note-taking app Obsidian: a
clock, a day's hours and days off, and the overtime balance with a region's public
holidays. Its [README](../integrations/obsidian/README.md) says what it does and how it
counts, for the people who use it. This file has why it is as it is.

## Decisions

1. **It needs no account and talks to nobody.** It is useful by itself, and Obsidian's
   people choose their tools for that. What it says of LifePete is one line in its
   settings, disclosed in its README as Obsidian's policies ask. There is no counting of
   users, so what is known of its use is the number of downloads Obsidian shows.
2. **The note is the data.** A month is a note with a line for each day in a `work-hours`
   code block, which Obsidian draws as a sheet. Nothing derived is written there: a total
   in the text would be wrong after the next edit by hand. The clock is a span without an
   end in the same line, so whatever syncs the notes also hands a running clock to another
   device.
3. **A line that cannot be read is shown, never dropped and never written over.** It is in
   no figure, and the figures say so beside it.
4. **The balance is yesterday's close**, by the rules of
   [work-contracts.md](work-contracts.md): a fifth of the week each Monday to Friday, none
   on a holiday, half on half a day off, and an empty working day owes its hours. The
   arithmetic is a third copy, after Python's and the month sheet's.
   `api/scripts/dump_obsidian.py` writes the holidays and `test/parity.json`, three months
   of closes with a change of hours in them that the copy is held to, and
   `test_dumped_files.py` fails when either is stale.
5. **The holidays are in the plug-in**, from `FIRST` to `LAST` in the script, 2020 to 2031.
   `LAST` moves once a year, and a release takes it to people. Counting cannot start before
   `FIRST`, where an unknown holiday would owe hours without a word.

## Trying it

The tests cover the arithmetic and the note's text. What is drawn is tried by hand in
Obsidian: `npm run build`, then `main.js`, `manifest.json` and `styles.css` into
`.obsidian/plugins/work-hours/` of a vault made for it. Obsidian is Chromium inside, so it
also runs without a window and can be driven, with `--ozone-platform=headless`,
`--user-data-dir` for a profile of its own and `--remote-debugging-port`. Worth looking at
each time, for each has gone wrong once: the sidebar opens at all, the month on a phone
(`app.emulateMobile(true)`) shows the balance, and the settings, which Obsidian 1.15 opens
in a window of their own.

## Publishing

Obsidian wants a plug-in at the root of a repository of its own. That repository is this
folder, split off with its history, and nothing is edited there:

```bash
git subtree split --prefix integrations/obsidian -b obsidian-plugin
git push <the plug-in's repository> obsidian-plugin:main
```

A release is the version in `manifest.json`, `package.json` and `versions.json`, and a tag
of the same name there, `1.0.0` without a `v`. The workflow in the folder's own `.github/`,
which does nothing in this repository, builds the three files into a draft release:

```bash
git push <the plug-in's repository> obsidian-plugin:refs/tags/1.0.0
```

Look at the draft and publish it right away. Obsidian reads the version from `main` and
fetches the release of that name, and a draft is none to it.

`minAppVersion` is 1.8.7, the first with `getLanguage()`.
