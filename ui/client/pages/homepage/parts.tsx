/**
 * What the home page is made of, and the pages beside it (`besidePages.ts`).
 */
import { ArrowRight, KeyRound, Scale, Send } from "lucide-react";
import type { ReactNode } from "react";
import { CONTACT_EMAIL } from "@/shared/config";
import { Button } from "@/shared/ui";
// Made-up people in the real app, photographed by `scripts/home-pictures.mjs`.
import balancePicture from "./pictures/balance.webp";
import balancePhone from "./pictures/balance-phone.webp";
import clientsPicture from "./pictures/clients.webp";
import clientsPhone from "./pictures/clients-phone.webp";
import employerPicture from "./pictures/employer.webp";
import employerPhone from "./pictures/employer-phone.webp";
import eveningPicture from "./pictures/evening.webp";
import eveningPhone from "./pictures/evening-phone.webp";
import startPicture from "./pictures/start.webp";
import startPhone from "./pictures/start-phone.webp";
import weekPicture from "./pictures/week.webp";
import weekPhone from "./pictures/week-phone.webp";

export const GITHUB_URL = "https://github.com/lanterno/beats";

// ───────────────────────── small things ──────────────────────────

/**
 * To making an account. The links to `/sign-in` load the page, as a router's would
 * not: the analytics script may run on the home page alone (shared/lib/landingAnalytics.ts).
 */
