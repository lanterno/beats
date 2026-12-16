# The words to change before Google is on

**A draft for the owner, in force nowhere.** PRIVACY.md on `main` is the page
lifepete.com links to, so pushing a change to it publishes it. These words go in
**before** the real value of `beats-oidc-providers` is added (terraform/README.md,
*Sign-in providers*). They assume that mail is on, so
[mail-words.md](mail-words.md) goes first, and
[authenticator-words.md](authenticator-words.md) with it: the three change the same
section. DATA.md describes the code already.

One sentence can go in today, since `/sign-in` is there without Google. **The website**,
*"When you sign in from the home page, the page reloads into the app, so the script is gone
before you get there"* becomes:

> Signing in has a page of its own, which loads without it.

## PRIVACY.md

**Who can see your data**, a new entry:

> - **Google, if you sign in with it.** Google learns that you use LifePete and when you
>   signed in, and it runs that account: whoever gets into your Google account gets into
>   LifePete too, unless you have an authenticator app on. If an employer or a school gave
>   you the Google account, they can do the same. LifePete sends Google nothing from your
>   account, and asks it who you are: your name and address, which come with your picture
>   and your language, and those two it doesn't keep. It asks for none of your mail, contacts
>   or calendar, which is a connection of its own.

**Authentication**. *"A deployment can also offer **single sign-on** through an OpenID
Connect provider (Google, Microsoft, Keycloak, …) as a second door beside the passkey"*
becomes:

> You can also sign in **with Google**, and a LifePete you host yourself can offer any
> other OpenID Connect provider

At the end of that paragraph's part on the name and address the provider tells, after
*"never used to match an account to one"*:

> . The first time you come with one that no account knows, LifePete asks whether to make
> an account or to link it to the one you have. Until you say, for ten minutes, or up to
> half an hour while you wait for a code, it keeps what the provider said of you, also if
> you then do neither. If you make an account, the address becomes its main one: Google's
> word is enough for a Gmail address or one at a domain that Google runs, and any other is
> confirmed by a code. You can give another address instead. An organisation you join is
> shown your account's main address.

**Mail** (the section mail-words.md adds), after the list of notices:

> One more goes to an address that may not be on your account: if a Google account is
> linked to a LifePete account, or used to make one under another address, its own address
> is told.

and in the sentence on what is counted, *"how many notices an account was sent"* becomes
*"how many notices an account or a Google address was sent"*.

## The other documents

- **dpa.md**, security: *"passkey (WebAuthn) sign-in — lifepete.com configures no single
  sign-on provider, and SSO per organisation is not built (#342)"* becomes *"sign-in with a
  passkey (WebAuthn) or with the person's own Google account, after which an authenticator
  app is asked for where they have one on; no passwords; SSO per organisation is not built
  (#342)"*. Google is no sub-processor by this: the person has their own agreement with it,
  and nothing of the organisation's is sent there. **For counsel:** whether a customer's DPO
  will read it so. An organisation can't require the app of its members, nor keep them from
  signing in with Google.
- **dpia-template.md**, *Processor compromise*: the same words.
- **works-council-sheet.md**, **terms.md**: nothing in them becomes untrue.
- **README.md**: *"Sign in with a passkey and start a timer"* becomes *"Sign in with a
  passkey or with Google and start a timer"*, and *"Passkey sign-in"* becomes *"Sign-in with
  no password to lose"*.
- **The landing page** says *Passkey-only*. *No passwords* is true with Google and without
  it, so it can change today.
- **The Play Console's answer** on how accounts are made (`companion/store/README.md`,
  *Account creation*): *"On the LifePete website (lifepete.com) with an email and a passkey,
  or with a Google account; the app is then paired with a one-time code."* It is changed in
  the console too.
