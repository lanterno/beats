# The words to change before people sign in by email

**A draft for the owner, in force nowhere.** PRIVACY.md on `main` is the page
lifepete.com links to, so pushing a change to it publishes it. These words go in
**before** `email_sign_in_enabled` is set (terraform/README.md, *Signing in by email*).
[mail-words.md](mail-words.md) and [authenticator-words.md](authenticator-words.md) go
first: the three change the same sections, and this one is written on top of them. It is
independent of [google-words.md](google-words.md). DATA.md describes the code already.

## PRIVACY.md

**Authentication**, a new paragraph:

> You can also sign in with **a code sent to an email address**. An address opens your
> account only if you made the account with it or said that it may, and you can take that
> back. Whoever can read its mail can then get in, unless you have an authenticator app on:
> if an employer or a school runs the mailbox, that includes them. Beats keeps since when
> the address may sign you in. It does not keep that you used it: a code that was typed is
> deleted, and what is left for two days is a count of codes for each mailbox, network and
> sign-in, under a keyed hash that is new every day. If you sign in with an address that no
> account has, Beats asks whether to make an account or to let the address open the one you
> have, and keeps the address for up to half an hour while you decide.

On removing a way in, wherever a passkey and a linked sign-in are named together, an
address is named with them. For an address:

> It stays on your account, and stops signing you in.

On the authenticator app, *"is asked for after a provider and never after a passkey"*
becomes:

> is asked for after a provider or a code by email, and never after a passkey

**Mail**. The codes' list, *"when you make an account, and when you add or confirm an
address"*, becomes:

> when you make an account, when you sign in by email, when you add or confirm an address
> or let one sign you in, and when you confirm that it's you

and the notices' list gains:

> an address is let sign you in, or no longer does

After that list:

> The address itself is told when an account is made with it, or when it is let open one.

**Who can see your data**. To the mail provider's entry:

> Its record shows that a code was sent to you, and so that you may have signed in that
> way, for 31 days.

To an organisation's entry:

> That an address signs somebody in to their own account gives it nothing in an
> organisation, and the organisation isn't told.

**Logs**, beside what the host's request log keeps:

> It names the address of ours that was called, so for 30 days it shows that somebody
> signed in by email, and not who.

**Connected assistants**, on what the web app tells you of: *"a passkey or an address that
was added"* becomes *"a passkey or an address that was added, an address that was let sign
you in"*.

## The other documents

- **dpa.md**, security, and **dpia-template.md**, *Processor compromise*: *"passkey
  (WebAuthn) sign-in"* becomes *"sign-in with a passkey (WebAuthn) or with a code sent to an
  address the person has confirmed, after which an authenticator app is asked for where they
  have one on; no passwords"*. With Google on, google-words.md's sentence names all three.
  **For counsel:** an organisation can't keep its members from signing in by email, nor
  require the app of them.
- **works-council-sheet.md**, **terms.md**: nothing in them becomes untrue.
- **README.md**: *"Sign in with a passkey and start a timer"* becomes *"Sign in with a
  passkey or a code by email and start a timer"*.
- **The landing page** says *Passkey-only*, as google-words.md has it.
- **The Play Console's answer** on how accounts are made (`companion/store/README.md`,
  *Account creation*): *"On the LifePete website (lifepete.com) with an email address, and a
  passkey or a code sent to that address; the app is then paired with a one-time code."* It
  is changed in the console too.