export function GetStarted() {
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

export function Picture({
	wide,
	phone,
	size,
	phoneSize,
	alt,
	caption,
	first = false,
}: PictureProps) {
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

export function SectionHead({ eyebrow, title }: { eyebrow?: string; title: string }) {
	return (
		<div className="homepage-section-head">
			{eyebrow && <p className="homepage-section-eyebrow">{eyebrow}</p>}
			<h2 className="homepage-section-title">{title}</h2>
		</div>
	);
}

export function Card({ title, children }: { title: string; children: ReactNode }) {
	return (
		<div className="homepage-card">
			<h3 className="homepage-card-title">{title}</h3>
			{children}
		</div>
	);
}

/** To where it is written down: a page of the site's own opens in this tab, any other beside it. */
export function DocLink({ href, children }: { href: string; children: string }) {
	const away = href.startsWith("http");
	return (
		<a
			href={href}
			target={away ? "_blank" : undefined}
			rel={away ? "noreferrer" : undefined}
			className="homepage-link"
		>
			{children}
			<ArrowRight className="w-3.5 h-3.5" aria-hidden />
		</a>
	);
}

/**
 * The address to write to, shown as it is. Cloudflare, in front of lifepete.com, hides every
 * address it finds in a page and adds a script that shows it again. Between these two comments
 * it leaves one alone, as on the documentation's pages (scripts/site_page.py), so a firm that
 * reads the price can copy the address, with scripts or without. JSX has no way to write a
 * comment, hence the markup as a string; it is made of constants alone.
 */
export function WriteTo() {
	return (
		<span
			// biome-ignore lint/security/noDangerouslySetInnerHtml: constants of ours, and the only way to write a comment
			dangerouslySetInnerHTML={{
				__html: `<!--email_off--><a class="homepage-address" href="mailto:${CONTACT_EMAIL}">${CONTACT_EMAIL}</a><!--/email_off-->`,
			}}
		/>
	);
}

// ───────────────────────── the first screen ──────────────────────────

type HeroProps = {
	title: string;
	/** What the page offers beside "Get started". */
	second: { href: string; label: string };
	/** What it costs whoever the page is for. */
	price?: string;
	picture: ReactNode;
	children: ReactNode;
};

export function Hero({
	title,
	second,
	price = "Free for one person",
	picture,
	children,
}: HeroProps) {
	return (
		<section id="top" className="homepage-hero">
			<div className="homepage-hero-inner">
				<div className="homepage-hero-text">
					<h1 className="homepage-hero-title">{title}</h1>
					<p className="homepage-hero-subtitle">{children}</p>
					<div className="homepage-hero-cta">
						<GetStarted />
						<a href={second.href} className="homepage-cta-secondary">
							<span>{second.label}</span>
						</a>
					</div>
					<ul className="homepage-hero-trust" aria-label="In short">
						<li>
							<Send className="w-3 h-3" aria-hidden />
							{price}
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
				{picture}
			</div>
		</section>
	);
}

// ───────────────────────── the end ──────────────────────────

export function FinalCta({ title, children }: { title: string; children: ReactNode }) {
	return (
		<section className="homepage-final-cta">
			<h2 className="homepage-section-title">{title}</h2>
			<p className="homepage-final-sub">{children}</p>
			<div className="homepage-final-actions">
				<GetStarted />
			</div>
		</section>
	);
}

// ───────────────────────── the pictures more than one page shows ──────────────────────────

type Shown = {
	first?: boolean;
	/** In place of the usual one. */
	caption?: string;
};

export function WeekPicture({
	first,
	caption = "One person's week: a job, a course, a guitar and a podcast. The person is made up; the page is the app's.",
}: Shown) {
	return (
		<Picture
			first={first}
			wide={weekPicture}
			phone={weekPhone}
			size={[1072, 768]}
			phoneSize={[732, 996]}
			alt="One person's week in the app, a row for each day: an office job from Monday to Thursday, a guitar, a Spanish course and a podcast, each with its hours, and 43 hours 12 minutes for the week."
			caption={caption}
		/>
	);
}

export function StartPicture() {
	return (
		<Picture
			wide={startPicture}
			phone={startPhone}
			size={[1104, 810]}
			phoneSize={[764, 944]}
			alt="The question What are you working on? with Guitar written under it, three kinds to pick from, Day job, Freelance and Side project, with Side project picked, and the button Start the clock."
			caption="The first page of a new account."
		/>
	);
}

export function BalancePicture({ first }: Shown) {
	return (
		<Picture
			first={first}
			wide={balancePicture}
			phone={balancePhone}
			size={[1392, 562]}
			phoneSize={[764, 952]}
			alt="A day job at 80 percent: 8.3 hours over, made of the hours worked since October less the hours expected, beside this week's 26.9 hours expected, with Christmas Day already taken off."
			caption="An 80 % job in Zürich, in Christmas week. The person is made up; the page is the app's."
		/>
	);
}

export function EveningPicture({ first }: Shown) {
	return (
		<Picture
			first={first}
			wide={eveningPicture}
			phone={eveningPhone}
			size={[2000, 1171]}
			phoneSize={[780, 1400]}
			alt="A guitar's page under a dark evening sky: the timer running for 25 minutes, 3.1 hours a week on average and a goal of 3 hours met in 3 of the last 4 weeks."
			caption="A guitar with a goal of three hours a week. The person is made up; the page is the app's."
		/>
	);
}

export function ClientsPicture({
	first,
	caption = "One client's month, from two projects.",
}: Shown) {
	return (
		<Picture
			first={first}
			wide={clientsPicture}
			phone={clientsPhone}
			size={[1392, 702]}
			phoneSize={[764, 855]}
			alt="A client called Studio Kite in November: 21.75 billable hours at 95 euros, 2,066.25 euros, with a line for the newsletter and one for the website, and buttons to share a report and to save the month as CSV."
			caption={caption}
		/>
	);
}

export function EmployerPicture({
	caption = "Every member can open this page. It is the employer's own view, narrowed to them.",
}: Shown) {
	return (
		<Picture
			wide={employerPicture}
			phone={employerPhone}
			size={[1392, 940]}
			phoneSize={[764, 940]}
			alt="The page an employee opens to see what the employer sees: the project, the month's 153.13 hours, a balance of 10.5 hours ahead, and each session's start, end and length."
			caption={caption}
		/>
	);
}
