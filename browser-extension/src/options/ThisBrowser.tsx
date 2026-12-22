import { useState } from "react";
import { ask } from "../lib/browser.ts";
import { dayOf } from "../lib/time.ts";
import { type LocalData, toCsv } from "../tracker/local.ts";

function download(name: string, text: string): void {
	const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
	const link = Object.assign(document.createElement("a"), { href: url, download: name });
	link.click();
	setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** What is kept here and nowhere else. */
export function ThisBrowser({ local, connected }: { local: LocalData; connected: boolean }) {
	const [asking, setAsking] = useState(false);
	const count = local.sessions.length;
	const empty = count === 0 && local.projects.length === 0;
	return (
		<section className="panel">
			<h2>In this browser</h2>
			<p>
				{count} {count === 1 ? "session is" : "sessions are"} kept here and nowhere else. Removing
				the extension deletes them.
			</p>
			{asking ? (
				<>
					<p>Delete every project and session kept in this browser? There is no way back.</p>
					<div className="buttons">
						<button
							type="button"
							className="btn danger"
							onClick={async () => {
								await ask({ type: "erase" });
								setAsking(false);
							}}
						>
							Delete everything
						</button>
						<button type="button" className="btn" onClick={() => setAsking(false)}>
							Keep it
						</button>
					</div>
				</>
			) : (
				<div className="buttons">
					<button
						type="button"
						className="btn"
						disabled={count === 0}
						onClick={() => download(`sessions-${dayOf(Date.now())}.csv`, toCsv(local))}
					>
						Download as CSV
					</button>
					{!connected && (
						<button type="button" className="btn" disabled={empty} onClick={() => setAsking(true)}>
							Delete…
						</button>
					)}
				</div>
			)}
		</section>
	);
}
