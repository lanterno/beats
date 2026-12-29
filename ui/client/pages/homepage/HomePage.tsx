import { ArrowRight, Clock, KeyRound, Scale, Send } from "lucide-react";
import { useEffect } from "react";
import { BrandMark, Button, CodeBlock, Pete, SkyBackdrop } from "@/shared/ui";
import "./HomePage.css";
import { APP_NAME, ASSISTANT_NAME, CONTACT_EMAIL, config, SEAT_PRICE } from "@/shared/config";
import { loadLandingAnalytics } from "@/shared/lib";
// Made-up people in the real app, photographed by `scripts/home-pictures.mjs`.
import balancePicture from "./pictures/balance.webp";
import balancePhone from "./pictures/balance-phone.webp";
import clientsPicture from "./pictures/clients.webp";
import clientsPhone from "./pictures/clients-phone.webp";
import employerPicture from "./pictures/employer.webp";
import employerPhone from "./pictures/employer-phone.webp";
import startPicture from "./pictures/start.webp";
import startPhone from "./pictures/start-phone.webp";
import weekPicture from "./pictures/week.webp";
import weekPhone from "./pictures/week-phone.webp";

/*
 * What this page says is what works for whoever reads it: every claim has a picture of
 * the real thing beside it, a line to paste or a link to where it is written down.
 */

// lucide-react removed brand-mark icons (trademark policy), so we ship our own
// small GitHub mark. Matches the simple-icons / GitHub-octocat path.
function Github({
	className,
	"aria-hidden": ariaHidden,
}: {
	className?: string;
	"aria-hidden"?: boolean;
}) {
	return (
		<svg
			className={className}
			viewBox="0 0 24 24"
			fill="currentColor"
			aria-hidden={ariaHidden ?? true}
			focusable="false"
		>
			<title>GitHub</title>
			<path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.11.79-.25.79-.56 0-.28-.01-1.02-.02-2-3.2.7-3.87-1.54-3.87-1.54-.52-1.33-1.27-1.68-1.27-1.68-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.18 1.76 1.18 1.03 1.76 2.69 1.25 3.34.95.1-.74.4-1.25.73-1.54-2.55-.29-5.24-1.28-5.24-5.69 0-1.26.45-2.29 1.18-3.1-.12-.29-.51-1.46.11-3.04 0 0 .96-.31 3.16 1.18a10.94 10.94 0 0 1 5.75 0c2.2-1.49 3.16-1.18 3.16-1.18.62 1.58.23 2.75.11 3.04.74.81 1.18 1.84 1.18 3.1 0 4.42-2.69 5.39-5.25 5.68.41.36.78 1.06.78 2.14 0 1.55-.01 2.79-.01 3.17 0 .31.21.68.8.56C20.21 21.39 23.5 17.08 23.5 12 23.5 5.65 18.35.5 12 .5z" />
		</svg>
	);
}

const GITHUB_URL = "https://github.com/lanterno/beats";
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

// Vite injects this at build time when VITE_GIT_SHA is set (CI / Cloud Build).
// Falls back to "dev" locally so the footer never reads as fake metric.
const DEPLOY_SHA = (import.meta.env.VITE_GIT_SHA as string | undefined)?.slice(0, 7) ?? "dev";

// ───────────────────────── nav ──────────────────────────

function Nav() {
	return (
		<nav className="homepage-nav">
			<div className="homepage-nav-inner">
				<a href="#top" className="homepage-wordmark">
					<BrandMark className="w-6 h-6 shrink-0" />
					<span>{APP_NAME}</span>
				</a>
				<div className="homepage-nav-links">
					<a href="#pricing" className="homepage-nav-link">
						Pricing
					</a>
					<a
						href={GITHUB_URL}
						target="_blank"
						rel="noreferrer"
						className="homepage-nav-link homepage-nav-github"
						aria-label="View on GitHub"
					>
						<Github className="w-3.5 h-3.5" aria-hidden />
						<span>GitHub</span>
					</a>
					<a href="/sign-in" className="homepage-nav-signin">
						Sign in
					</a>
				</div>
			</div>
		</nav>
	);
}

// ───────────────────────── parts ──────────────────────────

/**
 * To making an account. The links to `/sign-in` load the page, as a router's would
 * not: the analytics script may run on this page alone (shared/lib/landingAnalytics.ts).
 */
function GetStarted() {
	return (
		<Button asChild size="lg" className="homepage-cta-primary">
			<a href="/sign-in?new">
				<span>Get started</span>
				<ArrowRight className="w-4 h-4" aria-hidden />
			</a>
		</Button>
	);
}

type PictureProps = {
	wide: string;
	phone: string;
	/** The wide picture's size and the phone's, which keep the page still while they load. */
	size: [number, number];
	phoneSize: [number, number];
	alt: string;
	caption: string;
	/** On the first screen, so it is not left for later. */
	first?: boolean;
};

