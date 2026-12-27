# The MCP server

An assistant the person already uses (claude.ai, Claude Desktop, Claude Code,
an editor's assistant) can read their LifePete figures through one standard
door: the Model Context Protocol. Ask it "how is my week against the
contract?", "what did I work on for Acme last Tuesday?" or "what does Acme owe
for March?" and it answers with the figures the app shows. If the person lets
it, it also starts, switches and stops their timer when they say so, leaves
notes on their projects and sessions for the assistant that works there next,
and asks for a past session, a day off or a week's plan, which the person
approves in the app before anything is written. Nothing else can be changed
through it. The assistant is connected by signing in to LifePete, on a page
where the person chooses what it may do, or with a token made in Settings for
one that cannot sign in. Designed 2026-12-13 and decided by the owner the same
day; built 2026-12-15. What is not built is planned in
[roadmaps/mcp.md](../roadmaps/mcp.md).

## Decided by the owner, 2026-12-13

1. **One set of tools, two doors.** Pete keeps calling his tools in process;
   the MCP server opens the same tools to outside assistants. The registry
   both read is [docs/pete.md](pete.md), *Pete's tools*. Pete does not go
   through MCP: it would add a network hop, a token sent on every chat turn
   and a beta to the chat path, and lose the per-turn tool cap and budget the
   chat loop holds.
2. **Reads only.** Writes come later, behind a scope of their own: a client
   may or may not ask the person before a call runs, and a write is safe to
   expose only once the server itself can refuse what the person did not mean.
   The timer is the first of them (44 to 55), notes the second (56 to 67), and
   the changes the person approves the third (68 to 85).
3. **The person's own figures**, without an organisation's record, biometrics,
   calendar or coach memory (*What it reads*, below). Billing was kept out with
   them until version 2 (100).
4. **A pasted bearer token first**, and signing in (OAuth) after it (86 to 99).
5. **Every account.**

Decided while building it, 2026-12-15:

6. **The timezone is on the URL** (`?tz=Europe/Berlin`), as every other route
   takes it, and Settings writes it into the URL it hands out with a token.
   Without one, UTC, but for an assistant that signed in (97).
7. **`/api/mcp` takes an MCP token and nothing else.** A session would work,
   but what it read would not be on the token page the person revokes access
   from.
8. **GET and DELETE answer 405.** The server is stateless, with no
   server-to-client stream and no sessions to end, and the SDK would otherwise
   hold a GET open until the request timed out.

Decided by the owner for version 2, 2026-12-15:

9. **Sign out everywhere includes assistants.** It ends every session and
   revokes every token, unless the person ticks *Keep my assistants
   and API keys* as they sign out. The operator's sign-out, the answer to a
   taken-over account, has no such choice.

Decided while hardening the token, 2026-12-15:

10. **A fresh sign-in guards every lasting credential, not only this one.**
    Making a token asks for a sign-in from the last ten minutes, and so do
    adding a passkey, linking a single sign-on identity and, since
    2026-12-16, pairing a device: if the first two were easier, a stale session would add its own passkey and use it to make a
    token.
11. **No token without an end.** 30 days, 90 or a year, and 90 days unused
    ends any of them; "never" is not offered, since a pasted token leaks. A
    token made before lifetimes existed gets the default, counted from the day
    it was made.
12. **The checksum is for scanners only.** The API finds a token by its hash
    and never checks its shape, so tokens made before the checksum keep
    working.
13. **The back office sees a token's dates, never its name**, what it may do,
    or what its assistant changed, asked to change or wrote down. The name is
    something the person wrote, and the rest is between them and their
    assistant.

Decided while giving the answers figures and pages, 2026-12-15:

14. **A cursor is for one list only.** Sent with other arguments it is refused
    rather than read: its place means nothing in another list, and the answer
    would look whole while it was not. For the same reason a project name that
    matches nothing, a range that ends before it starts and an empty search
    are refused, not answered with "no sessions".
15. **A refusal carries no figures.** A tool that could not work its answer
    out (the score, the patterns) says so in a result marked `isError`.
16. **The figures say everything the text says.** Claude Code shows its model
    the figures and not the text, so neither form may lean on the other.
17. **An archived project gives way to an active one of its name.**
    `get_beats` finds it by name only when no active project has that name, so
    an old project's hours are never added to a new one's. Its id always finds
    it.
18. **What is left of a contract's week is the page's *Remaining***, never the
    goal less the hours worked: hours logged before the contract began are in
    the week's hours and meet nothing it expects. When the contract cannot be
    read, what is left is not stated.
19. **An account has a ceiling beside each token's**, so ten tokens are not
    ten times the load.
20. **Only a web page's `Origin` is checked**, against the API's one CORS
    list. Desktop assistants and editors send none, `null` or a scheme of
    their own, and a second list would be one more to forget.
21. **A session entered for the person is marked, its author never named.**
    The assistant needs to know that the words are not the person's; whose
    they are is not for its provider.
22. **What the person could not see, an assistant is not given.** Characters
    the app draws nothing for are dropped, at the cost that a word with one
    inside it is printed without it and not found by searching for it as
    printed.

Decided while adding the reads of a year, a run of weeks and the rest,
2026-12-15:

23. **A limit is refused, never cut to.** 27 weeks of the ledger is an
    error naming 26, since 26 given for 27 would read as the whole.
24. **Nothing from the daemon is missing data, not zero.** Flow is null, and
    the text says why. Its average is the Insights page's, distractions
    counted as 0, and their number is given beside it.
25. **A member's approvals are read for the member, not through their role.**
    The organisation's routes answer a decider with everyone's, so the tool
    has a reader of its own, bound to the person (`MongoOwnApprovals`). It
    names nobody: the person's own screens say who decided, but who that is
    is not for the assistant's provider, as with an entered session (21).
    Only the organisations they are in now are read, as the routes refuse a
    former member too.
26. **Holidays and booked days off are one answer**, `get_days_off`, because
    "when am I off?" is one question. A day that is both is listed once, as
    the holiday. A public holiday the employer does not give is listed apart,
    so it is not taken for a day off.
27. **What a person or an employer wrote about a day stays out**: a company
    holiday's name, a day off's type and note, an adjustment's note. So do the
    app, the repository and the language behind a flow reading. The figures
    answer the question without them.
28. **A day job with nothing to give is named, with the reason**
    (`left_out`): no contract, no entitlement, a year before counting began.
    Left out in silence, it would read as a job with no days off.
29. **One ledger is one project's.** Two projects of one name are refused with
    their ids rather than one of them picked.

Decided while adding resources and prompts, 2026-12-15:

30. **A resource repeats a tool or a page, never a figure of its own.** The
    week and a ledger are their tools' text, and a timesheet is the project
    page's CSV, so an attached figure and an asked-for one agree.
31. **The timesheet says "day off", never which type.** The page's CSV prints
    vacation, sick or other, for the employer it is made for. An assistant is
    told as little of a day off here as everywhere else (27).
32. **A project's name is in a resource's title and nowhere else in the
    list**, since without it the person could not tell one from the next.
    Addresses carry ids, and descriptions are fixed, as a tool's are.
33. **A prompt takes no arguments and holds nothing stored.** It is one
    message in the person's voice, the same for everyone, naming the tools to
    call. It asks only for figures the tools give: the move of a week's
    balance is last week's, because this week's is not known until it is over.
34. **What is not there is one refusal.** An id that does not exist, somebody
    else's project, a month outside the contract and an address of no known
    shape get the same sentence, so the answer never says that a project is
    another person's.
35. **`get_projects` gives each project's kind and id.** An address takes an
    id, and a day job cannot be told by its goal: a contract term that owes no
    hours leaves it without one.
36. **No argument completion.** The protocol lets a client ask the server to
    finish an id or a month as it is typed, and no Claude client is known to
    ask.

Decided while letting a token be limited to some projects, 2026-12-15:

37. **A token's projects are chosen when it is made and never edited.** An
    assistant that should read others gets another token. No list is every
    project, those made later included; an empty one is refused.
38. **A figure over all the work is withheld, not recomputed.** The score, the
    patterns, the nudges and focus take in everything the person did. Over
    some projects each would be another figure under the same name, so a
    limited token is not offered them.
39. **A limited answer says that it is partial**, so three hours on the
    projects given are not reported as the whole day. It does not say what is
    missing, or that anything is, but for a contract that counts hours on
    projects not given (116). The timesheet's CSV alone says nothing: it is
    one project's whoever asks.
40. **A project outside the list is one that does not exist**: asked for by
    name or id, it gets the refusal a made-up one gets, as in 34.
41. **A merge is followed for whoever was still on the source.** The two
    projects are one from then on, so a token given the source reads the
    target, the hours the person already had there included. A token whose
    owner had been taken off the source had stopped reading it, and stays
    stopped: an admin's merge does not give it a project the person never
    did. The merge's audit entry says nothing of tokens, since whether a
    member uses an assistant is not the organisation's to know.
42. **Leaving a project ends the token's reading of it, and the copy a deleted
    organisation hands back is not given.** That copy is a new project nobody
    chose, and it also goes to members who had left. The person makes another
    token.
43. **An API that does not know the limit refuses a limited token.** It would
    otherwise ignore the list and read every project, during a rollout or
    after a rollback (*The token*).

Decided by the owner for version 2, 2026-12-15:

44. **The assistant never starts or stops the timer by itself.** Many people
    run Claude Code on several projects at once, so a session starting or
    ending says nothing about what the person is working on. The assistant
    does it when the person says so, in the moment or as a standing
    instruction that suits how they work. LifePete tracks the person and never
    an agent: the person and their assistant set the rule for when the timer
    runs, and LifePete records the timer, as it records one started by hand.

Decided while letting an assistant run the timer, 2026-12-15:

45. **What a token may do is chosen when it is made and never edited**, as its
    projects are (37). Reading is not a choice: every token has it. Only a
    permission that some tool asks for is offered, since any other would be
    given without knowing to what.
46. **Pete changes nothing.** He answers inside the app, where the person has
    the timer in front of them, so the tools that change it are on the
    assistants' door alone.
47. **No tool takes a time.** A start, a switch and a stop are now, by the
    server's clock. With a time, a start would be a way to log hours already
    past, which is a change to figures, and those the person approves (68).
48. **The timer needs no confirmation on LifePete and no key against a
    repeat.** A start or a stop is put right in the app in a click, and each
    tells the client that it changes something, so the client can ask first. A
    call sent twice does no more than one: starting where the timer already
    runs, or stopping when none does, changes nothing and says so.
49. **A start never takes the place of a running timer.** It is refused with
    the project the timer is on, and `switch_timer` is a tool of its own, so a
    session is closed only by a call that says it closes one. A stop can name
    the project it means, and then leaves a timer on any other alone.
50. **A switch is one change, and what was done is always said.** Whatever
    would refuse the start is asked before the stop, so a refused switch leaves
    the timer running. Should the start fail after the stop all the same, the
    answer names the session that was stopped, so nobody takes the timer to be
    running still.
51. **The organisation is not told.** An entry an assistant started on its
    project is the member's entry, like any other: nothing on the session, in
    the organisation's record or in its audit log says otherwise. The member
    asked for it, and whether they use an assistant is not the organisation's
    to know (41, and decision 37 in [organisations.md](organisations.md)). The
    person's own record is where an assistant's changes are named.
52. **The record is the person's alone, and goes after 90 days.** An assistant
    cannot read it. It outlives the token, whose name it keeps, so revoking an
    assistant does not hide what it did. The account's export leaves it out: a
    backup is for restoring, and holds no tokens either.
53. **A limited token is told that a timer runs outside its projects when that
    is why it cannot start one**, and never on which. This is the one exception
    to 39: an account has one timer, and a start refused without the reason
    would be tried again.
54. **A directory is looked for among all the person's projects, then kept to
    the given ones.** Matched against the given ones alone, a directory of
    another project inside one of theirs would be answered with the project
    around it, and the hours would go to the wrong one.
55. **One timer an account is held by the database**, not only by looking
    first: two starts at once both find nothing running. The second is refused
    as any other start is.

Decided by the owner for version 2, 2026-12-15:

56. **Assistants leave notes, for agents to read later as well as people.** A
    note says what was done, where it stands and what comes next, in a shape
    the next agent can pick up. The person still types no free text into the
    app: it shows and deletes these notes and has no box to write one.

Decided while letting an assistant leave notes, 2026-12-15:

57. **Leaving notes is a permission of its own.** A token may run the timer,
    leave notes, both or neither. Reading notes needs none: every token reads
    those on the projects it is for, whichever assistant wrote them, and so
    does Pete.
58. **A note is never the person's words.** It is kept in a collection of its
    own and not in the session, and shown and read back with the assistant's
    name. `search_beats` does not search it. No assistant edits or deletes one,
    its own included: it leaves another to correct it, and only the person
    deletes.
59. **Too long is refused, never cut**, as a limit is (23). The assistant can
    shorten what it wrote; whoever reads half a note does not know what the
    other half said.
60. **A note is on one thing**, a project or a session, and never on both. One
    on a session has the session's project, whatever happens to the session
    later. The running session can have notes. So can one in an approved month,
    since a note changes no figure and is in no record the approval closed.
61. **It needs no confirmation on LifePete, and the assistant sends no key.** A
    note overwrites nothing and is deleted in a click. The same note from the
    same token within ten minutes is the first one, sent again because a client
    heard no answer; later than that it is taken as meant.
62. **200 notes a UTC day for an account**, its assistants together. Nobody
    works through so many hand-overs; a loop would.
63. **No note is in a prompt of Pete's.** It reaches him, or an assistant, only
    as a tool's answer, where it stands as a record of what an assistant said.
    The next step in it is a proposal for the person to confirm.
64. **On a project the person has left, notes are read by the person alone.**
    No tool gives one, not even beside a session still listed there, so what
    `get_notes` leaves out cannot be read another way. The person still sees
    and deletes them.
65. **The organisation is not told**, as of the timer (51). A note on its
    project is the member's: no route of the organisation's shows it or says
    that there is one.
66. **A note is kept until the person deletes it or the session it is on, and
    is in the backup.** It is content, where the record of changes (52) is only
    a trace of what was done. Revoking the token leaves it.
67. **A list of sessions shows the start of the latest note on each**, and
    counts the others, so that fifty sessions still fit in one answer.
    `get_notes` gives every note whole.

Decided while letting an assistant ask for a change to the figures, 2026-12-15:

68. **The tool asks, and the person's approval on LifePete is what writes.** A
    past session, a day off and a plan change the figures the person is paid or
    judged by. A client may or may not ask before a call runs, and something
    the assistant read can make it call, so the question is LifePete's own, on
    a page of its own, and only a signed-in session can answer it.
69. **It waits on no client.** Some clients can show the person a link the
    server sends (*The link*, below), and one that can is asked to. One that
    cannot gets the same link in words, and it leads to the same page. The
    approval is on LifePete either way, so these tools are offered to every
    client.
70. **A request is figures and ids.** No tool takes a reason or a note, so the
    page the person approves on carries no words that reached the assistant
    from somewhere else. The one name on it that is the assistant's is the one
    it has in Settings: the person's own for a token, and for one that signed in
    the name it gave itself, with the site it comes from (89).
71. **Asking is a permission of its own**, `write:time`, though it writes
    nothing: an assistant that may ask can put questions in front of the
    person. A token made before it does not gain it (45).
72. **What the write would refuse is refused when it is asked for, and checked
    again when it is approved.** The first is so that the assistant hears it at
    once and the person is not shown what cannot work. The second is the one
    that counts.
73. **A decided request is not asked again by sending the same call.** That
    call is how the assistant learns the outcome. If it made a new request once
    some minutes had passed, a session approved in the morning and asked about
    at noon would be put to the person a second time and, approved again, be
    there twice. Asking anew takes `ask_again`, for when the person has decided
    and wants to be asked once more.
74. **A request waits 24 hours and is gone two days after that.** An older one
    is of a moment the person has left behind. The two days are so that a link
    opened late says what became of it, and an assistant that asks late is
    told. The lasting trace of an approved one is its row in the record.
75. **An approval the app refuses leaves the request waiting.** A month
    approved meanwhile can be reopened, and the request then still works.
76. **A request goes with its token.** Revoking an assistant, or signing out
    everywhere, is also a no to what it had asked for: such a request is
    neither shown nor approved.
77. **Approving takes the session and no fresh sign-in.** It writes what the
    same session can write by hand. A fresh sign-in guards what outlives the
    session (10).
78. **The tools check what the app leaves to its dialogs.** The app's routes
    take a session of any length and an absence on any day, since the person
    sees what they pick. A tool refuses a session over 24 hours or not yet
    over, a day off on a weekend, a holiday, a day outside the contract or a
    day marked already, and a target that is not a half hour from 0.5 to 80. A
    day marked already is refused because writing it again would replace the
    person's entry, its note with it. A target of zero is refused because it
    removes one, which is the person's to do.
79. **An overlap is shown to the person and not refused**, as the app lets them
    log one session over another by hand. The assistant is not told of it: the
    other session may be on a project it was not given.
80. **No hour is guessed.** A time the person's clocks skipped is refused, and
    so is one they showed twice, with the two offsets to choose from.
81. **20 requests wait at once for an account**, its assistants together, which
    is more than a person would read through.
82. **The organisation is not told**, as of the timer (51). An approved session
    or day off on its project is the member's like any other, and no route of
    the organisation's shows that an assistant asked.
83. **A request does not follow its project** when that is merged into another
    or handed back, as the record and the notes do. Approving it answers that
    the project was not found, and the assistant asks again. One lives three
    days at most, and is in no backup either.
84. **An approved plan is a row in the record for each project it named**, so
    that every row names the project it is about.
85. **No other site may put the app in a frame.** A hidden one could have the
    person press Approve without seeing it. `ui/firebase.json` and
    `ui/nginx.conf` send `frame-ancestors 'none'` with every page.

Decided while letting an assistant sign in, 2026-12-15:

86. **An assistant that signs in has a row beside the pasted tokens**, its
    grant, in the same collection. So the list in Settings, the ten an account
    holds, the lifetime, the 90 days, revoking, a sign-out everywhere, a
    suspension, an erasure, the projects, the permissions and the two ceilings
    on calls hold for it because they hold for the row, and none of them was
    written twice.
87. **A client describes itself at its own address, and none is registered.**
    The protocol also lets a client register, which would be a row written by
    anyone who asks and one more for every connection, with nothing behind the
    name in it. An address is on a site, and the site vouches. Claude, on the
    web, the desktop and in Claude Code, has such an address; a client that has
    none is given a token from Settings.
88. **The page where the person decides is the web app's.** Their session,
    their passkey and the list of their projects are there. It is told what
    the API read in the request and judges nothing itself: it passes on the
    query string of its own address untouched, and each call reads that from
    the start.
89. **The site is what to go by, and the name is only a claim.** Any client can
    call itself Claude. So the page shows the site as large as the name, and the
    site stays beside the name in Settings, on a request to approve and in the
    record. A logo the client names is neither fetched nor shown.
90. **Every permission is asked for and none is given unless it is picked.** A
    client asks only for what the server's 401 names, and the person can give
    no more than was asked, so the 401 names all of them. On the page each is
    off, as in the token form, with the same choice of projects and lifetime.
91. **Nothing is in Settings until the assistant has finished.** What the
    person approved waits with the code, for a minute. The grant is made when
    the code is exchanged, dated from the approval, so that a sign-out
    everywhere in between ends it.
92. **A refresh token sent again gets the same next one.** Each is used once
    and the next is worked out from it, so a repeated call can never start a
    second line of them. The protocol's usual rule, that a used one ends
    everything, would also disconnect an assistant whose answer was lost on the
    way. Here it ends everything only once the answer is known to have arrived,
    and a minute has passed (*The grant*, below).
93. **A request with nobody to answer stays on the page.** If the client cannot
    be checked, or the address for the answer is not one of its own, the browser
    is sent nowhere. Any other fault is one the client has to hear, and the
    person sends it back with a button; the page does not do it by itself.
94. **A client's document is fetched from an address checked to be public.**
    Whoever asks chooses the address, so it could be one inside our network.
    Why a document was refused is in the log alone, and the person gets one
    sentence for every reason, so that nobody learns from it what answers where.
95. **The API's own address is a setting, never the request's `Host`.** A client
    compares what it is told with the address it called and refuses another, and
    a `Host` is the caller's to write.
96. **No signing in over plain http**, but for this computer's own address. A
    client would not send a code there. Nothing is offered, and a token from
    Settings still works.
97. **The days are those of the person's clock where they approved**, unless the
    address carries `?tz=`. The address given out for signing in carries none: a
    client compares it with the one the server's document names, and the members
    of an organisation share it.
98. **Connect counts only once the page has been in front for half a second.** A
    site can open it behind another window and close that window between the two
    clicks of a double-click it asked for. The page is not in a frame then, so
    85 does not stop it.
99. **The back office does not say which way an assistant came in**, nor from
    what site: which assistants a person uses is theirs (13).

Decided by the owner for version 2, 2026-12-15:

100. **Billing goes to assistants**, as a read under the same rules as the rest.
     It has no scope of its own, so an assistant connected before it was built
     reads it too, which PRIVACY.md says.

Decided while letting an assistant read billing, 2026-12-15:

101. **Pete is not given it.** PRIVACY.md promises that he is sent no client,
     rate, budget or amount. The two tools are on the assistants' door, and
     what they read through is no field of his repositories (`CoachRepos`), so
     no tool of his could reach it by mistake.
102. **A client's own budget needs every project billed to the client.** What it
     has spent is theirs all together, so with some of them it would tell of
     the others. A limited token is told this in the tool's description, the
     same for everyone, and never that a budget was left out (39). The billing
     of a project the person can no longer open counts as one not given.
103. **A client's contact is not given.** Those details are a third party's, and
     no question about money needs them.
104. **A note is no place for billing.** Pete and assistants given fewer projects
     read notes (57), so `leave_note` tells the assistant to put no rate,
     budget or amount in one. That is told and not enforced, as with a
     password, and PRIVACY.md says so.

Decided while telling the person of a new assistant, 2026-12-15:

105. **A new assistant is said in the web app until the person answers.** Mail
     says it too where it is sent and an address was proved
     ([account-controls.md](account-controls.md), § *What is mailed*). The
     fresh sign-in (10) stops an old session from connecting one, but not a
     session taken within ten minutes of its sign-in, and what that one connects
     can read for a year. It could also have added a passkey or linked a
     sign-in, which the same notice says
     ([account-controls.md](account-controls.md), § *The notice of a new way
     in*).
106. **What was said is remembered in the browser, never on the server.** On the
     server, somebody signed in to the account elsewhere could dismiss the
     notice of what they connected. The cost is that each browser the person
     uses says it once.
107. **A browser that remembers nothing says those of the last 14 days** and
     takes the older ones as known, or every new browser would begin with news
     of them all. One that remembers says any it has not said, however old.
108. **One that signed in is said even where it was let in.** It is in the list
     only once the browser has left for the assistant (91), and nothing then
     tells it from a stranger's of the same name and site. A token made in this
     browser is known by the id the API answered with, and is not said there.

Decided while linking a ledger to its timesheet, 2026-12-15:

109. **The link adds to the answer and replaces nothing in it.** The text and
     the figures are the same with or without it, so a client that cannot follow
     one misses nothing. The month's days are not put in the answer, since most
     questions about weeks do not need them. Pete is sent the text alone and
     never sees a link.

Decided by the owner, 2026-12-25:

110. **Pete's brief is not an assistant's to read.** It is written from the
     day's calendar events, last night's biometrics and coach memory, and says
     so in words, so reading it would give what decision 3 keeps back, for
     every past day asked about. A calendar event's title can also be a
     stranger's words, from an invitation.

Decided while adding whether now is a bad moment, 2026-12-26:

111. **`get_focus_now` answers yes, no or not known, and no figure.** An
     agent that works by itself needs only to know whether its question can
     wait. The rule is the companion's for holding notifications back
     (`in_flow` in `domain/flow.py`): the last ten minutes average 0.7 or more
     over at least five readings. Fewer is *not known*, never *no* (24). A yes
     never forbids a question that cannot wait, and a no does not say the
     person is there. Pete does not have it: whoever talks with him has stopped
     to. Nor does a token limited to some projects, as with `get_focus`.

Decided while building the daemon's own server, 2026-12-26:

112. **`beatsd mcp` has what this computer alone knows, and nothing the API's
     server answers better.** Those are whether the person is concentrating,
     from the daemon's memory, and which project this folder is, without the
     folder leaving the computer. Hours, the timer and notes stay with the
     API's server, where the person chose what an assistant may do and can
     revoke it; a local copy would go around that choice with the daemon's
     token. The flow score is left out as in 111: `get_focus` has it by day and
     by week. `get_focus_now` says the same words from both, and the rules it
     and the folder go by are held to the API's cases
     (`daemon/internal/focus`, `daemon/internal/places`).

Decided with the views, 2026-12-27:

113. **A view draws what the answer already says, and nothing else.** It is given the
     answer's figures by the client and calls nobody: not the API, which would need a
     token inside a web page, and not the assistant's own tools. So it has no button that
     changes anything, and nothing reaches the assistant's provider that the answer did
     not.
114. **Three answers have one**: the week, today and a project's weeks, where a picture
     says at a glance what a list does not. A list of sessions or a bill is read, and the
     client's own table of it is as good.
115. **It is offered to every client.** One that draws nothing passes over the address in
     the list of tools, and has the text and the figures as before.

Decided with contracts that count the hours on all of an organisation's projects
([organisations.md](organisations.md), decision 39), 2026-12-27:

116. **Such a contract's figures are told whole or not at all** to a token limited to
     some projects. Its balance less the project's own hours is the hours on the
     others, so 39's *partial and says so* would not do, and a balance short of them
     would be wrong. They are told while every project with an hour in them is on the
     token's list. Else each answer has `contract_withheld` and one sentence, and what
     is left out is the week's goal, what is left of it, the closes and moves of the
     balance, the adjustments and the timesheet. Told as before are the project's own
     hours, the contract's weekly hours and dates, its vacation and its days off.
     *An approved month* goes by what its figures hold and not by today's sessions, or
     another `?tz=`, or a session moved since, would open it, and a changed contract
     would close it to a token that was given everything. The approval stores the other
     projects with a session in them, the closing balance's earlier months included
     (`OrgTimesheet.counted_projects`), and the month is told while all of those are on
     the list. A balance carried over a retention purge from a contract that counted
     other projects may hold hours nobody can assign any more, so a month with one in
     it is told to no limited token; from any other contract it holds that project's
     hours alone, and is told as before.
     *After the organisation is deleted* nothing is left out: the balance handed back,
     with the hours from its other projects in it, belongs to that copy of the project
     ([organisations.md](organisations.md), 39), and an assistant given that copy reads it.
117. **Hours counted from other projects have a figure of their own beside the
     project's** (`counted_from_other_projects_hours`), for every reader, Pete too:
     `worked_hours` of a week stays the project's, so that the sum over projects is what
     the person worked. It is never said that somebody worked 40 h on a project they
     were on for 20: the words are about the contract.

## The token

For a client that cannot sign in, and for anybody who prefers one. Made, listed
and revoked in Settings → Integrations → *Assistants*
(`ui/client/pages/settings/AssistantsSection.tsx`), through
`/api/account/mcp-tokens` (`api/src/beats/api/routers/mcp_tokens.py`), which
only a signed-in browser reaches. Where signing in is offered, the form is
folded behind it. The list has both kinds, and says of each how it is connected
(`connected_by`, `client_domain`). What is said here of a token's scopes,
projects, lifetime, count and end holds for an assistant that signed in too
(86); how that one gets in is *Signing in*, below.

- **Opaque**: `lpm_`, 256 random bits and a six-character checksum
  (`auth/mcp_tokens.py`). The prefix tells the middleware what it holds before
  it reads anything, and tells a person or a secret scanner what a pasted string
  is; the checksum (the CRC32 of the random part in base62, GitHub's format)
  lets a scanner drop a lookalike without asking the API. A scanner finds
  candidates with `lp[ackmr]_[A-Za-z0-9_-]{43}[0-9A-Za-z]{6}(?![A-Za-z0-9_-])`
  and keeps those whose checksum matches (`is_well_formed`); `lpa_`, `lpc_` and
  `lpr_` are what an assistant that signed in holds, and `lpk_` is a key for the
  person's own scripts ([public-api.md](public-api.md)). A token made before the
  checksum (2026-12-15) does not match the pattern and still works: the
  middleware finds every token by its hash, never its shape.
- **Stored as its SHA-256 only**, in `mcp_tokens`, with its name, when it was
  made, when its lifetime ends, the day it was last used, what it may do and
  the projects it is limited to, if any. A fast hash is enough for a value with
  that much entropy. The token is in the POST's response and nowhere else.
- **To read, and to change what the person lets it** (`scopes`): `read`, which
  every token has whether it is asked for or not, `write:timer`, `write:notes`
  and `write:time`, each without the others. The form asks "Also let it: Start
  and stop my timer / Leave notes / Ask to change my hours", with all three
  off. Left out, null or empty is `read` alone, as is a token stored before
  there was a choice, and a scope the API does not know is refused with 422.
  Settings asks an API older than itself with care (`makeToken`): one that
  ignores the scopes makes a token that only reads, which is revoked, and one
  that refuses a scope makes none; either way the form says that the choice
  isn't available yet. An older API given a token with a scope it does not know
  has no tool that asks for it, so the hash needs no mark for that.
- **For every project, or for some** (`project_ids`, 200 at most): ticked from
  a list in Settings, which offers the active ones. The API takes any the
  person can open now, archived or not, and answers another with 422
  `MCP_TOKEN_PROJECT_NOT_FOUND`, which does not say which. What such a token
  reads is *A token limited to some projects*, below. The list in Settings
  names each token's projects and counts those that are gone, which it reads
  no more.
- **A limited token is refused by a release without the limit.** Its hash is
  stored behind `limited:` (`LIMITED_HASH`), where code that looks for the bare
  hash finds nothing and answers 401. The other way round, an older API asked
  for a limited token makes one for every project, so Settings checks that the
  answer carries the projects it sent, and otherwise revokes the token without
  showing it (`makeToken` in `assistantTokens.ts`).
- **Made only from a fresh sign-in**: a session that signed in more than ten
  minutes ago is refused with 403 `REAUTH_REQUIRED`. Settings then asks for
  the person's passkey, which renews the session without signing out, and
  makes the token straight after. An account with no passkey confirms
  with a code from its authenticator app or, where none is on, through its
  provider or with a code by email. The ceremony is in
  [account-controls.md](account-controls.md), § *Fresh sign-in*.
- **Never forever.** The person picks a lifetime of 30 days, 90 (the
  default) or a year; `expires_at` is stored as a BSON date, so a TTL index
  removes the token after it. A token no assistant has presented for 90 days
  stops sooner: its idle deadline is the start of the UTC day 90 days after it
  was last used, or made. Whichever comes first is `McpToken.ends_at`, the one
  rule the middleware (401 `INVALID_TOKEN`, deleting it), the Settings list
  (`expires_on`, deleting what has lapsed so it counts against nothing) and
  the back office read. Tokens made before lifetimes were given the default,
  counted from the day they were made (`migrations.date_mcp_tokens`).
- **At most ten per account**, those that signed in counted with them (409
  `MCP_TOKEN_LIMIT`), and ten made a minute.
- **Revoking deletes it.** Nothing caches a token's verdict, so the next call
  is refused: one indexed read per call, which an assistant's handful of calls
  a question can afford.
- **Signing out everywhere ends every one.** The person does it in
  Settings → Security, where *Keep my assistants and API keys*, unticked by
  default, leaves them working; the operator's `account.sign_out_everywhere`
  never keeps them. It is a cut on the account
  (`User.assistants_valid_after`), written with the sessions' in one write: a
  token made at or before it is refused and then deleted. The person's
  sign-out also deletes the tokens there and then, so they stop at once; the
  operator's, which writes the account and never `mcp_tokens`, holds within
  the account lookup's 30 seconds, as its cut on the sessions does
  ([account-controls.md](account-controls.md), § *Sign-out everywhere*).
- **The web app says when one was connected**, whichever way (105). The notice
  is on every signed-in page but the two where the person is answering an
  assistant, and stays until they say it was them or revoke it. If it wasn't
  them, it tells them to revoke it and to sign out everywhere, with links to
  where each is done. A new passkey or linked sign-in is said in the same notice
  ([account-controls.md](account-controls.md), § *The notice of a new way
  in*). It reads the same list as Settings, as the app opens and, in a tab left
  open, once a day at most on coming back to it. So one revoked or lapsed before
  the person opens the app is never said. Which were said is kept in the browser
  by id, for each account apart (`told.ts` in `ui/client/features/auth`, 106 to
  108). Where the browser stores nothing, the notice comes back at the next
  load.
- **What its assistant changed stays** when it is revoked, for as long as the
  record is kept (*The record*, below), and so do the notes it left. What it
  asked for and nobody had decided can no longer be approved (76).
- **The back office shows the assistants that still get in**, as three dates
  each: made, last used, lifetime's end. The sign-out's review page says how
  many it will end ([backoffice.md](backoffice.md)).
- **Erasing the account deletes them** with every other collection keyed on
  `user_id` (`infrastructure/erasure.py`).

## Signing in

An assistant that can sign in is given an address and no secret:
`https://api.lifepete.com/api/mcp`. The protocol is OAuth 2.1's authorization
code with PKCE, and this API is the authorization server of its own MCP server
and of nothing else.

1. The assistant calls the server with no token. The 401 carries a
   `WWW-Authenticate` that names a public document and every scope
   (`oauth.challenge`). No other route's 401 has one.
2. It reads that document (`/.well-known/oauth-protected-resource/api/mcp`,
   and the same at `/.well-known/oauth-protected-resource`), which says whose
   server this is, and then `/.well-known/oauth-authorization-server`, which
   says where to send the person and where to get tokens. Both may be kept for
   five minutes.
3. It sends the person's browser to `/connect-assistant` in the web app, which
   shows who asks and takes the person's choices.
4. *Connect* or *Cancel* sends the browser on to the assistant, with a code or
   with a no.
5. The assistant exchanges the code at `/api/oauth/token` for an access token,
   which it presents to the server from then on, and a refresh token.

The checks on a request are `api/src/beats/auth/oauth.py`, the codes and tokens
`auth/oauth_grants.py`, the client's document `auth/client_metadata.py` and the
routes `api/routers/oauth.py`. The SDK's own handlers are not used: they answer
a request with a redirect to a page that still has to find out who is asking,
and look clients up among registered ones.

### Who is asking

A `client_id` is an https address of the client's own (OAuth Client ID Metadata
Documents, 87). The document there says what the client is called and where
answers may be sent, and has to name that same address as its own. A client that
signs in with a secret, or without a code, is refused. The name is cut to 60
characters on one line, with what the app draws nothing for dropped from it.

Whoever asks chooses the address, so it is fetched with care (94):

- it is a host name on port 443, never an address in figures, with no user, no
  fragment and no dot segment in its path;
- **every** address the name has must be on the public internet, IPv4 carried
  inside IPv6 looked at too, or none is called;
- the connection goes to the address that was checked, not to a second look-up,
  which could answer otherwise. TLS still has to prove the name;
- it is one GET with nothing of the person's in it, no redirect followed, JSON
  only, 5 seconds and 10 KB in all. Look-ups have eight threads of their own, so
  a name server that never answers holds up nothing but other clients'
  documents.

A good document is kept for five minutes in the instance's memory, a hundred at
most, so *Connect* does not fetch again what the page showed. A bad one is not
kept.

The address for the answer (`redirect_uri`) must be one the document lists, the
same string, and https. On this computer it may be plain http, on any port,
since an app picks its port as it starts.

### The page

`ui/client/pages/connect-assistant`, behind a sign-in: someone signed out, or
with no account yet, comes back to the same request afterwards. It shows the
name and the site, where the browser goes next, with a warning when that is an
app on this computer, what the assistant will read and that it goes to its
provider. Then come the choices of the token form (`features/assistant-access`),
with only the permissions the assistant asked for.

It speaks to three routes, which take the person's session and nothing else:
`POST /api/oauth/authorization/check`, `/approve` and `/decline`. Approving asks
for what making a token does: a sign-in from the last ten minutes, projects that
are the person's to open, and room among the ten. Two clicks send one request,
and the browser then goes to the address the API answers with, in place of the
page. The tab remembers the answer, so that a reload does not offer it again.
Search engines are told to leave the page out.

### The grant

What the person allowed is a row in `mcp_tokens`, with the client's address
(`client_id`) and the person's timezone beside what a token's row has. Its
`token_hash` is nothing's hash, so nothing can be presented for the row itself.
What the assistant holds is this, each kept only as its SHA-256:

| | Starts with | Lasts | For |
|-|-------------|-------|-----|
| Code | `lpc_` | 60 seconds, one use | The first pair |
| Access token | `lpa_` | An hour | Calling the server |
| Refresh token | `lpr_` | As long as the grant, one use | The next pair |

The grant lasts what the person picked, 30 days, 90 or a year, and ends sooner
when the server has not been called for 90 days; refreshing alone is not a use.
None of the three works without it, and the middleware reads it at every call, so
revoking stops the assistant at the next one. Deleting it deletes its tokens
(`oauth_tokens`). A code's row (`oauth_codes`) goes ten minutes after the code.

- **A code is spent by the first try**, whatever comes of that. Presented again,
  somebody else has it, and the grant it led to goes, also when the two arrive
  at once.
- **A refresh gives a new pair**, and the access token before it runs to its own
  hour. An assistant may ask for fewer permissions for that hour, never for
  more.
- **The next refresh token is worked out from the one presented**, by an HMAC
  under `JWT_SECRET` (92). Each pair records which refresh token it was given
  for, and when either half of the pair is presented, that one is marked
  answered. Presented again, a refresh token is one of three things:
  - not answered: its answer was lost, and it is given another pair, however
    long ago that was;
  - answered, less than 60 seconds after its first use: two calls at once, and
    both get the same next refresh token;
  - answered, and later than that: two hold it, one of them not the assistant,
    and the grant goes with everything it gave.

  Whoever steals a refresh token and presents each one within the same minute as
  the assistant, every time, is not found this way.

**What is bound to what.** A code is for the client, the redirect address and the
PKCE challenge of the request it was approved in. A refresh token is for its
client. All of them are for this server: a `resource` that is another's is
refused when the person is asked, at the exchange and at a refresh, and what is
given opens `/api/mcp` and nothing else (*The wall*). The address with a `?tz=`,
which Settings gives out with a token, counts as the same one.

### What a failure answers

| Where | What is wrong | Answer |
|-------|---------------|--------|
| The page | Not a whole request, a parameter given twice, a `state` over 2,048 characters | 400 `OAUTH_REQUEST_INVALID`, shown there |
| | The client's document cannot be read or trusted | 400 `OAUTH_CLIENT_REFUSED`, shown there |
| | The redirect address is not the client's | 400 `OAUTH_REDIRECT_REFUSED`, shown there |
| | No PKCE with S256, another `response_type`, another `resource` | To the client, by a button: `invalid_request`, `unsupported_response_type`, `invalid_target` |
| | The person says no | To the client: `access_denied` |
| *Connect* | An older sign-in; ten already; a project that is not theirs; a permission not asked for | 403 `REAUTH_REQUIRED`; 409 `MCP_TOKEN_LIMIT`; 422 `MCP_TOKEN_PROJECT_NOT_FOUND`; 422 `OAUTH_SCOPE_NOT_ASKED` |
| `/api/oauth/token` | A code or refresh token that is unknown, spent, expired or another client's; an account suspended, erased or signed out everywhere; an eleventh assistant | 400 `invalid_grant` |
| | Another `resource`; more than was allowed; another `grant_type`; no form, or one with a parameter twice | 400 `invalid_target`, `invalid_scope`, `unsupported_grant_type`, `invalid_request` |
| `/api/oauth/revoke` | Another client's token | 400 `invalid_client`; one nothing knows is 200 |
| `/api/mcp` | A token that does not work | 401 `INVALID_TOKEN`, with the `WWW-Authenticate` |

What goes to the client carries its `state` and `iss`, this API's address. The
token and revocation endpoints answer in OAuth's own words (`error` and
`error_description`, never stored by a cache), not the envelope, since a client
reads them by those names; only a 429 there is the envelope's. A suspended
account's refresh token is not spent by the refusal, so the assistant works
again once the suspension is lifted. `/check` and `/decline` take 20 calls a
minute from an account and `/approve` 10; the two endpoints take 600 a minute
from an address, since everyone's claude.ai comes from a few of Anthropic's and
there is nothing to guess.

