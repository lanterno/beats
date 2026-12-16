# The words to change before authenticator apps are on

**A draft for the owner, in force nowhere.** PRIVACY.md on `main` is the page
lifepete.com links to, so pushing a change to it publishes it. These words go in
**before** `second_factor_enabled` is set (terraform/README.md, *Authenticator apps*);
early does no harm. DATA.md says it already. Nothing here names a new recipient: nobody
but LifePete has a part in it.

## PRIVACY.md

**Authentication**, on single sign-on. *"and nothing in your account behaves differently
for it"* becomes:

> and nothing in your account behaves differently for it, except that an authenticator
> app, where you have one on, is asked for after a provider and never after a passkey

**A new paragraph after that one**:

> You can also turn on **an authenticator app**. LifePete keeps the secret it shares with
> your app, encrypted under a key that is not in the database, when you turned it on, which
> half minute the last code you used belongs to, so that no code works twice, and a hash of
> each recovery code you haven't used. While a sign-in waits for its code, for ten minutes
> at most, it keeps a hash of what your browser holds for it, when the sign-in began and
> when the way in you used was added. For up to two days it counts how many codes were
> tried for your account and in each sign-in, under a keyed hash. If you ask for the app to
> go and that takes seven days, it keeps the same two dates as for a passkey. If somebody
> who is signing in turns it off at once, it keeps when another can be turned on, a day
> later. Nothing records that or when you used it, beyond that half minute.

**Connected assistants**, on what the web app tells you of. *"It does the same for a
passkey that was added and a sign-in that was linked"* becomes:

> It does the same for a passkey that was added, a sign-in that was linked and an
> authenticator app that was turned on or off

**Export**, the list of what is not in it. After *"sign-in identities"*:

> an authenticator app and its recovery codes

**Deletion**, the list of what is deleted. *"the account itself with its passkeys and
sign-in identities"* becomes:

> the account itself with its passkeys, sign-in identities and authenticator app

## The other documents

Nothing in [dpa.md](dpa.md), [works-council-sheet.md](works-council-sheet.md),
[dpia-template.md](dpia-template.md) or [terms.md](terms.md) becomes untrue, and an
organisation sees nothing of it. What the first and third say of signing in changes with
the first provider ([sign-in.md](../sign-in.md), step 5), and can name the app then.
