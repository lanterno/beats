/**
 * The runbooks: what to do when a queue row or an alert lands, as static
 * pages in the bundle (docs/backoffice.md § The pages). The alert runbooks
 * start from the `documentation` blocks in terraform/alerts.tf; a change to
 * one is made in both places, because the mail that pages the owner carries
 * that text and this page should not disagree with it.
 *
 * Each has a `reviewed_on`. After six months a runbook is marked stale: the
 * steps may still be right, but nobody has checked. Nothing records when one
 * was last *used* — that is a new record nobody has decided to keep.
 */

export interface Runbook {
	id: string;
	/** "When …" — the situation, as the operator meets it. */
	title: string;
	/** `YYYY-MM-DD`. */
	reviewed_on: string;
	/** What it is and why it matters, in a sentence or two. */
	about: string;
	steps: string[];
}

/** How long a runbook goes unreviewed before the page says so. */
export const STALE_AFTER_MONTHS = 6;

/** Whether `reviewed_on` is more than six calendar months before `today`. */
export function isStale(reviewedOn: string, today: Date): boolean {
	const [y, m, d] = reviewedOn.split("-").map(Number);
	if (!y || !m || !d) return true;
	const due = Date.UTC(y, m - 1 + STALE_AFTER_MONTHS, d);
	return today.getTime() >= due;
}