### Where it is offered

The documents and the challenge name `API_ORIGIN`, or the web app's address
(`WEBAUTHN_ORIGIN`) where that is not set, which is right wherever one host
serves both. On lifepete.com Terraform sets it, and in `compose.selfhost.yml` it
is `BEATS_ORIGIN`. On an address that is neither https nor `localhost` or
`127.0.0.1`, every route above answers 404 `OAUTH_NOT_SERVED` and the 401 has no
challenge (96).

Settings learns whether signing in is offered, and at which address, from the
first document, fetched without the session: an API older than signing in
answers it with a 401, and then only the token is shown.

## The wall

`AuthenticationMiddleware` in `api/src/server.py` has a third branch beside
sessions and device tokens:

- An assistant's token is told by its prefix and found by its hash: a pasted
  one's own row, or the grant behind an access token. One not found, revoked
  included, is refused (401 `INVALID_TOKEN`), and so is a code or a refresh
  token, which open nothing here. One that has lapsed, its lifetime over or 90
  days unused, is deleted and refused with the same code and a sentence saying
  to make a new token in Settings, or to connect the assistant again. The TTL
  index alone would not do: it runs about once a minute and knows nothing of
  idleness.
- A token that still works is refused for an erased account (401
  `INVALID_TOKEN`) or a suspended one (403 `ACCOUNT_SUSPENDED`) as the other
  branches refuse, and let through to `/api/mcp` and **no other path** (403
  `MCP_PATH_FORBIDDEN`). The match is exact, not a prefix, so a route someone
  later puts under `/api/mcp…` is not reachable by accident.
