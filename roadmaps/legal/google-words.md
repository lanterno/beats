# The words to change before Google is on

**A draft for the owner, in force nowhere.** PRIVACY.md on `main` is the page
lifepete.com links to, so pushing a change to it publishes it. These words go in
**before** the real value of `beats-oidc-providers` is added (terraform/README.md,
*Sign-in providers*). They assume that mail is on. DATA.md describes the code already.

## PRIVACY.md

**Who can see your data**, a new entry:

> - **Google, if you sign in with it.** Google learns that you use LifePete and when you
>   signed in, and it runs that account: whoever gets into your Google account gets into
>   LifePete too, and an authenticator app only holds them up, as it does with an address. If an employer or a school gave
>   you the Google account, they can do the same. LifePete sends Google nothing from your
>   account, and asks it who you are: your name and address, which come with your picture
>   and your language, and those two it doesn't keep. It asks for none of your mail, contacts
>   or calendar, which is a connection of its own.

**Authentication**. *"A deployment can also offer **single sign-on** through an OpenID
Connect provider (Google, Microsoft, Keycloak, …) as another door beside the passkey"*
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

**Mail**, after the list of notices:

> One more goes to an address that may not be on your account: if a Google account is
> linked to a LifePete account, or used to make one under another address, its own address
> is told.

## The other documents

- **dpa.md**, security, and **dpia-template.md**, *Processor compromise*: *"with a code sent
  to an address the person has confirmed"* becomes *"with a code sent to an address the person
  has confirmed, or with the person's own Google account"*, *"from signing in by email"*
  becomes *"from signing in by email or with Google"*, and *"lifepete.com configures no single
  sign-on provider, and"* goes. Google is no sub-processor by this: the person has their own
  agreement with it, and nothing of the organisation's is sent there. **For counsel:** whether
  a customer's DPO will read it so.
- **works-council-sheet.md**, **dpia-template.md** (the mailbox's row) and **dpa.md** (the
  controller's own mailbox): what they say of a mailbox the employer runs is true of a Google
  account it runs, and says so.
- **README.md**: *"Sign in with a passkey or a code by email and start a timer"* becomes *"Sign
  in with a passkey, a code by email or Google and start a timer"*, and *"Passkey sign-in"*
  becomes *"Sign-in with no password to lose"*.
- **The Play Console's answer** on how accounts are made (`companion/store/README.md`,
  *Account creation*): *"On the LifePete website (lifepete.com) with an email address, and a
  passkey or a code sent to that address, or with a Google account; the app is then paired
  with a one-time code."* It is changed in the console too.
