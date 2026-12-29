/**
 * What stands around the home page and the pages beside it: the sky, the bar and the footer.
 */
import { Clock } from "lucide-react";
import type { ReactNode } from "react";
import { APP_NAME, CONTACT_EMAIL, config } from "@/shared/config";
import { BrandMark, SkyBackdrop } from "@/shared/ui";
import "./HomePage.css";
import { FREELANCE, HOBBIES, OVERTIME, TEAMS } from "./addresses";
import { GITHUB_URL } from "./parts";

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

// Vite injects this at build time when VITE_GIT_SHA is set (CI / Cloud Build).
// Falls back to "dev" locally so the footer never reads as fake metric.
const DEPLOY_SHA = (import.meta.env.VITE_GIT_SHA as string | undefined)?.slice(0, 7) ?? "dev";

function Nav({ home }: { home: string }) {
	return (
		<nav className="homepage-nav">
			<div className="homepage-nav-inner">
				<a href={home || "#top"} className="homepage-wordmark">
					<BrandMark className="w-6 h-6 shrink-0" />
					<span>{APP_NAME}</span>
				</a>
				<div className="homepage-nav-links">
					<a href={`${home}#pricing`} className="homepage-nav-link">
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

function Footer({ home }: { home: string }) {
	return (
		<footer className="homepage-footer">
			<div className="homepage-footer-cols">
				<FooterCol
					title="Product"
					links={[
						{ label: "Sign in", href: "/sign-in" },
						{ label: "Pricing", href: `${home}#pricing` },
						// The pages only lifepete.com has, as the documentation is.
						...(config.docsUrl
							? [
									{ label: "Hobbies and studying", href: HOBBIES },
									{ label: "Overtime and days off", href: OVERTIME },
									{ label: "Work for clients", href: FREELANCE },
									{ label: "Teams", href: TEAMS },
								]
							: []),
						{ label: "Run it yourself", href: `${home}#own` },
						{ label: "Terminal and editor", href: `${home}#developers` },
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

type FrameProps = {
	/** Whether this is the home page, whose sections the links in the bar and the footer are to. */
	isHome?: boolean;
	children: ReactNode;
};

export function Frame({ isHome = false, children }: FrameProps) {
	const home = isHome ? "" : "/";
	return (
		// No background on the root: the sky sits at z-index -1 and a painted
		// ancestor would cover it (see the `.sky` note in global.css).
		<div className="homepage-root">
			<SkyBackdrop />
			<Nav home={home} />
			<main>{children}</main>
			<Footer home={home} />
		</div>
	);
}