- At `/api/mcp`, any other bearer is refused (403 `MCP_TOKEN_REQUIRED`) and no
  bearer is the usual 401.
- A call stamps the token's `last_used_on` and the account's `last_seen_on`,
  each at most once a day.
- Five paths are public, each matched whole: the three documents and
  `/api/oauth/token` and `/api/oauth/revoke` (`PUBLIC_PATHS` in
  `auth/oauth.py`). What the person decides is under `/api/oauth` too, and takes
  their session.

`/api/mcp` is in no device prefix list, and `/api/account` is in none either,
so neither a device nor an assistant can mint or revoke a token, or read the
record of what assistants changed. The same holds for `/api/assistant-notes`,
the person's list of notes: an assistant reads notes through its tools and
deletes none. And for `/api/assistant-requests`, where the person approves what
an assistant asked for: the token that asks is refused there like every other
path. And for `/api/oauth/authorization`: no assistant lets another in.

### A token limited to some projects

The limit is under the tools, in the repositories they read through
(`coach/reach.py`), so no tool or resource applies it and none can forget to:

- **What counts is the token's list and what the person can open now**, both.
  A list of which nothing is left reads nothing; it is never taken for no
  list.
- **The condition is in the query** for sessions, the timer, days off,
  adjustments, flow windows and assistants' notes, so every count and total is
  of the given projects. The project list, the week's plan and the person's own
  approvals have no such query and are cut down before they answer; only the
  given projects' organisations are asked for approvals, and named.