export const RUNBOOKS: Runbook[] = [
	{
		id: "job-failed",
		title: "A job failed",
		reviewed_on: "2026-11-14",
		about:
			"A queued command ran three times and failed each time. It will not try again: three attempts is terminal.",
		steps: [
			"Open Jobs and windows and read the job's last error. It is classified and cut to 500 characters; the full traceback is in the job runner's log at ERROR, which is also what paged you.",
			"Decide whether the command should still happen. Its rules are checked when it runs, so a deletion refused because the organisation gained an owner is the system working, not failing.",
			"If it should, fix the cause and queue the command again from its subject's page. There is no re-run: a new job starts a new window.",
		],
	},
	{
		id: "job-late",
		title: "A job is past its time",
		reviewed_on: "2026-12-22",
		about:
			"The job runner takes what is due every 15 minutes. A job more than half an hour past its time means that the runner has stopped, or that its run of this job died.",
		steps: [
			"Look at the runs of beats-operator-jobs in Cloud Run. None in the last half hour means that the runner has stopped: its schedule is in Cloud Scheduler, and a release that did not start stops it too. Mend that first, since nothing else that waits runs either.",
			"If it runs, its run of this job died, and its log says how far it got. The job is taken up again an hour after it was, three times in all. Then it is failed, and you are paged.",
			"Leave the job's subject alone until then. An erasure or a deletion that has started goes on where it stopped, so the account can't be given back and a second one is refused.",
		],
	},
	{
		id: "job-waiting",
		title: "A job is waiting out its window",
		reviewed_on: "2026-12-22",
		about:
			"What can't be undone waits before it runs, seven days for an erasure, so that a mistake can still be caught. Nothing is wrong.",
		steps: [
			"If it should happen, do nothing. The job runner takes it within 15 minutes of its time and checks its rules again first.",
			"If it should not, cancel it on Jobs and windows before then. Cancelling an erasure also lets the person sign in again.",
		],
	},
	{
		id: "organisation-owner",
		title: "An organisation lost its owner",
		reviewed_on: "2026-11-14",
		about:
			"Nobody can manage its members, its projects or its closing. The back office can act for it, but only while it has no owner and only when someone there asks.",
		steps: [
			"Do nothing on your own initiative. You step in only when someone from the organisation asks, by a mail that counts for their account, which you can point back to.",
			"Find the requester's account by the mail's address: the one that proved it, else the only one that carries it, else the one whose id they give. An address proved in the last seven days, or taken off the account, is not enough by itself: write to the account's other addresses first, the one proved longest ago first, those taken off too. Then open the organisation. Its page counts who is active by role; it never says who they are.",
			"Make the requester owner from the organisation's page. The review shows their role and the highest role any active member holds, and the act is refused unless they hold it. If someone outranks them, ask that person to write in instead: choosing among members is taking a side.",
			"If nobody will take it on, start closing it. Members get at least 30 days to take their projects with them; from the closing day it can be deleted, which hands each member their projects back first.",
		],
	},
	{
		id: "organisation-owners-suspended",
		title: "Every owner of an organisation is suspended",
		reviewed_on: "2026-11-14",
		about:
			"Its owners are still its owners, so the back office cannot act on it: a suspended owner counts, or suspending one would hand you their organisation. Until a suspension lifts, nobody there can manage it.",
		steps: [
			"Do not grant ownership or start closing. Both are refused while it has an owner, suspended or not.",
			"Find out why. Filter the audit log by account.suspend and account.erase, and open each account it names: an account's Organisations panel says whether it owns this one.",
			"If an owner's suspension was a mistake, or has done its job, unsuspend them from their account, and the row leaves by itself. An erasure's suspension lifts only by cancelling the erasure.",
			"If an owner's erasure runs, they stop being its owner. When none is left, the row becomes an organisation with no owner: follow that runbook, and only when someone there asks.",
		],
	},
	{
		id: "coach-cap",
		title: "A coach cap is close",
		reviewed_on: "2026-11-14",
		about:
			"An account has spent 80% or more of its monthly coach budget. When it reaches it, the coach stops for them until the month turns.",
		steps: [
			"Open the account and look at its coach spend a day. A steady month that ran a little high is different from one day that ran away.",
			"If the cap is doing its job, leave it. If the account needs more, raise its limit with Set limits, and note why in your own records: the audit keeps the change, not the reason.",
		],
	},
	{
		id: "many-people",
		title: "Many people come at once",
		reviewed_on: "2026-12-24",
		about:
			"Somebody told many others, or the coach has cost 80% of what everybody may cost in a month. Most of it holds by itself; what can run out is the coach's money, the day's mail and the database.",
		steps: [
			"Before, if you know the day: set min_instances to 1 in the tfvars, so that nobody waits for a cold start, set a ceiling for the coach and everybody together on Access and controls, and lower coach_monthly_budget_usd for the week. Then freeze the API's deploys from Releases once the last build is live.",
			"During, read Today for errors and latency, and Trust and safety for the hour's sign-ups. People from many networks who write something are people: leave them.",
			"If it is more than the service bears, slow sign-ups there: press Slow or pause all sign-ups, then a number, then Set this control. It ends by itself after four hours, and nobody who has an account is kept out.",
			"The coach's ceiling: raise it on Access and controls if these are people using him. If a few accounts are far above the rest, lower theirs instead. Past the ceiling everybody reads that he is back on the 1st.",
			"The day's codes by mail are a limit of their own, shared with confirmations and security notices. Leave it; its runbook is The day's mail is running out.",
			"After, take back what you set for the week, and lift the freeze.",
		],
	},
	{
		id: "database-limit",
		title: "The database is near its storage limit",
		reviewed_on: "2026-12-08",
		about:
			"What Atlas counts against the cluster's storage limit — the documents uncompressed, plus their indexes — has reached 80% of the limit the operator deployment is told. The cluster is resized by hand, so nothing grows it for you.",
		steps: [
			"Open Capacity and cost. The database tile says how much of the limit is used, the headline says when the pace reaches it, and the collections say which one is growing.",
			"If one collection grows out of proportion, find out why before paying for room: Trust and safety shows the accounts furthest from the median.",
			"Otherwise move the cluster to a larger tier in Atlas. In the same change set database_storage_limit_mb in the tfvars to the new tier's limit, or to null on a dedicated tier with no fixed ceiling, and deploy: until then the page measures against the old one.",
		],
	},
	{
		id: "organisation-waiting",
		title: "An organisation is sitting on approvals or absence requests",
		reviewed_on: "2026-11-14",
		about:
			"An approved month was superseded by a contract change and never reopened, or absence requests have waited for a decision. Both are the organisation's to answer; the back office names no member.",
		steps: [
			"Open the organisation. Check that it still has people with a role that decides.",
			"If it does, this is theirs to work through, and the row leaves when they do. If it does not, it is the lost-owner runbook.",
		],
	},
	{
		id: "control-paused",
		title: "Something is paused for everyone",
		reviewed_on: "2026-11-14",
		about:
			"An operator threw one of the platform's switches: the coach, webhook delivery, imports or sign-ups. Users of that thing get a fixed 409 sentence; everything else works.",
		steps: [
			"Open access and controls and read who set it, when it ends and why. Every pause ends by itself within 7 days at most.",
			"If the incident is over, clear it: the public API notices within 30 seconds. If it is not, leave it, and set it again before it expires if it must outlast its end.",
			"Webhooks paused were dropped, not held: the WEBHOOKS_PAUSED_DROPPED lines in the API's log count what was lost.",
		],
	},
	{
		id: "erasure-request",
		title: "Someone asks for erasure",
		reviewed_on: "2026-12-16",
		about:
			"A request arrives by mail at the address in PRIVACY.md. The law gives one month from that day; the promise is deletion seven days after queueing.",
		steps: [
			"Log it on Privacy and compliance the day it arrives, with a reference — a ticket number or the mail's date — and the account's id. Never a name or the address: the row outlives the account.",
			"Find the account by the mail's exact address. It counts for the account that proved that address. If none has and one account carries it, it counts for that one. If several carry it, ask for the account's id, which Settings and the suspension message show. An address proved in the last seven days, or taken off the account, is not enough by itself: write to the account's other addresses first, the one proved longest ago first, those taken off too. It may still be the owner's, taken off by somebody else, so a no from an address proved since does not settle it. Never require them to be inside the account. A request logged before you knew the id is not tied to the account: the queue keeps saying that nothing is queued for it, and the erasure does not close it. Close it by hand, as erased, once the job has run.",
			"Queue the erasure from the account's page. Queueing suspends the account with wording that names the day the window ends, so an impersonated request can still be stopped by them.",
			"Before the job runs, look for the account's addresses on Cloudflare's suppression list, on its Email Sending page, and take them off: nobody can find them once the account is gone. PRIVACY.md promises it.",
			"When the job runs, it closes the request naming the account as erased, which starts the year the request is kept. If there was no account, close it as no_account; if they changed their mind inside the window, cancel the job and close it as withdrawn.",
		],
	},
	{
		id: "build-failed",
		title: "The API's newest build failed",
		reviewed_on: "2026-12-22",
		about:
			"It ended before anything was deployed, so what served before still serves. But nothing pushed to main reaches customers either, and the web app ships by itself: it may already ask for what the API doesn't have yet.",
		steps: [
			"Open its log from Releases and read the step that failed: the back office's pages, the image, or terraform's apply.",
			"If the code is at fault, mend it on main: the next push builds again. If it was the cloud, re-run that same build, which deploys the same commit.",
			"If an apply was killed, it may have left a lock behind. terraform/README.md says how each is broken by hand.",
		],
	},
	{
		id: "bad-release",
		title: "A release is bad",
		reviewed_on: "2026-11-14",
		about:
			"Something broke right after a deploy. A build never rolls back: deploy_lock.sh skips a commit the live one already contains, so re-running an older build does nothing.",
		steps: [
			"Revert the change on main. The revert is a new commit, so it deploys like any other.",
			"Watch the Cloud Build run through its terraform apply, then the uptime checks and the 5xx share.",
			"The web app ships separately, from the deploy job in .github/workflows/ui.yml: a bad SPA is reverted the same way, and its revert ships on its own.",
		],
	},
	{
		id: "uptime",
		title: "An uptime check is failing",
		reviewed_on: "2026-11-14",
		about:
			"An uptime check on the API's /health or the web app's / is failing from more than one probe location.",
		steps: [
			"The failed checks are in Logging with their reason: DNS, TLS, timeout, status or content.",
			"/health does not touch MongoDB: if it passes while the app fails, look at the database.",
		],
	},
	{
		id: "api-5xx",
		title: "The API is answering 5xx",
		reviewed_on: "2026-11-14",
		about: "More than 2% of the API's requests over five minutes were answered with a 5xx.",
		steps: [
			"The request log has each one (httpRequest.status>=500), and the API's own log lines beside it carry the traceback.",
			"If it started with a deploy, it is the bad-release runbook.",
		],
	},
	{
		id: "api-latency",
		title: "The API is slow",
		reviewed_on: "2026-11-14",
		about: "The API's p95 latency has been above 5 s for ten minutes.",
		steps: [
			"The dashboard shows whether instances are at their maximum or starting cold; a cold start takes about 30 s.",
			'The request log, filtered on httpRequest.latency>"5s", shows which routes.',
		],
	},
	{
		id: "api-instances",
		title: "The API is at its maximum instances",
		reviewed_on: "2026-11-14",
		about: "Every instance the API may run has been busy for ten minutes.",
		steps: [
			"Slow requests hold instances: look at the latency chart first.",
			"If traffic has simply grown, raise max_instances in the tfvars.",
		],
	},
	{
		id: "public-route-failures",
		title: "A public route is failing",
		reviewed_on: "2026-11-14",
		about:
			"A public route has failed more than 20 times in ten minutes; the incident names the route.",
		steps: [
			"Query the request log for that route and group by httpRequest.remoteIp to see who is behind it.",
		],
	},
	{
		id: "api-rejections",
		title: "Rejections are spiking",
		reviewed_on: "2026-11-14",
		about: "The API has turned away more than 200 requests under /api/ in ten minutes.",
		steps: [
			"The dashboard splits them by status.",
			"The request log, grouped by httpRequest.remoteIp and httpRequest.userAgent, shows whether it is one client retrying or many addresses.",
		],
	},
	{
		id: "mail-failing",
		title: "Mail is failing",
		reviewed_on: "2026-12-16",
		about:
			"The mail server did not take a mail from the API, which tried once. Codes for signing up, for signing in by email and for confirming an address go by mail, and a removal that waits seven days begins only once its mail is taken.",
		steps: [
			"The MAIL_FAILED lines in the API's log say what each was for, how it failed and the server's code; never to whom. Those are in Cloudflare's Email Sending page.",
			"SMTPAuthenticationError is the token: add a new version of beats-mail-smtp-url, then force a new revision as terraform/README.md says (The API's Secrets). Running the last build again makes none. A timeout, or a code starting with 4, is the server's, and passes by itself or is on its status page.",
			"SMTPRecipientsRefused is the Cloudflare account, when it may write only to addresses it has verified: look at its plan. One SMTPDataError with a code starting with 5, among mails that went, is one dead mailbox on Cloudflare's suppression list. Its page can clear it, and nothing else is wrong.",
			"If it will not be back today, set mail_from to empty in the tfvars and deploy: people sign up without a code again, and addresses already proved stay proved. Where signing in by email is on, this shuts out everybody whose only way in is email. People shows how many.",
		],
	},
	{
		id: "mail-ceiling",
		title: "The day's mail is running out",
		reviewed_on: "2026-12-16",
		about:
			"Half of the day's codes were sent, or all of them, or all of the day's notices of account changes. It starts again at midnight UTC. With the codes spent nobody can sign up or sign in by email by then; with the notices spent nobody is told of a change, and no removal that waits can begin.",
		steps: [
			"The line in the API's log says which: MAIL_HALF_SPENT, MAIL_SPENT, CONFIRMS_SPENT or NOTICES_SPENT. CONFIRMS_SPENT is the codes by which signed-in people confirm that it is them, which are counted apart.",
			"For the codes, see in the request log whether they were asked for at /api/auth/register/start, by people signing up, at /api/auth/email/start, by people signing in by email, or at /api/account/addresses/code, by accounts confirming an address.",
			"Many sign-ups started and few finished, which are the ones Trust and safety counts, is a flood, and from several networks, since one gets 30 codes a day: pause sign-ups from Access and controls until it stops. That stops no code of an account's own, and none asked for at /api/auth/email/start: where those are the flood, setting email_sign_in_enabled to false in the tfvars stops them, and shuts out everybody whose only way in is email. People shows how many.",
			"Anything else is growth: raise the ceiling in api/src/beats/auth/email_codes.py, under what Cloudflare takes in a day.",
			"NOTICES_SPENT has nothing to do with sign-ups: it is a few accounts changing what opens them back and forth, each told of 20 changes a day. The ceiling is in api/src/beats/api/notices.py.",
		],
	},
];

export const runbook = (id: string): Runbook | undefined => RUNBOOKS.find((r) => r.id === id);