function Picture({ wide, phone, size, phoneSize, alt, caption, first = false }: PictureProps) {
	return (
		<figure className="homepage-picture">
			<picture>
				<source
					media="(max-width: 640px)"
					srcSet={phone}
					width={phoneSize[0]}
					height={phoneSize[1]}
				/>
				<img
					src={wide}
					width={size[0]}
					height={size[1]}
					alt={alt}
					loading={first ? "eager" : "lazy"}
					decoding="async"
				/>
			</picture>
			<figcaption>{caption}</figcaption>
		</figure>
	);
}

function SectionHead({ eyebrow, title }: { eyebrow: string; title: string }) {
	return (
		<div className="homepage-section-head">
			<p className="homepage-section-eyebrow">{eyebrow}</p>
			<h2 className="homepage-section-title">{title}</h2>
		</div>
	);
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
	return (
		<div className="homepage-card">
			<h3 className="homepage-card-title">{title}</h3>
			{children}
		</div>
	);
}

function DocLink({ href, children }: { href: string; children: string }) {
	return (
		<a href={href} target="_blank" rel="noreferrer" className="homepage-link">
			{children}
			<ArrowRight className="w-3.5 h-3.5" aria-hidden />
		</a>
	);
}

// ───────────────────────── the first screen ──────────────────────────

function Hero() {
	return (
		<section id="top" className="homepage-hero">
			<div className="homepage-hero-inner">
				<div className="homepage-hero-text">
					<h1 className="homepage-hero-title">
						Know where your hours went, and whether you are owed any.
					</h1>
					<p className="homepage-hero-subtitle">
						A time tracking app for everyone: for hobbies, side projects, studying or your full-time
						job. Start a timer when you begin. Give {APP_NAME} your contract, if you have one, and
						it says how far over or under you are.
					</p>
					<div className="homepage-hero-cta">
						<GetStarted />
						<a href="#own" className="homepage-cta-secondary">
							<span>Run it yourself</span>
						</a>
					</div>
					<ul className="homepage-hero-trust" aria-label="In short">
						<li>
							<Send className="w-3 h-3" aria-hidden />
							Free for one person
						</li>
						<li>
							<KeyRound className="w-3 h-3" aria-hidden />
							No password
						</li>
						<li>
							<Scale className="w-3 h-3" aria-hidden />
							Open source, MIT
						</li>
					</ul>
				</div>
				<Picture
					first
					wide={weekPicture}
					phone={weekPhone}
					size={[1072, 768]}
					phoneSize={[732, 996]}
					alt="One person's week in the app, a row for each day: an office job from Monday to Thursday, a guitar, a Spanish course and a podcast, each with its hours, and 43 hours 12 minutes for the week."
					caption="One person's week: a job, a course, a guitar and a podcast. The person is made up; the page is the app's."
				/>
			</div>
		</section>
	);
}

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
			<Picture
				wide={startPicture}
				phone={startPhone}
				size={[1104, 810]}
				phoneSize={[764, 944]}
				alt="The question What are you working on? with Guitar written under it, three kinds to pick from, Day job, Freelance and Side project, with Side project picked, and the button Start the clock."
				caption="The first page of a new account."
			/>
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
				<Picture
					wide={balancePicture}
					phone={balancePhone}
					size={[1392, 562]}
					phoneSize={[764, 952]}
					alt="A day job at 80 percent: 8.3 hours over, made of the hours worked since October less the hours expected, beside this week's 26.9 hours expected, with Christmas Day already taken off."
					caption="An 80 % job in Zürich, in Christmas week. The person is made up; the page is the app's."
				/>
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
				<h2 className="homepage-section-title">What each client owes you this month.</h2>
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
			<Picture
				wide={clientsPicture}
				phone={clientsPhone}
				size={[1392, 702]}
				phoneSize={[764, 780]}
				alt="A client called Studio Kite in November: 21.75 billable hours at 95 euros, 2,066.25 euros, with a line for the newsletter and one for the website."
				caption="One client's month, from two projects."
			/>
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
					<Card title="It sees, on its own projects">
						<ul className="homepage-list">
							<li>your name or email address</li>
							<li>when each session started and ended, and its note</li>
							<li>days off: the date and the kind</li>
							<li>the contract, and the balance it comes to</li>
						</ul>
					</Card>
					<Card title="It never sees">
						<ul className="homepage-list">
							<li>your own projects, not even that you have any</li>
							<li>whether your timer is running now</li>
							<li>which apps you use, or how focused you were</li>
							<li>your calendar, or what you ask an assistant</li>
						</ul>
					</Card>
				</div>
				<Picture
					wide={employerPicture}
					phone={employerPhone}
					size={[1392, 940]}
					phoneSize={[764, 940]}
					alt="The page an employee opens to see what the employer sees: the project, the month's 153.13 hours, a balance of 10.5 hours ahead, and each session's start, end and length."
					caption="Every member can open this page. It is the employer's own view, narrowed to them."
				/>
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
			<SectionHead eyebrow="Run it yourself" title="All of it runs on a machine of yours." />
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