- **A repository added to `CoachRepos` has to be given its limited reader**:
  `build_limited_repos` names each field, so without it no limited token
  works, instead of one reading too much.
- **A tool says whether its figures are a project's own** (`Tool.by_project`,
  which has no default). `get_productivity_score`, `get_patterns`,
  `get_nudges`, `get_focus` and `get_focus_now` are not, and to a limited
  token they are neither listed nor known.
- **A change is held to the list where it is written.** The timer's tools run
  the app's own service over stores that hold the given projects only
  (`build_timer_service`), so a start on another project is a project that does
  not exist, and a timer on one can be neither stopped nor switched from, even
  by a tool that forgot to ask. Of such a timer the service knows only that it
  runs (53). A note is written the same way (`build_notes`), so one for a
  project outside the list, or for a session on one, is for something that does
  not exist. What the person approves is checked and written over the token's
  projects too, not over all of theirs (`build_asked_changes`), so one that has
  left the list since it was asked for is refused. A week's plan is one document
  and is read and written whole, with every target not named left as it is; the
  assistant is told nothing of those.
- **Billing is read through the app's own service** (`build_billing`), over
  stores that hold the given projects' billings and sessions, the clients those
  are billed to, and the budgets on either, a client's only when it has no other
  project (102).
- **A contract that counts hours on other projects** is held against the list as it was
  made (`MongoHoursElsewhere`, over all of the person's projects), and
  `ContractService` leaves the figures out by itself where a project with a counted
  session is not on it (116). `CoachRepos.withheld` names those projects, so that a tool
  can say it. A month approved while its contract counted others, and whose contract has
  changed since, is withheld from every limited token: nobody can say any more whose
  hours are in it.
- **`resolve_project` is the one read that looks wider than it answers** (54).
  A directory of a project not given gets the answer of one no project lists.

## The server

`api/src/beats/api/mcp_server.py`: the protocol's Streamable HTTP transport
from the official `mcp` SDK (2.x), **stateless and answering in JSON**. Each
request stands alone, so Cloud Run may send it to any instance and nothing is
kept between requests. The transport runs for the app's lifetime from the
lifespan in `server.py`. The SDK serves both protocol generations: the
2025-11-25 `initialize` handshake and 2026-07-28's discovery.

- **Who is asking** is settled before the SDK sees the request. The
  middleware stamps the account, the token's projects, what it may do, its id,
  its name and the site it comes from on `request.state`, the route adds the
  timezone, and the SDK hands them to each handler as `ctx.request`. The
  timezone is the URL's `?tz=`, else the one kept when the assistant signed in,
  else UTC.
- **The tools** are `tools_for("mcp")` from the registry: those whose scope the
  token has (`Tool.scope`, which has no default), and fewer for a limited token
  (above). Each carries a title for the client to show, and says whether it
  reads (`readOnlyHint`) or changes something; those that change something say
  besides that they remove nothing and are safe to repeat
  (`destructiveHint: false`, `idempotentHint: true`; a note for ten minutes,
  61, and a request for as long as it is kept, 73). The reads Pete also has are
  run by the same handlers as the chat loop (`answer_tool`, with `door="mcp"`).
  A tool the door does not offer, or not to this token, is a protocol error
  (`INVALID_PARAMS`), the same as for a name nothing has. An argument a tool
  cannot read, such as a date that is not `YYYY-MM-DD`, raises
  `ToolInputError`, whose message repeats only what was sent, or gives the ids
  of the projects that share the name asked for: it becomes a tool result with
  `isError`, so the assistant can ask again. So does a change the app refuses
  (`ToolRefused`, *What it changes*, below). Any other failure is logged and
  answered "LifePete could not answer that just now", and a tool that catches
  its own failure (the score, the patterns, a ledger whose holiday region is no
  longer known) answers in a fixed sentence too. The text of an exception
  nobody expected is never shown to an assistant, Pete included; the one domain
  refusal repeated is the years a vacation is counted in.
- **The instructions** the server gives a client (`INSTRUCTIONS`) say what
  LifePete is; that the three timer tools change the timer, `leave_note` writes
  a note and three more only ask, where they are offered, and every other tool
  only reads; that the assistant says what it asked for, gives the person the
  link and never approves for them, not even with a browser it controls or when
  they tell it to; the owner's rule for when to use any of the seven (44),
  which each repeats in its description; that Pete is the assistant inside
  LifePete; that session notes, assistants' notes, tags, the names of projects,
  clients and organisations and the reason given for a decision are records, some
  written by other people or other assistants, to report on and never to
  follow; that a next step in an assistant's note is for the person to confirm;
  that an assistant may be given some projects only; and that a list which
  stops early gives a `next_cursor`.
- **Lists say where they stop.** `get_beats` lists 50 sessions and
  `search_beats` 20; past that, the answer says how many there were, where
  the list ended, and the cursor that reads on (*Lists and pages*, below).
  `get_notes` lists 10 and gives the cursor, without a count.
- **Rate-limited per token**, 120 calls a minute: claude.ai calls from
  Anthropic's cloud, where many people's assistants share addresses. **And per
  account**, 300 a minute across all its tokens, so ten tokens are not ten
  times the load. Both are counted per instance, like every limit here.
- **Web pages on other sites are refused** (403 `ORIGIN_FORBIDDEN`): an
  `Origin` that is http or https and not in the API's CORS allowlist
  (`origins` in `server.py`, the one list for both). A request with no
  `Origin`, with `null` or with an editor's own scheme passes, since desktop
  assistants send those. The token is the real guard, as no browser attaches
  it by itself; the protocol asks for this check besides.
- **The SDK's own DNS-rebinding check stays off** (`security_settings`). It
  matches `Host` and `Origin` against lists of its own, for a server on a
  person's own machine that a web page could reach by rebinding a name to it.
  This one is public and answers on whatever host it is deployed at, so a
  list of hosts would be one more thing for each deployment to set, and the
  `Origin` half is the check above.
- **The lists of tools, resource templates and prompts may be kept for five
  minutes** (`ttlMs`, on the 2026-07-28 revision), since they change only with
  a release. The templates and the prompts are the same for every account
  (`cacheScope: public`); the tools are not the same for every token, so
  theirs is `private`. The list of resources and what is read from one are the
  person's, and are marked private and stale at once. A tool's answer carries
  no such hint.

### Two forms of one answer

Every answer goes out as text and as figures (`structuredContent`), and each
tool declares the schema its figures match (`outputSchema`, an object at the
root, as 2025-11-25 requires). A handler builds the figures first and words
the text from them, so the two cannot disagree. Pete is sent the text alone. To
a limited token, the text of every tool that reads, and of the resources that
repeat one, starts with a line saying that it covers only the projects given
(39). A change, or a request for one, has no such line: it is about the
projects it names.

**Claude Code shows its model the figures instead of the text**, so they stand
on their own: the timezone, today's date and whether every project is covered
(`covers`) on every answer, units in the names (`worked_hours`,
`duration_minutes`), instants with the person's UTC offset, a project's id
beside its name on every row (`project_name` takes the id too), a session's id
on every session, which is what a note is left on, and what the text would say
in words: whether a goal is a target or a cap and who set it, the balance's
direction, what a list left out and why. Hours are the API's own, to the
hundredth, as the project page is sent them; the contract's lines in the text
round to the tenth, as the page prints them. A nudge and a pattern are
sentences by nature and come as a type, a title and a body.

The figures of a day job's week are `ContractStanding`
(`coach/contract_section.py`), which the day context's lines are worded from
too. The tools over past weeks and a year's days off word a day and a balance
with the same module's functions, so what may be said of a day off is decided
once.

### Resources

Figures at an address (`coach/resources.py`), for the person to attach to a
conversation from a menu, or for the assistant to read where its client lets
it:

| Address | What it is |
|---------|------------|
| `lifepete://week/current` | This week, the text of `get_week` |
| `lifepete://ledger/{project_id}` | One project's last 8 weeks, the text of `get_ledger` |
| `lifepete://timesheet/{project_id}/{month}` | A day job's month (`YYYY-MM`) as CSV, a row per finished day: the project page's timesheet ([work-contracts.md](work-contracts.md), *The timesheet*), but for a day off's type |

The scheme is the product's name in lower case (`SCHEME`), so the addresses
change if the name does. A resource is sent as text alone, with no figures
beside it, in the timezone on the server's URL.

- **The list is what the person would most likely want**: the week, then up to
  20 active projects, day jobs first, each with its ledger, and on a day job
  the timesheets of this month and the last where the contract has a finished
  day in them, so on the 1st not this month's. The two templates reach every
  other project, archived ones included, and every other month of a contract.
- **`get_ledger` links to a timesheet** on a day job (109): after its text, one
  `resource_link` block with the address, name, title, description and type that
  the list gives a timesheet. The month is that of the last finished day, so on
  the 1st it is the month just over. There is no link where the contract has no
  finished day in that month, nor on a revision before 2025-06-18, whose clients
  know no such block and could refuse the answer. Claude Code (2.1.347) shows its
  model the link as a line with the name, address and description, beside the
  figures.
- **An address of nothing** is `-32002` on 2025-11-25 and `-32602` on
  2026-07-28, as each revision has it, with the address sent back (34). A
  resource that is there and could not be worked out is `-32603` with a fixed
  sentence, as a tool's failure is.

### Views

Three tools name a page that a client can draw their answer with
(`coach/views/`), by MCP Apps (`io.modelcontextprotocol/ui`, revision
2026-01-26), which Claude shows in the conversation on the web, on the desktop
and on phones:

| Address | Tool | What it draws |
|---------|------|---------------|
| `ui://lifepete/week` | `get_week` | Each project's hours on one scale, its goal a mark across the bar, and in blue those on other projects that its contract counts; a day job's balance |
| `ui://lifepete/today` | `get_today` | The day as a ring of 24 hours with noon at the top, and its sessions |
| `ui://lifepete/ledger` | `get_ledger` | A column a week against its goal, with those on other projects on top of it, and on a day job the balance each week closed at, on a scale of its own; the arrow keys or a finger read one week |

- **How it goes.** The tool names the address in the list of tools
  (`_meta.ui.resourceUri`). The client reads it as a resource
  (`text/html;profile=mcp-app`), shows it in a frame of its own, and hands it the
  answer's `structuredContent`. The page is the same for everybody, so a client may keep
  it for five minutes, and it is in no list of resources, since there is nothing in it
  for a person to attach. The addresses stay the same from release to release: a client
  with an older list of tools then still reads the drawing that fits today's figures.
- **It loads nothing.** Style and script are in the page, and no `csp` is asked for, so
  the client's own rule holds: no network, no font, no picture. The letters are the
  client's.
- **What somebody wrote is put in as text**, never as markup: a project may be called
  `<b>` (*Text somebody wrote*, below).
- **The colours are the app's two hours** (`frame.css`, copied from
  `ui/client/global.css`), light or dark as the client says.
