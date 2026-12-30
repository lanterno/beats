import { useEffect } from "react";
import { holdsSession } from "@/features/auth";
import { APP_NAME, ASSISTANT_NAME, config, SEAT_PRICE } from "@/shared/config";
import { loadLandingAnalytics } from "@/shared/lib";
import { CodeBlock, Pete } from "@/shared/ui";
import { FREELANCE, HOBBIES, OVERTIME, TEAMS } from "./addresses";
import { Frame } from "./Frame";
import {
	BalancePicture,
	Card,
	ClientsPicture,
	DocLink,
	EmployerPicture,
	EveningPicture,
	FinalCta,
	GITHUB_URL,
	Hero,
	SectionHead,
	StartPicture,
	WeekPicture,
	WriteTo,
} from "./parts";

/*
 * What this page says is what works for whoever reads it: every claim has a picture of
 * the real thing beside it, a line to paste or a link to where it is written down.
 */

const LATEST_RELEASE = `${GITHUB_URL}/releases/latest`;

/** The commands of the README's "Run your own", which has them for whoever starts there. */
const RUN_YOUR_OWN = `mkdir lifepete && cd lifepete
curl -fLO ${LATEST_RELEASE}/download/compose.yml
curl -fLO ${LATEST_RELEASE}/download/setup.sh
sh setup.sh
docker compose up -d`;

/** HomebrewFormula/README.md says what each does. */
const INSTALL_DAEMON = `brew tap lanterno/beats ${GITHUB_URL}
brew trust --formula lanterno/beats/beatsd
brew install beatsd
beatsd pair <code>
brew services start beatsd`;

// ───────────────────────── the first timer ──────────────────────────

function Start() {
	return (
		<section id="start" className="homepage-stop" aria-label="Start">
			<div className="homepage-stop-text">
				<h2 className="homepage-section-title">Give it a name and start the clock.</h2>
				<p className="homepage-stop-body">
					A guitar, an exam, a garden, a job: each one is a project. Start with one, and add the
					next when you want.
				</p>
				<p className="homepage-stop-body">
					Your hours from another tracker can come along as a CSV file.
				</p>
				{config.docsUrl ? (
					<DocLink href={`${config.docsUrl}/switching.html`}>Coming from another tracker</DocLink>
				) : (
					<DocLink href={`${GITHUB_URL}/blob/main/docs/time-import.md`}>
						Coming from another tracker
					</DocLink>
				)}
			</div>
			<StartPicture />
		</section>
	);
}

// ───────────────────────── all of it ──────────────────────────

/** Everybody the page is for, and the page of each. Only lifepete.com has those pages. */
function AllYourTime() {
	return (
		<section id="all" className="homepage-section" aria-label="All your time">
			<SectionHead eyebrow="All your time" title="One account for all the time you track." />
			<p className="homepage-stop-body is-under-title">
				{APP_NAME} is for hobbies, for people who like to know where their time goes, for employees,
				for freelancers and for companies. You may be more than one of these. A guitar after work, a
				job with a contract, a client on Saturday: they are all projects in one account, side by
				side in one week. Start with any of them, and add the next when you want.
			</p>
			<div className="homepage-cards is-two">
				<Card title="Something of your own">
					<p>
						A hobby, a language, an exam, a side project. Set a goal for the week, or only count,
						and see the whole year day by day.
					</p>
					<DocLink href={HOBBIES}>Hobbies, studying and side projects</DocLink>
				</Card>
				<Card title="A job with a contract">
					<p>
						Your hours against your contract, with holidays and days off counted, and a balance
						every day. Your employer doesn't have to use it.
					</p>
					<DocLink href={OVERTIME}>Your overtime and your own record</DocLink>
				</Card>
				<Card title="Work for clients">
					<p>
						A rate and a budget for each client, the month's amount, and a report the client opens
						without an account.
					</p>
					<DocLink href={FREELANCE}>What to bill each client</DocLink>
				</Card>
				<Card title="A team and its projects">
					<p>
						Give people projects, see the hours on them and approve the month. What else they track
						stays theirs.
					</p>
					<DocLink href={TEAMS}>A team's hours, month by month</DocLink>
				</Card>
			</div>
		</section>
	);
}

// ───────────────────────── the evening ──────────────────────────

