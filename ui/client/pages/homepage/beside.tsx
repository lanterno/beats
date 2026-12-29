/** What the pages beside the home page have in common, under their own first screen. */
import type { ReactNode } from "react";
import { APP_NAME } from "@/shared/config";
import { DocLink, WeekPicture } from "./parts";

export const PRIVACY_WHO = "/privacy.html#who-can-see-your-data";

/** Copy beside a picture, or above one that is too wide to read there. */
export function Beside({
	id,
	wide = false,
	title,
	picture,
	children,
}: {
	id?: string;
	wide?: boolean;
	title: string;
	picture: ReactNode;
	children: ReactNode;
}) {
	return (
		<section
			id={id}
			className={wide ? "homepage-stop is-wide" : "homepage-stop"}
			aria-label={title}
		>
			<div className="homepage-stop-text">
				<h2 className="homepage-section-title">{title}</h2>
				{children}
			</div>
			{picture}
		</section>
	);
}

export function Body({ children }: { children: ReactNode }) {
	return <p className="homepage-stop-body">{children}</p>;
}

/** The page is about one thing, and the app is not. */
export function SameAccount({ children }: { children: ReactNode }) {
	return (
		<Beside title="The same account for the rest of your week." picture={<WeekPicture />}>
			<Body>{children}</Body>
			<Body>Everybody signs up the same way and gets the same app.</Body>
			<DocLink href="/">{`Everything ${APP_NAME} does`}</DocLink>
		</Beside>
	);
}

/** What it does not do, where somebody can still turn round. */
export function GoodToKnow({ children, after }: { children: ReactNode; after: ReactNode }) {
	return (
		<section className="homepage-section" aria-label="Good to know">
			<div className="homepage-cards is-narrow">
				<div className="homepage-card">
					<h2 className="homepage-card-title">Good to know before you start.</h2>
					<ul className="homepage-list">{children}</ul>
					{after}
				</div>
			</div>
		</section>
	);
}

export function AppsNotYet() {
	return (
		<li>
			The phone and Mac apps are in no store yet. The web app works on a phone and installs from the
			browser.
		</li>
	);
}