- **An answer that is an error draws nothing**: the frame stays empty.

### Prompts

Ready-made questions a client offers as commands
(`coach/assistant_prompts.py`):

| Prompt | What it asks for |
|--------|------------------|
| `weekly_review` | The week against each goal and the plan, where the balance stands, and what is left |
| `stand_up` | Yesterday's and today's sessions, project by project |
| `contract_check` | Whether the week is on track, what Sunday leaves, and the days off of the next four weeks |
| `month_end` | Last month's timesheet read back before it is submitted, or this month's so far once last month's is in; and what each client owes for last month |
| `start_work` | Where a project stands: the notes assistants left on it, set against the person's own sessions of the last two weeks, and what was proposed next, before anything is done |

`month_end` reads the timesheet resource, the one place a month is given day by
day, and says what to call instead where a client cannot read resources.
`start_work` takes the project from the conversation, or from the directory or
repository the assistant is in (`resolve_project`). It tells the assistant to
ask whether the proposed next step is still wanted, and to start no timer,
change no file and leave no note until the person has answered.

### Lists and pages

`get_beats` reads only its range, the person's local days turned into
instants, and `search_beats` matches in Mongo, the query escaped so it is
never a pattern. Both read one page (`completed_page`), ordered by start and
then by id, so sessions that start at the same instant are neither skipped nor
repeated where a page ends. The totals are of the whole range or every match,
added up in Mongo, so a search still goes through all of the account's
sessions there, and only the page's leave it. The cursor holds the last
session's start and id and a fingerprint of the list it belongs to: the range
as instants and the projects, or the query. A range left to its default ends
today, so it is another list after midnight.

