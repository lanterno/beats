---
name: marketing
description: How the marketing and sales plan of LifePete is read, changed and put on the back office's Plan page. Use when the owner asks what to do next for marketing or sales, asks for a new plan or a change to one, pastes an answer copied from the Plan page ("title: answer") or the counts copied from Results, wants the week's note, or says that a post, a listing or a mail went out.
---

# The marketing plan

The plan is one private file, `plan.json`, that you write and the owner reads at
`/plan` in the back office. Its shape and rules are `api/src/beats/operator/plan.py`,
and the reasons are in `docs/backoffice.md` § *The plan*. What marketing itself
is to do is `roadmaps/marketing.md`.

**This repository is public, and so is this file.** Days, targets, stop rules,
drafts, names of communities, prospects and figures about accounts go into the
plan and never into a file here, a commit subject or anything a workflow prints.
The plan's folder is on the owner's computer, in a git repository without a
remote; your memory says where. Never give that repository a remote.

## A sitting

1. From `api/`, `uv run python scripts/plan.py pull <folder>/plan.json`. It is
   refused when the file here and the live one both changed: look at both. It
   prints what the owner answered on the page.
2. Take in those answers and what the owner says. A pasted "title: answer" is an answer too:
   *it is out* makes the step `done` with `out_on`, *not this week* moves its
   `week`, and anything else is yours to act on.
3. Bring the rest up to date: steps that went out, what waits for what, the
   `now` and `come` of each bet from the counts the owner copied off Results.
   Never work out or guess a figure. One that nobody has read stays null.
4. Before a step with a place becomes `ready`, read that place's rules again
   yourself and set `read_on` to that day.
5. Once a week, write the `note`: two or three plain sentences on what went out
   and what followed, and one row of `figures`.
6. Set `written_at`, then `plan.py check`, then `plan.py push`, and commit the
   file in its own repository. A push is refused when the owner answered since
   the pull: pull again, and take that in first. The page shows it at once, without a deploy.

## What makes it a good plan

`check` refuses most of what would make it a bad one: a fourth thing waiting for
the owner, a fourth running bet, a week over their minutes, a line moved after
its first reading. When it refuses, change the plan and not the rule. What it
cannot see:

- One step is one thing one person does, and its title says it in a few words.
- The owner's own steps are only what needs them: deciding, signing, sending from
  their account, writing where a community wants a person. The rest is yours.
- For a place where the owner writes by hand, give facts with their sources and
  the questions likely to come, never a draft.
- Every claim in *the words* has a `proof`, a file here that shows it is true.
- No person is named, and no prospect. "A firm wrote in about invoices" is enough.

You post, mail, sign up and answer nobody. Each of those is a step the owner holds.
