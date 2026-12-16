# The words to change before the first mail

**A draft for the owner, in force nowhere.** PRIVACY.md on `main` is the page
lifepete.com links to, so pushing a change to it publishes it. Today it says, and it is
true, that LifePete sends no email. These words go in **before** `mail_from` is set and
not after; early does no harm. They assume Cloudflare sends the mail and that security
mail is sent ([sign-in.md](../sign-in.md), decisions 3 and 5). With another sender its
name changes, and without security mail every sentence about a notice goes.

## PRIVACY.md

**Who can see your data**, an organisation. *"your account's name and email address as
they were when you joined"* becomes:

> your account's name and an email address, as they were when you joined: the address it
> invited, or your account's main one if you joined by a link. It also sees whether you
> have confirmed that address, then or since.

In the same entry, *"LifePete sends no email and, since it cannot verify an email address,
never hands the way in to whoever holds one"* becomes:

> LifePete mails you none. The app tells you who has invited an address once you have
> confirmed it, but never gives you the link. An invitation to an address takes the link
> and an account with that address, confirmed or not, so an address alone lets nobody into
> an organisation. A link made for no address in particular lets in whoever holds it, or
> lets them ask to join.

**What I see**, the figures across everyone. *"each account's address, the day it was
created and last seen"* becomes:

> each account's addresses, when each was confirmed, and those taken off it in the last 30
> days; the day it was created and last seen

**A new entry in the same list**:

> - **The provider that sends LifePete's mail** (Cloudflare, a US company). It sees the
>   address a mail goes to and its text. The copy of each mail that it can keep for about a
>   week is switched off. For 31 days it keeps a record of each mail: the address, the
>   subject, which says what the mail is about, when it was sent and whether it arrived. An
>   address that refuses mail, or whose owner marks one as spam, goes on a list of those it
>   no longer writes to, for a day, a week or until I take it off: write to me if your
>   mails have stopped. See [Mail](#mail).

**A new section, *Mail*, after *Authentication***:

> LifePete writes to you for two things. **A code**, to show that an address is yours: when
> you make an account, and when you add or confirm an address. And **a notice**, to the
> addresses you have confirmed, when something that opens your account changes: a passkey,
> a linked sign-in or an address is added or removed, your main address changes, a removal
> is waiting or was called off, an assistant is connected, a device is paired, your
> authenticator app is turned on or off, or somebody types five wrong codes from it. An address
> you remove is told of that, and for 30 days may be told if a way to sign in is to be
> removed. A removal that waits is mailed when it is asked for, with the day it happens, and
> not again on that day. Nothing else is mailed: no news, no reminders, no invitations, and nothing to
> your clients.
>
> The mails come from pete@mail.lifepete.com, and an answer reaches me. They are plain text, with no pictures, no tracking, and no link that signs you in. A
> code goes to whatever address somebody types, so you may get one you didn't ask for:
> ignore it. Nobody from LifePete will ever ask you for a code.
>
> LifePete keeps the address a code went to and a keyed hash of the code for ten minutes;
> while you are signing up, with the name you typed, for up to half an hour. For 48 hours it
> counts how many codes went to a mailbox and were asked for from a network, and how many
> notices an account was sent, each under a keyed hash that is new every day. An address
> you take off your account is kept for 30 days with its dates, and so is a main address you
> never confirmed once another takes its place, so that I can find your account if somebody
> else did that. A confirmed address that is no longer the main one stays on your account
> until you remove it.
>
> A LifePete you host yourself sends mail only if its host sets a mail server, and through
> that one.

**Authentication**. After the sentence on what single sign-on stores:

> Beats also stores each address you have confirmed, and when.

*"the removal waits seven days, in which the app tells you about it and you can keep it"*
becomes:

> the removal waits seven days, in which you can keep it. The app tells you about it, and
> so does a mail, if you have confirmed an address.

**Connected assistants**. *"a passkey that was added and a sign-in that was linked"*
becomes:

> a passkey or an address that was added and a sign-in that was linked

and the two sentences after it:

> When a passkey or a linked sign-in is to be removed, it tells you until it is gone or you
> keep it. It says nothing of a token you made, a passkey you added, an address you
> confirmed or a sign-in you linked in that same browser, nor of the passkey and the
> address you made your account with there

**Your rights, deletion**. *"from the address on your account"* becomes:

> from an address on your account, one you have confirmed if you have any. If you confirmed
> it in the last seven days, or it was taken off your account, I write to your other
> addresses first.

In the list of what is deleted, after *"the account itself with its passkeys and sign-in
identities"*: *", addresses"*. After the list:

> The counts of mails go by themselves within 48 hours, and the mail provider's record of
> those sent to you within 31 days, which I can't delete sooner. If your address is on its
> list of those it no longer writes to, I take it off.

That last step is by hand, and goes into the erasure's runbook. *"together with the name
and email address it knew you by"* becomes:

> together with the name and email address it knew you by, and whether you had confirmed it

## DATA.md

It describes the code already. What is left: *"where mail is sent, which it is not yet"*
loses its second half, and the table in *Where data lives* gets a row: *Mail*, Cloudflare
Email Sending, or the server `MAIL_SMTP_URL` names; for 31 days each mail's address,
subject, time and whether it arrived, and the addresses it no longer writes to.

## The other drafts here

- **dpa.md**, sub-processors, after Proton: *"Cloudflare (sends the service's mail, US): a
  member's email address, the text of a code or a security notice, and for 31 days a record
  of each mail (address, subject, time and whether it arrived). An address that bounced or
  complained stays on its suppression list for a day, a week or until removed. The copy of
  a mail's text is switched off. No entry, absence, contract or note is in a mail."* And Cloudflare beside
  Anthropic where it says who is outside the EEA. **If an agreement is signed with
  anybody, they are owed notice of this first.**
- **dpa.md, dpia-template.md, works-council-sheet.md**, wherever the roster's fields are
  listed, and wherever those of somebody asking to join are: *"and whether the address is
  confirmed"*. The works council's sheet says that its
  list is the entire one.
- **terms.md § 2** says *"We write to it about your account and about these terms."* It
  becomes *"We write to it to confirm it, about the security of your account and about
  changes to these terms."*
- **terms.md § 11** keeps its promise of a mail 30 days before the terms change (decided
  2026-12-16). Nothing sends one yet: it is built before they first change, and the section
  above names it then.