function Evening() {
	return (
		<section id="evening" className="homepage-section" aria-label="In the evening">
			<SectionHead title="A light sky by day, a dark one for the evening." />
			<p className="homepage-stop-body is-under-title">
				You pick the sky in Settings, on a computer or on a phone. Every page is checked for text
				that is hard to read in both.
			</p>
			<div className="mt-8">
				<EveningPicture />
			</div>
		</section>
	);
}

// ───────────────────────── the balance ──────────────────────────

function Balance() {
	return (
		<section id="balance" className="homepage-section" aria-label="The balance">
			<div className="homepage-stop is-inside">
				<div className="homepage-stop-text">
					<h2 className="homepage-section-title">
						Are you owed any? Your balance tells you every day.
					</h2>
					<p className="homepage-stop-body">
						Make your job a project and give it your contract. {APP_NAME} holds your hours against
						it, the public holidays where you work and your time off, and says how far over or under
						you are.
					</p>
				</div>
				<BalancePicture />
			</div>
			<div className="homepage-cards homepage-hero-cards">
				<Card title="Your contract as it is">
					<p>
						Full time, part time as a percentage, or a number of hours. When it changes, the old
						terms go on counting for the days they covered.
					</p>
				</Card>
				<Card title="Days off already counted">
					<p>
						Pick your country and region and its public holidays are taken off. So are the vacation
						and sick days you book, half days too, and you see how much vacation is left.
					</p>
				</Card>
				<Card title="A month to hand over">
					<p>
						Any month of your job downloads as a CSV file with a row for each day. The rest exports
						too, as CSV or JSON.
					</p>
				</Card>
			</div>
			<p className="homepage-after">
				<DocLink href={`${GITHUB_URL}/blob/main/docs/work-contracts.md`}>
					How the balance is counted
				</DocLink>
			</p>
		</section>
	);
}

// ───────────────────────── clients ──────────────────────────

function Clients() {
	return (
		<section id="clients" className="homepage-stop" aria-label="Clients">
			<div className="homepage-stop-text">
				<h2 className="homepage-section-title">What to bill each client this month.</h2>
				<p className="homepage-stop-body">
					Give a client a rate, and a project one of its own where it differs. The month then adds
					itself up from your timers, in the client's currency.
				</p>
				<p className="homepage-stop-body">
					Set a budget in hours or money and see what is left of it. Share a month as a link, and
					the client reads it without an account. {APP_NAME} doesn't write the invoice.
				</p>
				<DocLink href={`${GITHUB_URL}/blob/main/docs/billing.md`}>How billing works</DocLink>
			</div>
			<ClientsPicture />
		</section>
	);
}

// ───────────────────────── the assistant ──────────────────────────

function Assistant() {
	const address = `${config.apiBaseUrl}/api/mcp`;
	return (
		<section id="assistant" className="homepage-section" aria-label="Your assistant">
			<SectionHead
				eyebrow="Your assistant"
				title="Ask the assistant you already use about your hours."
			/>
			<div className="homepage-cards is-two">
				<Card title="Connect it">
					<p>In Claude, open Customize → Connectors, add a custom connector and paste this.</p>
					<CodeBlock label="Address" code={address} />
					<p>In Claude Code, paste this, then type /mcp and sign in.</p>
					<CodeBlock
						label="Claude Code"
						code={`claude mcp add --transport http lifepete ${address}`}
					/>
					<p>Other assistants that speak MCP take the same address.</p>
				</Card>
				<Card title="Then ask">
					<ul className="homepage-asks">
						<li>“How many hours of Spanish did I do last week?”</li>
						<li>“What did I work on last Tuesday?”</li>
						<li>“How is my week against the contract?”</li>
						<li>“What does Studio Kite owe for November?”</li>
					</ul>
					<p>
						You choose which projects it reads. It can start and stop your timer if you allow that,
						and a session or a day off it wants to add waits for you to approve.
					</p>
					<div className="homepage-pete">
						<Pete crop="figure" size={64} />
						<p>
							No assistant of your own? {ASSISTANT_NAME}, the AI in the app, knows your week and
							your contract too.
						</p>
					</div>
				</Card>
			</div>
			<p className="homepage-after">
				{config.docsUrl ? (
					<DocLink href={`${config.docsUrl}/connect-an-assistant.html`}>
						How to connect one, and what it can read and do
					</DocLink>
				) : (
					<DocLink href={`${GITHUB_URL}/blob/main/docs/mcp.md`}>
						What an assistant can read and do
					</DocLink>
				)}
			</p>
		</section>
	);
}

