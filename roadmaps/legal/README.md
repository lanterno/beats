# Sales and legal material — interim versions

Three documents the organisations epic owes
([#352](https://github.com/lanterno/beats/issues/352)), and the terms of
service every account accepts. **They are interim
versions, usable now, and not reviewed by counsel.** A customer may be given
them, with that stated when they are handed over: each says so in its own
header.

They are written from the product's real architecture rather than a generic
template — one that would promise things the product deliberately does not
do, or miss the things it does better than the template expects.

| File | Whose document it is | What it is for |
|------|---------------------|----------------|
| [dpa.md](dpa.md) | Ours to offer, the customer's to sign | The processing agreement (art. 28 GDPR; art. 9 FADP, the operator being a Swiss company): the organisation controls its working-time records, we process them |
| [works-council-sheet.md](works-council-sheet.md) | Ours, handed to the customer | One page a works council can check rather than trust: what the employer sees, and what it can never see |
| [dpia-template.md](dpia-template.md) | The **customer's** document (art. 35) | Prefills the parts that describe LifePete so their DPO starts from facts |
| [terms.md](terms.md) | Ours, accepted by every account | The terms of service: as is, no indirect loss, one cap shared with the DPA, Swiss law |
| [mail-words.md](mail-words.md) | The owner's, to read | What PRIVACY.md and the four above are to say before LifePete sends its first mail |
| [authenticator-words.md](authenticator-words.md) | The owner's, to read | What PRIVACY.md is to say before anybody is offered an authenticator app |
| [email-words.md](email-words.md) | The owner's, to read | What PRIVACY.md, the README and the first three above are to say before people sign in by email |
| [google-words.md](google-words.md) | The owner's, to read | What PRIVACY.md, the README, the landing page and the first three above are to say before people sign in with Google |
| [github-words.md](github-words.md) | The owner's, to read | The same for GitHub, on top of Google's |
| [microsoft-words.md](microsoft-words.md) | The owner's, to read | The same for Microsoft, on top of both |

## How much they promise

Decided by the owner on 2026-12-08: an early company promises the legal
minimum and disclaims what the law lets it disclaim. So the DPA keeps
what art. 28 GDPR and art. 9 FADP require and what the product already
does, and nothing more: breach notice "without undue delay" with no hour
count, audits by documents and written answers first with an inspection
only where those do not suffice, and the retention period's length the
controller's own choice. The terms take the strongest disclaimers that
hold up. What no contract can remove stays: liability for intent and
gross negligence, a consumer's mandatory rights, and the duties data
protection law puts on a processor directly.

## The marker

Where the final text needs a lawyer, the draft does not ask the question: it
writes the conservative position a small processor can keep, and marks it
*(interim; for counsel)*. That one marker, in that form, is the list of what
counsel has to look at. A position is replaced, never left as a question, and
a new one carries the marker until counsel has read it.

## What is still open

**Counsel review** is the open step:
[#352](https://github.com/lanterno/beats/issues/352), with the legal facts to
re-check and when each was last checked. When counsel signs these off, the
markers go and the files move to `docs/`.

Besides it, the operator fills the [operator: …] brackets once the company is
registered in Switzerland: its name, seat, address, register number and
contact address; the database provider's backup window; whether it names
an EU representative (art. 27 GDPR); and the date the terms are first
published.

The terms bind nobody until the product shows them: published at a URL on
lifepete.com, linked from the site's footer and the apps, and accepted when
an account is created (one line under the sign-up button, with the date of
the version accepted kept on the account), with existing accounts told by
email and in the app 30 days before they apply. None of that is built.

Every claim in the works-council sheet is meant to be checkable against the
running product and the open source. That is the point of it, and it is only
true while the claims match what the code does, so the documents are re-read
whenever a decision changes what an organisation sees, reads or keeps. They
were last re-read against the code on 2026-12-08, through decision 36 of
[docs/organisations.md](../../docs/organisations.md) and the operator's
control plane ([docs/backoffice.md](../../docs/backoffice.md)), with two
changes decided that day and built the same day: a member reads the audit-log
entries about them, and a balance adjustment the employer enters never
replaces the member's own. Until both have shipped, the documents say more
than the product does.

## If you are editing these

Brackets mark what is filled in later, and stay until then: the customer's
own details, and the operator's facts as above. A fact about the product is
not one of them: it is written in, as dpa.md's regions are.

Do not add a claim about what the product does without checking it against
the code and the files that describe it:
[docs/organisations.md](../../docs/organisations.md) for what an
organisation sees, [PRIVACY.md](../../PRIVACY.md) for who else does (the
operator, the hosting providers, the coach) and [DATA.md](../../DATA.md)
for what is stored. Where they disagree, the document says what the code does
and the disagreement goes into a roadmap. A sheet whose purpose is "verify this
yourself" fails completely the first time a reader finds one sentence that
is not true.
