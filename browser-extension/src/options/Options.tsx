import { useEffect, useState } from "react";
import { APP_NAME } from "../brand.ts";
import { WEB_URL } from "../config.ts";
import { useStored } from "../lib/browser.ts";
import { EMPTY } from "../tracker/local.ts";
import { BrandMark, Sky } from "../ui/icons.tsx";
import { Carry } from "./Carry.tsx";
import { Connect } from "./Connect.tsx";
import { Connected } from "./Connected.tsx";
import { ThisBrowser } from "./ThisBrowser.tsx";

/**
 * A page in a tab and not part of the popup: a popup closes as soon as somebody
 * goes to fetch their code, or the browser asks them about the permission.
 */
export function Options() {
	const stored = useStored("local", "connection");
	if (!stored) return null;
	const { local = EMPTY, connection } = stored;
	const kept = local.sessions.length > 0;
	return (
		<>
			<Sky />
			<header>
				<BrandMark size={34} />
				<h1>{APP_NAME}</h1>
			</header>
			<main>
				{connection ? (
					<>
						{kept && <Carry local={local} connection={connection} />}
						<Connected connection={connection} />
					</>
				) : (
					<Connect running={local.running !== null} />
				)}
				{(kept || !connection) && <ThisBrowser local={local} connected={!!connection} />}
				<Shortcut />
				<p className="legal">
					<a href={`${WEB_URL}/privacy.html`} target="_blank" rel="noreferrer">
						Privacy
					</a>
				</p>
			</main>
		</>
	);
}

/** The keys, as the browser has them: the person can change or clear them there. */
function Shortcut() {
	const [keys, setKeys] = useState<string>();
	useEffect(() => {
		void chrome.commands
			.getAll()
			.then((all) => setKeys(all.find((c) => c.name === "toggle-timer")?.shortcut));
	}, []);
	if (!keys) return null;
	return (
		<section className="panel">
			<h2>From the keyboard</h2>
			<p>
				<kbd>{keys}</kbd> starts the last project, or stops the timer.
			</p>
		</section>
	);
}