// ───────────────────────── who sees what ──────────────────────────

function Employer() {
	return (
		<section id="employer" className="homepage-section" aria-label="Who sees what">
			<SectionHead
				eyebrow="Who sees what"
				title="Your employer sees its own projects, and none of yours."
			/>
			<div className="homepage-stop is-inside">
				<div className="homepage-cards is-one">
					<Card title="It sees, on its own projects, once you accept its invitation">
						<ul className="homepage-list">
							<li>your name and an email address</li>
							<li>when each session started and ended, and its note</li>
							<li>days off: the date and the kind</li>
							<li>the contract, and the balance it comes to</li>
						</ul>
					</Card>
					<Card title="It never sees">
						<ul className="homepage-list">
							<li>your own projects, not even that you have any</li>
							<li>which apps you use, or how focused you were</li>
							<li>your calendar, or what you ask an assistant</li>
						</ul>
					</Card>
				</div>
				<EmployerPicture />
			</div>
			<p className="homepage-stop-body is-centred">
				The firm gets each person's hours on its projects, months to approve, requests for time off,
				teams with their managers, and the record as CSV. People keep one account, and take it with
				them when they leave.
			</p>
			<p className="homepage-after">
				<DocLink href={`${GITHUB_URL}/blob/main/docs/organisations.md`}>The four rules</DocLink>
			</p>
		</section>
	);
}

// ───────────────────────── running it yourself ──────────────────────────

function RunYourOwn() {
	return (
		<section id="own" className="homepage-section" aria-label="Run it yourself">
			<SectionHead
				eyebrow="Run it yourself"
				title="All of it can also run on a machine of yours."
			/>
			<div className="homepage-cards is-narrow">
				<Card title="With Docker, on amd64 or arm64">
					<CodeBlock prose label="Paste this" code={RUN_YOUR_OWN} />
					<p>
						Then open http://localhost:6008 on that machine and make your account. To reach it from
						others it needs a host name and https, which the guide shows. A Raspberry Pi 4 can't run
						it: the database asks for a newer processor.
					</p>
					<DocLink href={`${GITHUB_URL}/blob/main/docs/self-hosting.md`}>
						The guide, with updates and backups
					</DocLink>
				</Card>
			</div>
		</section>
	);
}

// ───────────────────────── the price ──────────────────────────

/**
 * The decided prices (docs/pricing.md), shown struck through while the
 * beta's 100% discount applies — the price is known before it is charged.
 * Figures here are the decision's words, not a billing system's: nothing
 * is collected during the beta.
 */
function PricingSection() {
	return (
		<section id="pricing" className="homepage-pricing" aria-label="Pricing">
			<div className="homepage-section-head">
				<p className="homepage-section-eyebrow">Pricing</p>
				<h2 className="homepage-section-title">
					Free during the beta, and this is the price after it.
				</h2>
			</div>
			<div className="homepage-pricing-grid">
				<div className="homepage-price-card">
					<h3 className="homepage-card-title">Personal</h3>
					<p className="homepage-price-figure">Free</p>
					<p className="homepage-card-text">
						Everything the app does for one person, also after the beta. Joining or leaving an
						organisation never costs you anything.
					</p>
				</div>
				<div className="homepage-price-card">
					<h3 className="homepage-card-title">Organisations</h3>
					<p className="homepage-price-figure">
						<s className="homepage-price-struck">€{SEAT_PRICE.yearly}</s>{" "}
						<span className="homepage-price-beta">Free during beta</span>
					</p>
					<p className="homepage-card-text">
						Free for up to five people; from the sixth on, €{SEAT_PRICE.yearly} a month for each
						person, the first five too.
					</p>
					<p className="homepage-card-text">
						That is with a yearly bill; with a monthly one it is €{SEAT_PRICE.monthly}. Both are
						plus VAT where it applies. Nobody pays before the beta ends, and you are told in
						advance. Everybody who has joined counts, whatever they do in it.
					</p>
					<p className="homepage-card-text">
						Everybody signs in with a passkey, a code by email, Google or GitHub.
					</p>
					<p className="homepage-card-text">
						A question about the price, or about using {APP_NAME} in your firm? Write to <WriteTo />
						.
					</p>
				</div>
			</div>
		</section>
	);
}