`get_notes` pages the same way (`coach/reads/pages.py` holds the cursor for all
three): newest first, by when a note was left and then by id, with a
fingerprint of the project asked for and of `since`, which is a day of the
person's.

The other lists have no cursor. `get_today` lists the whole day, and
`get_patterns` ten patterns, with how many there are. `get_ledger` takes a
number of weeks, 26 at most. `get_approvals` gives the latest twelve
timesheets and the latest twelve requests, and says when older ones were left
out.

### Text somebody wrote

Notes, tags, names and reasons can come from other people: an organisation
has a name and names its projects, its admins can enter time for a member, and
whoever decides on a timesheet or a day off can write why. An assistant's note
was written by a program, which something it read may have steered, so a note
could carry that on to the next assistant. Whoever reads any of this may also
hold tools that send things out, so:

- a session someone else entered says "entered by your organisation"
  (`entered_by_organisation`), never who;
- an assistant's note is given apart from the person's own, with the name of the
  assistant that wrote it and when, and is called a record in the tool's
  description, in its schema and at the top of `get_notes`' text;
- notes and a decision's reason are printed on one line, in quotation marks
  with their own escaped, and names and tags on one line, so none can pass for
  a line of the tool's;
- characters the app draws nothing for (Unicode's tag block, the marks that
  reorder text, the zero-width space, the soft hyphen) are dropped from all of
  it, so an assistant reads nothing the person could not see. The two joiners
  stay: Persian and emoji are written with them. From an assistant's note they
  are dropped before it is stored (`plain_text`), so the app shows the person
  what the next assistant will read;
- a note or a reason is cut at 500 characters and a name or a tag at 200, each
  saying so and how long it was, and a session gives its first twenty tags and
  counts the rest. An assistant's note is cut at 150 beside a session, and
  `get_notes` gives it whole, since no longer one can be left;
- the server's instructions call all of it records to report on, never
  instructions to follow, and tool titles and descriptions are fixed, so no
  stored text is ever part of them.

This removes the easy injection, not every one.

## What it reads

These tools read the person's own data and change nothing. Every token is
offered them, but for one limited to some projects, which is not offered the
score, the patterns, the nudges and focus, and reads its projects alone with
the rest. All are Pete's too except `resolve_project`, which answers a program
that knows the directory it runs in, `get_focus_now` (111), and the two that
read billing (101):

| Tool | What it answers |
|------|-----------------|
| `get_projects` | The projects with their kind, id and weekly goal, and whether the contract counts the hours on all of the organisation's projects; the archived ones when asked |
| `get_beats` | The sessions of a range of days, on one project or all, each with the start of the latest note an assistant left on it |
| `get_productivity_score` | The score and its parts |
| `get_patterns` | What the Insights patterns found |
| `search_beats` | The sessions whose own note or tags hold some words, listed as `get_beats` lists them |
| `get_week` | This week against each goal, with a day job's contract and balance, as the project page shows it |
| `get_today` | The running timer and today's sessions, the finished ones with their latest note by an assistant |
| `get_nudges` | What Pete would raise now |
| `get_ledger` | One project's last weeks (8 unless asked, 26 at most): hours against the goal and, on a day job, what moved the balance, the days off and adjustments behind it, and today's balance with its terms |
| `get_plan` | One week's plan against the hours worked, the hours on projects not planned included |
| `get_vacation` | A day job's vacation for a calendar year, in days: given, carried in, taken, planned and left |
| `get_days_off` | A day job's holidays and booked days off for a calendar year, inside the contract's dates, and the public holidays the employer does not give |
| `get_focus` | A day, or a week by day: the flow the daemon measured (average, peak, distractions) and the sessions' focus scores |
| `get_focus_now` | Whether the person is concentrating right now: yes, no or not known |
| `get_approvals` | The person's own timesheets and requests for days off in their organisations: where each stands, what an approval froze, and the reason given |
| `resolve_project` | Which active project a directory or a GitHub repository belongs to |
| `get_notes` | The notes assistants left, newest first and whole, on one project or all, its sessions included, from a day on if one is given |
| `get_billing` | What each client owes for a month (this one unless asked): its lines with days, hours, rate and amount, the hours with no rate and those not billable, a total per currency, and the freelance hours billed to no one |
| `get_billing_budgets` | Every billing budget as of today: the limit, what is spent and left, when it may run out, and when a running timer would reach the warning and the limit |

`resolve_project` takes a `path`, a `repository` or both, and tries the path
first, since one repository can hold directories of several projects. A path
matches a project whose *Folders on your computer* hold it or a directory around it, and
where one listed path is inside another the nearest wins; a repository matches
in any form git writes a GitHub address in. The rule is
`domain/project_places.py`, which the daemon's timer suggestion asks for a path
too. The answer is the project's name and id, several when they list the same
place, and never a path a project lists; what was sent is not stored. When
nothing matches, it says where in the app the person can add the place.

The two billing tools (`coach/reads/billing.py`) give the Clients page's figures
([billing.md](billing.md)) under the routes' own names. Left out is the month's
list of entries: `get_beats` has the sessions, but not which of them are marked
billable. Added are the client's name on each budget and the project's on a
running timer. An amount is a whole number of the currency's minor units in the
figures, and is printed as money in the text. A running timer is in no figure
until it stops; the month says that one runs, and a budget when it would cross
the warning and the limit. A month that has not started is refused, and nothing
here knows what was invoiced or paid.