/**
 * The address to write to, shown as it is. Cloudflare, in front of lifepete.com, hides every
 * address it finds in a page and adds a script that shows it again. Between these two comments
 * it leaves one alone, as on the documentation's pages (scripts/site_page.py), so a firm that
 * reads the price can copy the address, with scripts or without. JSX has no way to write a
 * comment, hence the markup as a string; it is made of constants alone.
 */
function WriteTo() {
	return (
		<span
			// biome-ignore lint/security/noDangerouslySetInnerHtml: constants of ours, and the only way to write a comment
			dangerouslySetInnerHTML={{
				__html: `<!--email_off--><a class="homepage-address" href="mailto:${CONTACT_EMAIL}">${CONTACT_EMAIL}</a><!--/email_off-->`,
			}}
		/>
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

// ───────────────────────── the end ──────────────────────────

function FinalCta() {
	return (
		<section className="homepage-final-cta">
			<h2 className="homepage-section-title">Start with today.</h2>
			<p className="homepage-final-sub">One project and one button. Everything else can wait.</p>
			<div className="homepage-final-actions">
				<GetStarted />
			</div>
		</section>
	);
}

function FooterNew() {
	return (
		<footer className="homepage-footer">
			<div className="homepage-footer-cols">
				<FooterCol
					title="Product"
					links={[
						{ label: "Sign in", href: "/sign-in" },
						{ label: "Pricing", href: "#pricing" },
						{ label: "Run it yourself", href: "#own" },
						{ label: "Terminal and editor", href: "#developers" },
						...(config.docsUrl
							? [{ label: "Documentation", href: `${config.docsUrl}/index.html` }]
							: []),
					]}
				/>
				<FooterCol
					title="Open source"
					links={[
						{ label: "GitHub repo", href: GITHUB_URL },
						{ label: "MIT License", href: `${GITHUB_URL}/blob/main/LICENSE` },
						{ label: "Changelog", href: `${GITHUB_URL}/releases` },
						{ label: "Discussions", href: `${GITHUB_URL}/discussions` },
						{ label: "Contributing", href: `${GITHUB_URL}/blob/main/CONTRIBUTING.md` },
						{ label: "Support on Ko-fi", href: "https://ko-fi.com/lanterno" },
					]}
				/>
				<FooterCol
					title="Legal"
					links={[
						...(config.imprintUrl ? [{ label: "Imprint", href: config.imprintUrl }] : []),
						{ label: "Privacy", href: "/privacy.html" },
						{ label: "Data handling", href: `${GITHUB_URL}/blob/main/DATA.md` },
						{ label: "Security", href: `${GITHUB_URL}/blob/main/SECURITY.md` },
						{ label: "Contact", href: `mailto:${CONTACT_EMAIL}` },
					]}
				/>
				<FooterCol
					title="Built by Ahmed"
					links={[
						{ label: "@lanterno on GitHub", href: "https://github.com/lanterno" },
						{ label: "Email", href: `mailto:${CONTACT_EMAIL}` },
					]}
				/>
			</div>
			<div className="homepage-footer-bottom">
				<div className="homepage-footer-mark">
					<Clock className="w-3 h-3 text-accent-ink" aria-hidden />
					<span className="font-heading">{APP_NAME}</span>
					<span className="homepage-footer-sha font-mono">
						<span className="sr-only">Deployed commit SHA </span>
						build · {DEPLOY_SHA}
					</span>
				</div>
			</div>
		</footer>
	);
}

function FooterCol({ title, links }: { title: string; links: { label: string; href: string }[] }) {
	return (
		<div className="homepage-footer-col">
			<p className="homepage-footer-col-title font-mono">{title}</p>
			<ul>
				{links.map((l) => (
					<li key={l.label}>
						<a
							href={l.href}
							target={
								l.href.startsWith("http") || l.href.startsWith("mailto:") ? "_blank" : undefined
							}
							rel="noreferrer"
						>
							{l.label}
						</a>
					</li>
				))}
			</ul>
		</div>
	);
}

// ───────────────────── homepage root ─────────────────────

export default function HomePage() {
	useEffect(() => {
		loadLandingAnalytics();
	}, []);

	return (
		// No background on the root: the sky sits at z-index -1 and a painted
		// ancestor would cover it (see the `.sky` note in global.css).
		<div className="homepage-root">
			<SkyBackdrop />
			<Nav />
			<Hero />
			<Start />
			<Balance />
			<Clients />
			<Assistant />
			<Employer />
			<RunYourOwn />
			<PricingSection />
			<WhoMakesIt />
			<Developers />
			<FinalCta />
			<FooterNew />
		</div>
	);
}
