# Work Hours

Keep your working hours in plain notes and see your overtime balance.

- **Start and stop a clock**, or enter a day's hours with a time picker. A clock you start on one device can be stopped on another, once your notes have synced.
- **A balance that is right**: your hours in a week, part-time in percent, changes of either from a day on, and the balance you brought along.
- **Public holidays** of 250 countries and territories and of their regions, such as the German states and the Swiss cantons, for 2020 to 2031. A holiday owes nothing.
- **Vacation, sick days and other days off**, whole or half, and how much of the year's vacation is left.
- **A month as a sheet**, in its note, which you can print or export as a PDF.
- English and German.

It works without an account and without a network.

## Your hours are yours

Each month is a note, `Work hours/2026-12.md`, with a line for each day in a code block:

````
```work-hours
2026-12-21 08:00-12:00 12:30-17:10
2026-12-22 vacation
2026-12-23 08:00-12:00 sick half
2026-12-24 08:15-
```
````

Obsidian draws the block as a sheet. You can write in it by hand, and around it whatever you like. If you ever remove the plugin, the lines stay readable.

- The words for a day off are `vacation`, `sick` and `other`, with `half` after them for half a day.
- `22:00-06:00` goes over midnight and counts on the day it began.
- A start without an end is the clock running. Hours that begin and end at the same minute can't be read, since they could be none or a whole day.
- A line that can't be read is shown to you and is in no figure.

## How the balance is counted

- Every Monday to Friday owes a fifth of your week, on whichever days you work. On 80% of 40 hours that is 6:24 a day, so a Friday you always have off is made up for by longer days.
- A public holiday owes nothing. Neither does a day off, and half a day off owes half.
- The balance is the one at the end of yesterday. Today counts once it is over.
- A working day with nothing written on it owes its hours. The sidebar lists such days of this week and the last.
- Vacation days are those of a week with five days: a week off costs five, on part-time too.
- Times are the clock's on the wall. A night in which the clocks change is an hour off.

Your employer may count differently: ask before you rely on it.

## Start

Open the sidebar with the clock icon on the left, or with the command _Open sidebar_, and choose _Set up your hours_.

## What it reads and sends

The plugin sends nothing, collects nothing and loads nothing. It reads and writes the month's notes in its folder and its own settings. The holidays are part of the plugin, so a new year's come with an update.

Its settings hold one line about [LifePete](https://lifepete.com), the time tracker of the people who made this plugin, with a button that opens the website in your browser. That is all the advertising there is.

## Development

The plugin is written in the [LifePete repository](https://github.com/lanterno/beats), in `integrations/obsidian`. Bugs and wishes are welcome in [its issues](https://github.com/lanterno/beats/issues).

```bash
npm ci
npm run dev    # writes main.js on every change
npm test
npm run lint
```

MIT License.