// ───────────────────────── who makes it ──────────────────────────

function WhoMakesIt() {
	return (
		<section className="homepage-section" aria-label="Who makes it">
			<div className="homepage-cards is-two">
				<Card title="Made by one person">
					<div className="homepage-founder">
						<div className="homepage-founder-avatar" aria-hidden>
							<span className="font-heading">A</span>
						</div>
						<p className="homepage-founder-quote">
							“I built {APP_NAME} because I wanted to know where my hours actually went. Not for a
							manager — for me.”
						</p>
					</div>
					<DocLink href="https://github.com/lanterno">Ahmed Elghareeb on GitHub</DocLink>
				</Card>
				<Card title="Made in the open">
					<p>
						All of the code is on GitHub under the MIT licence, and so are the reasons behind it.
						Report a bug there, or say what is missing.
					</p>
					<DocLink href={`${GITHUB_URL}/discussions/categories/ideas`}>Share an idea</DocLink>
				</Card>
			</div>
		</section>
	);
}

// ───────────────────────── the terminal and the editor ──────────────────────────

function Developers() {
	return (
		<section id="developers" className="homepage-section" aria-label="Outside the browser">
			<SectionHead
				eyebrow="Outside the browser"
				title="Your timer, from the terminal and the editor."
			/>
			<div className="homepage-cards is-two">
				<Card title="beatsd, in the background">
					<p>
						It scores how focused you are. On Mac and Windows it can offer a timer once you have
						been at one of your projects for eight minutes. You start it; it never does.
					</p>
					<CodeBlock
						prose
						label="Homebrew, on Mac and Linux. The code is in Settings → Daemon."
						code={INSTALL_DAEMON}
					/>
					<p>
						Once a minute it sends which app was in front, how long you were idle, how often you
						switched, the scores and the project your timer is on; with the editor extension also
						the folder, the git branch and the language. Never which keys you press or a window's
						title.
					</p>
					<DocLink href={LATEST_RELEASE}>For Windows, and the files themselves</DocLink>
					<DocLink href={`${GITHUB_URL}/blob/main/PRIVACY.md#the-daemon-and-the-editor-extension`}>
						Everything it sends
					</DocLink>
				</Card>
				<Card title="VS Code">
					<p>
						Tells beatsd which repository you are in, and shows the day's score in the status bar.
						It needs beatsd beside it.
					</p>
					<CodeBlock
						label="With the .vsix from the latest release"
						code="code --install-extension beats-vscode-*.vsix"
					/>
					<DocLink href={LATEST_RELEASE}>The latest release</DocLink>
					<h3 className="homepage-card-title homepage-testing">In testing: phone and Mac</h3>
					<p>
						The apps for Android, iPhone and the Mac are in no store yet. The web app works on a
						phone and installs from the browser.
					</p>
				</Card>
			</div>
		</section>
	);
}

export default function HomePage() {
	useEffect(() => {
		// It counts who comes, and somebody with an account who reads a section is none of them.
		if (!holdsSession()) loadLandingAnalytics();
		// For whoever has been here before, the service worker answers with the empty shell, so a
		// link to a section from another page finds none until this has drawn.
		const section = window.location.hash.slice(1);
		if (section && window.scrollY === 0) document.getElementById(section)?.scrollIntoView();
	}, []);

	return (
		<Frame isHome>
			<Hero
				title="Know where your hours went, and whether you are owed any."
				second={{ href: "#own", label: "Run it on your own server" }}
				picture={<WeekPicture first />}
			>
				A time tracking app for everyone: for hobbies, side projects, studying or your full-time
				job. Start a timer when you begin. Give {APP_NAME} your contract, if you have one, and it
				says how far over or under you are.
			</Hero>
			<Start />
			{config.docsUrl && <AllYourTime />}
			<Evening />
			<Balance />
			<Clients />
			<Assistant />
			<Employer />
			<RunYourOwn />
			<PricingSection />
			<WhoMakesIt />
			<Developers />
			<FinalCta title="Start with today.">
				One project and one button. Everything else can wait.
			</FinalCta>
		</Frame>
	);
}