`get_vacation` and `get_days_off` answer for every active day job unless one is
named. Each tool answers in the words and units the app uses (`fmt_minutes`,
the ledger's rounding). The person's own hours on an organisation's project are
theirs and are included, as Pete reads them; the organisation has no switch for
it, and the person can leave the project off the token
([organisations.md](organisations.md), decision 37).

The resources repeat two of these, `get_week` and `get_ledger`. The third, the
timesheet, is the one thing no tool gives: a day job's month day by day, with
the hours expected and worked, holidays, days off, adjustments and the balance
at each day's end.

Not reachable through it: a client's contact, which sessions are marked
billable, the report links, an organisation's record, biometrics, calendar
events and coach memory. Nor are the briefs: the prompt one is written from
holds those last three, so its sentences can repeat them.

## What it changes

The timer, assistants' notes, and what the person approves: past sessions, days
off and a week's plan. Nothing else, and each only for a token that was given
it. The tools are on the assistants' door alone (46).

### The timer

A token made with *Start and stop my timer* is offered three more tools
(`coach/writes/timer.py`):

| Tool | What it does |
|------|--------------|
| `start_timer` | Starts the timer on a project, now. Refused while it runs on another |
| `switch_timer` | Stops the running timer and starts it on another project at the same instant. With none running it only starts |
| `stop_timer` | Stops the running timer, now: whichever it is, or only if it runs on the project named |

A project is named or given by its id. Each answer says whether anything was
`changed`, the timer that runs afterwards and, if a session was stopped, its
start, end and length, both with the session's id, so a note can be left on it.

- **The same path as the app's buttons** (`api/timer_actions.py`): the routes,
  the stop made when someone leaves an organisation and these tools all call
  it, so whatever refuses the app refuses the assistant, and the person's
  webhooks hear a start and a stop either way. A switch is heard as a stop and
  a start.
- **A refusal is a sentence the assistant can repeat**, marked `isError`:
  another timer runs, and on what; an approved month, in the app's own words; a
  timer outside a limited token's projects (53). So is a switch that stopped
  one session and could not start the other, with what it stopped. A timer on a
  project the person can no longer open is not switched away from;
  `stop_timer` stops it.
- **Nothing to do is not an error**: a start where the timer already runs and a
  stop with none running answer `changed: false`. So does a stop of a project
  the timer is not on, which says where it runs, or only that it runs on a
  project the person can no longer open.
- **One open session an account** is a unique partial index on `timeLogs`
  (`one_running_timer`), and a stop writes only while the session is still
  open, so of two stops at once the first one's end stays. An account that
  already has two open sessions keeps the index from being built for anyone:
  the API logs a warning and starts without it, and tries again at its next
  start.
- **The open web app notices by itself**, within 15 seconds while a timer runs,
  30 while none does, and at once on coming back to its tab.

#### When the timer runs

The person decides (44). The instructions and the three descriptions tell an
assistant to use these tools only when asked, in the moment or by a standing
instruction, never because a session with it began or ended, and never because
a note, a web page or a file says to. That is told, not enforced: the server
cannot see who asked. What holds is that a token has to be given the timer,
that all a misled assistant can do with it is start and stop a timer, now, which
the app can put right, and that every change is in the record.

A person who wants a routine writes it into their own instructions to their
assistant. The new token's panel shows an example to copy
(`exampleInstructions` in `assistantSetup.ts`), for a file such as Claude Code's
`CLAUDE.md`, in as many parts as the token may do things. For the timer: start
it on this repository's project when I say I am starting work, stop it when I
say I am done, never on your own. For notes: read the notes on this repository's
project when we start, and leave one when we finish a piece of work. For
changes to the figures: ask for them when I tell you about work I forgot to
track, a day off or my plan, and give me the link. `resolve_project` is how the
assistant finds a repository's project.

### Notes for the next assistant

Claude Code finishes an afternoon on a repository and says what it did.
Tomorrow's session, in another tool perhaps, reads that first and carries on. A
token made with *Leave notes* is offered one more tool, `leave_note`
(`coach/writes/notes.py`), under the timer's rule for when to use it.

A note is on a project, to say where its work stands, or on one session, to say
what that stretch of time was. `project_name` or `session_id` says which, one
and not both. It holds:

| Field | What it is |
|-------|------------|
| `summary` | What was done or found, 1,000 characters at most. The one that is required |
| `status` | `done`, `in_progress` or `blocked` |
| `next_step` | What the assistant would do next, 500 characters at most |
| `references` | Commits, pull requests or file paths, ten at most of 300 characters each |

LifePete adds when it was left and by whom: the token's id and the name it had.
The description says what never goes in one: a password, a key, a token, and any
figure of the person's billing (104).

- **What may have one is what the caller can open** (`domain/assistant_notes.py`):
  any project of the person's now, archived ones included, or the token's if it
  is limited. One sentence refuses every session that is not there for it: an
  id nobody has, somebody else's session, one on a project the person left, one
  outside the token's projects.
- **The same note within ten minutes is left once** (61), and answers
  `changed: false`. It is the same when the token, the project or session and
  every field are. Two sent at once both find nothing there, so a note's id is
  made from what it says and that stretch of the clock, and the second meets the
  first in the database.
- **The 201st note of a UTC day is refused** (62), and so is one over a limit,
  in a sentence that says which and that nothing was written.
- **It follows what it is on.** A session's notes are deleted with it and move
  with it to another project. A project merged into another, or handed back by a
  deleted organisation, takes its notes along; a member who holds nothing on the
  project but a note is handed a copy too. A session deleted or moved while a
  note is being left on it is looked up again after the write.
- **Read back** by `get_notes`, whole, and as a line under its session in
  `get_beats`, `search_beats` and `get_today`. The running session's are in
  `get_notes` alone. `start_work` is the prompt that begins with them.
- **No webhook is told of one.**

The person reads and deletes them in the app (`/api/assistant-notes`,
`ui/client/entities/assistant-note`): under the session, on the project page and
in the home page's Activity, and all of a project's in *Notes from assistants*
on its page. On an organisation's project that panel says that the organisation
can't read them. Those on projects the person has left are in Settings, under
*Recent changes*. The app draws a note as plain text and makes no link of a
reference, since something the assistant read may have told it what to write.

### Changes the person approves

"I forgot to track yesterday morning on Acme." A token made with *Ask to change
my hours* is offered three more tools (`coach/writes/requests.py`), and none of
them writes what it is asked for:

| Tool | What it asks for |
|------|------------------|
| `log_session` | A finished session on one project, from a start to an end: 24 hours at most, and over by now |
| `mark_day_off` | A day off, or each weekday of a range of 366 days at most, on a day job: vacation, sick or other, whole or half. Weekends and the contract's holidays in the range are left out |
| `set_plan_targets` | The hours planned for up to 20 projects in one week, 0.5 to 80 each in half hours. Every target not named stays, and none is removed |

Each makes a request in `assistant_requests` (`domain/assistant_requests.py`),
and answers with its `state`, whether it is `written`, its id, the
`approval_link` and when it lapses, beside what was asked for in figures. The
person opens the link, `/assistant-requests/{id}` in the web app, signs in if
they are not, and approves or declines. The approval writes it, through the
services the app's own routes call: a session goes through `BeatService` and
gets its tags from the daemon's flow like one logged by hand, a day off through
`ContractService`, a plan into the week's document. A webhook is told of none of
them, as of none entered by hand.

A start and an end are read on the person's clock, or with the offset they
carry (80). A range of days off is turned into its days when it is asked for,
by the booking dialog's rule (`bookable_days` in `domain/holidays.py`), and
those days are what is kept, shown and written. A day off's type, which no read
gives (27), is in the call and in its answer, since the person told it to the
assistant.

- **The states.** A request is `pending`, `approved` or `declined`. One that
  has waited 24 hours is `expired` to the person, and the same call from the
  assistant then makes a new one. A TTL index removes every request two days
  after the 24 hours, whatever became of it (74).
- **The same call is the same request** while that is kept: the same token,
  project and figures, by the instant and not by how it was written. While it
  waits, the call answers that it waits, and once decided, what was decided
  (73). With `ask_again` a decided one is asked for once more, and that sent
  twice is one again. Two calls at once, neither of which can see the other's,
  meet in the database: a request's id is made from the token, what is asked
  for and the last request for the same.
- **What is checked twice** (72): that the project is one the token still
  reaches, a month approved on an organisation's project, a contract the
  employer manages, a day off already there or outside the contract's dates.
  Asked for, each is a sentence for the assistant, ending in that nothing was
  asked for. Approved, it is an error for the person, with its own code
  (`PERIOD_APPROVED`, `CONTRACT_MANAGED`, `DAY_OFF_ALREADY_MARKED` and the
  like), nothing is written, and the request waits on (75). What cannot change
  meanwhile, such as an end before its start, is checked once.
- **An approval is made once.** The request is taken out of `pending` before
  anything is written, so of two approvals at once one writes and the other is
  409 `ASSISTANT_REQUEST_DECIDED`. Days off are written one at a time: should
  something fail between two, the request stays approved, `written` lists those
  that were marked, and both the person (409 `ASSISTANT_REQUEST_PARTLY_WRITTEN`)
  and the assistant are told how far it got. Should the process end between the
  taking and the writing, the request is approved with nothing in `written`.
  The page and the tool then say that it is not known to be written, and to
  look.
- **Declining writes nothing**, not even to the record. The assistant is told,
  with the advice not to ask again unless the person brings it up.

#### The link

Where a client can open a link for the person, LifePete asks it to (the
protocol's URL elicitation): the call is answered with the link and a sentence
saying what is asked for, the client shows both, and calls again by itself.
What it says of the link is not read, since having opened or closed it is
neither a yes nor a no; the second call answers how the request stands. It is
asked for once for each request, on the call that made it, and only when the
call says that the client can (`elicitation.url`), on the 2026-07-28 revision,
where a tool may answer that way. The request's id goes out with it
(`requestState`) and is believed only from the same token with the same
arguments.

Everyone else gets the link in the answer's words and in `approval_link`, and
so does a client on a deployment whose web app is not on https, since a client
refuses to open such a link. The link is made from `WEBAUTHN_ORIGIN`, which
every deployment already sets to its web app's address.

#### Where the person decides

`/api/assistant-requests` (`api/routers/assistant_requests.py`) is the person's
session's alone: the list of those waiting, one by its id, `/approve` and
`/decline`. Another account's request, one that has gone and one still waiting
whose token has stopped working are the same 404. An approval does not count
against the operator's ceiling on session writes, which is on `/api/beats`
alone ([account-controls.md](account-controls.md)).

The page (`ui/client/pages/assistant-request`) shows who asks, by the name in
Settings and, for an assistant that signed in, the site it comes from
(`client_domain`), and the change as it would be written, with nothing on it to
edit. A session is shown with those it would overlap, on any project,
since both would stay and the shared time would count twice; a plan's target
with what the plan says now. It goes by the request's state and never by the
button pressed, and a decision is not sent again by itself. Those waiting are
also first in the home page's Inbox and in Settings, above *Recent changes*.
The list does not look for overlaps (`overlaps: null`), since it is read at
every visit to the home page.

The web app and the API ship apart. On an API older than requests the lists are
empty, and a kind of change the page does not know has Decline and no Approve.

As with the timer, when to ask is told and not enforced, and so is that the
assistant never approves for the person. What holds is that its token cannot.
An assistant that also drives the browser the person is signed in with could
press the button, as it could press any other there.

### The record

Each real change leaves a row in `assistant_changes`: the token's id and the
name it had, the site of an assistant that signed in, what was done
(`timer.start`, `timer.stop`, `timer.switch`, `note.leave`, and for what the
person approved `session.log`, `day_off.mark` and `plan.set`), the session and
its project, and when. A tool's own change is written down by `AssistantWriter`
(`coach/writes/base.py`), the only thing a tool is given to change anything
with, and an approved one by the approval. A note on a project has no session
there, and what a note says is not repeated. Days off and a plan have none
either: the row for a range of days off says neither which days nor which type,
and a plan has a row for each project it named (84). A switch is one row, with
the session it closed and that one's project beside it; a switch with nothing
running is a start, and one whose start failed is a stop. A row that could not
be written is logged and does not undo the change.

- **Read in Settings**, under the list of assistants, as *Recent changes*:
  "Claude from claude.ai switched from Acme to Beta, today at 02:03 PM", "left a
  note on Acme", or "added a session on Acme, with your approval". It comes from
  `GET /api/account/assistant-changes`, the latest 50, newest first, which only
  a signed-in browser reaches.
- **Kept 90 days** (`ASSISTANT_CHANGE_DAYS`), then removed by a TTL index. It
  goes with the account when that is erased, and stays when the token is
  revoked. That a note was left stays too when the note is deleted.
- **It follows a project** that is merged into another or handed back by a
  deleted organisation, as the sessions do. A deleted project reads "a project
  that is gone".
- **Nobody else sees it** (51): no organisation's route reads it, and the back
  office shows none of it ([backoffice.md](backoffice.md)).

## Connecting an assistant

The steps for people are a page on lifepete.com, `site/docs/connect-an-assistant.md`,
with ChatGPT, VS Code, Codex, Cursor and Gemini CLI in it, as each maker's documentation had
them on 2026-12-24. A client that needs dynamic registration can't sign in and takes a token,
Cursor and Gemini CLI among them. The reference for whoever builds a client is beside it
(`site/docs/mcp.md`), with the tools, resources and prompts written from this server's code by
`api/scripts/dump_mcp.py`: a change to one is dumped and rendered in the same commit, or
pre-push fails (CLAUDE.md, *The documentation*).

What follows is about Claude, checked on 2026-12-15. Settings →
Integrations → *Assistants* shows the address and the commands, ready to copy.

By signing in:

- **claude.ai, and Claude Desktop with it**: Customize → Connectors → Add → Add
  custom connector, the address `https://api.lifepete.com/api/mcp`, the sign-in
  it detects, then *Connect*. That opens LifePete, to choose and say yes.
  Connectors added there appear in Claude Desktop. Claude calls the server from
  Anthropic's cloud, so it must be public on 443, which `api.lifepete.com` is.
- **For an organisation's Claude (Team or Enterprise)**: an owner adds the
  connector once, in the organisation's settings. Each member then presses
  *Connect* and signs in to their own LifePete account, so each has a grant of
  their own and nobody reads anybody else's hours. LifePete is not told that the
  connector is an organisation's.
- **Claude Code**:
  `claude mcp add --transport http lifepete https://api.lifepete.com/api/mcp`,
  then `/mcp`, choose `lifepete` and sign in.

With a token, for a client that cannot sign in. The URL carries the person's
timezone:

- **Claude Code**:
  `claude mcp add --transport http lifepete "https://api.lifepete.com/api/mcp?tz=Europe/Berlin" --header "Authorization: Bearer lpm_…"`.
  A token Claude Code sends in its own header is never swapped for OAuth: a
  rejected one shows as a failed connection.
- **claude.ai, and Claude Desktop with it**: Customize → Connectors → Add
  custom connector, the URL, sign-in **API key** sent as
  **Authorization: Bearer**, and the token.
- **Added for oneself, never for a Team or Enterprise organisation**: a
  connector added with a token shares it with every member, and a LifePete token
  reads one person's hours. An organisation's connector is added by signing in.

A self-hosted instance on a private network is reachable from Claude Code only,
either way. Signing in to one needs https or `localhost` (*Where it is offered*,
above).

`server.json`, at the root of the repository, describes the server for the MCP
Registry: its name, the address and nothing to fill in, since a client learns
from the 401 how to sign in. It is not published yet
([roadmaps/mcp.md](../roadmaps/mcp.md)).

### Using the resources and prompts

With the server added as `lifepete`, as the command above does:

- **In Claude Code, a prompt is a slash command**: `/lifepete:weekly_review`,
  `/lifepete:stand_up`, `/lifepete:contract_check`, `/lifepete:month_end`,
  `/lifepete:start_work`. None takes an argument.
- **In Claude Code, a resource is an `@` mention**: type `@` and pick one, or
  write the address after the server's name, as in
  `@lifepete:lifepete://week/current`. A project the menu does not list, or an
  older month, goes by its address, as in
  `@lifepete:lifepete://timesheet/<project id>/2026-03`; ask the assistant for
  the id, which `get_projects` gives. The documentation does not say whether
  the menu shows a resource's title, which is where the project's name is.
- **In claude.ai and Claude Desktop, ask in words.** Their documentation does
  not say that they offer a server's prompts or let a resource be attached.
  "Go over my week with me" calls the same tools the prompt names. Only the
  day-by-day month needs a client that reads resources; without one, the weeks
  (`get_ledger`) and the sessions (`get_beats`) are what an assistant has of a
  month.

## Privacy

What an outside assistant reads leaves LifePete for that assistant's provider,
under the person's account and terms there. PRIVACY.md, *Outside assistants*,
says so and lists what the tools and resources return, what an assistant can
change, ask for or write down and what is kept of it; the Settings section says
it in a few sentences. A tool or a resource that reads something new, a new
field in a tool's figures, or something new an assistant may change is written
there first.

## Tests

`api/src/test_api_mcp.py`, against real Mongo:

- the token routes: shown once, stored hashed, ten at most, revoked at once,
  someone else's token not found; the fresh sign-in, the passkey that renews
  it and the sign-out another instance took; lifetimes, the idle deadline and
  the checksum;
- the wall, both ways, suspension included;
- the protocol over HTTP: the handshake, the registry's tools as reads, the
  person's own data and no one else's, the URL's timezone deciding the day,
  the two kinds of error, and GET refused;
- through the SDK's own client, on both revisions, every tool's figures
  against the schema it declares;
- the lists: every session once across pages that end among ties, the day the
  clocks change, days far from Greenwich, a search that is never a pattern;
- the account's ceiling across two tokens, and the `Origin` check.

`api/src/test_api_mcp_reads.py` sets single tools against the route of the
page that shows the same figure, on the same data, billing in three currencies
among them, and holds that no byte of `get_approvals` is another member's,
whatever the role of who asks.

`api/src/test_api_mcp_resources.py` sets each resource against the tool or the
route it repeats, the timesheet's CSV cell by cell, and holds that somebody
else's project reads as one that does not exist, that a prompt names only
tools the server has, and that a ledger's link is the list's own entry and leads
to the sheet, with none where there is no sheet or on a revision without links;
through the SDK's client on both revisions. The views are there as well: each found by
its tool, in no list, and naming nothing outside itself. That they still fit the figures
is `ui/e2e/assistant-views.spec.ts`, which draws all three in Chromium from the server's
own page and answer, under the rule a client sets.

`api/src/test_api_mcp_reach.py` is the wall round a limited token. It plants a
sentinel in everything readable of a project outside the list, calls every tool
in the registry and reads every resource, and holds that no answer names it or
is changed by its being there, and that a token for every project is told each
one. Then every repository is read directly, a project outside is asked for by
name and by id, and the projects go: left, merged, handed back. Every tool that
changes something is in it as well: with the timer running outside the list,
none moves a stored byte of it or names the project, a note is left and a
change asked for only on what was given, the services under them refuse by
themselves, and a token that only reads is offered none. Billing is held there
too, under its tools as well: another client, its rates and amounts, and a
client's budget told with all its projects given and left out with some.

`api/src/test_api_mcp_writes.py` is what an assistant may change: a token's
scopes, each timer tool with the sentence of each refusal, a start that fails
after its switch's stop, the webhooks, `resolve_project` and the record.

`api/src/test_api_mcp_notes.py` is the notes: leaving one, each refusal, the
same one twice and two at once, the day's ceiling, a session that goes while one
is being left; reading them back, a page at a time and beside a session, with
text that tries to pass for a line of the tool's; that none is in a prompt of
Pete's; the app's routes; what a note follows; and the backup. That a note is
on no page of an organisation's, to its owner or to the member, is in
`test_organisations.py`'s wall.

`api/src/test_api_mcp_requests.py` is what the person approves: each kind from
the call to the app's own route after the approval, with every refusal; the same
call again, two at once, and `ask_again`; who may decide, two approvals at once,
one left too long, one whose token stopped working; a month approved meanwhile
and reopened, a day marked meanwhile, a range that fails between two days; and
the link, through the SDK's client on both revisions, with one that can open it
and one that cannot. That no organisation's page shows one is in
`test_organisations.py`'s wall.

`api/src/test_api_oauth.py` is an assistant that signs in: the 401 that leads to
the documents, and no other route's; what the page is told, and each request that
is sent nowhere or sent back; a yes, a no, an old sign-in and more than was
asked; the code for another client, late, twice and twice at once; the refresh
twice at once, after a lost answer and after a used one, by either half of the
pair; everything that ends a grant, the operator's sign-out and suspension among
it; and the SDK's own client from the 401 to a tool's answer and through a
refresh, with the test as the person on the page.
`src/beats/test_client_metadata.py` is the fetch: which addresses are public,
what a client's address may look like, that the address checked is the one
called, and the answers it does not take. The walls of `test_api_mcp.py` and
`test_api_mcp_reach.py` are run with a pasted token and with a signed-in one.

What the eight files over HTTP share is in `api/src/mcp_helpers.py`. Two starts
or two stops at once, and the API starting on an account with two open sessions,
are in `test_api_beats.py`; which project a directory or a repository belongs to
is `src/beats/test_project_places.py`'s.

What ends a token from outside these routes is tested where it lives: the
person's sign-out in `test_account_controls.py`, the operator's in
`test_operator_commands.py`, and the back office's dates without a name, a
site, a scope, a change, a request or a note in `test_operator.py`'s wall.

What the tools say is `src/beats/test_coach_tools.py`'s: the week's figures
beside its text, the notes that try to pass for something else, the refusals,
and that billing is neither offered to Pete nor run for him;
and for the tools over weeks, days off, focus and approvals,
`src/beats/test_coach_reads.py`'s.
`ui/client/pages/settings/assistantSetup.test.ts` pins the URL's encoding
(`Etc/GMT+1` would otherwise arrive as `Etc/GMT 1`) and the day a new token's
panel names, the list's UTC day. `AssistantsSection.test.tsx` beside it holds
that a token an older API made without its limit, or without a change asked for,
is revoked and never shown, that signing in comes first where the API offers it
and the list says how each is connected, that *Recent changes* is absent on an
API older than the record, and that the notes on projects the person left are
listed only when there are some; `assistantTokens.test.ts` holds what Settings
says a token reads, and `assistantChanges.test.ts` what it says of a change.
`NewAccessNotice.test.tsx` holds that a new assistant is said until it is
answered and then no more, on a first visit, in another tab, for two accounts in
one browser and where nothing can be stored; `Layout.test.tsx` holds which pages
have it. How the app shows and deletes notes is tested beside
`entities/assistant-note` and in `AssistantNotesPanel.test.tsx`.
`AssistantRequestPage.test.tsx` holds that a double click approves once, that
the page says what became of a request decided elsewhere, written in part or not
known to be written, and that a change it cannot show has no Approve.
`ConnectAssistantPage.test.tsx` holds that the API is handed the address as it
came, that nobody is let in before the click, that a double click sends once and
none counts as the page comes to the front, that only what was asked for is
offered, that the choices outlast a fresh sign-in, and that the browser is sent
to no address that is not safe.
