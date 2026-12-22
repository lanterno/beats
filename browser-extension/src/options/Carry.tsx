import { useEffect, useMemo, useState } from "react";
import { ask } from "../lib/browser.ts";
import { duration } from "../lib/time.ts";
import type { Connection } from "../messages.ts";
import { createApi } from "../tracker/api.ts";
import { carry, carryPlan, type Refused } from "../tracker/carry.ts";
import type { LocalData } from "../tracker/local.ts";
import type { Project } from "../tracker/types.ts";

const said = (error: unknown) => (error instanceof Error ? error.message : "Something went wrong.");
const sessions = (n: number) => `${n} ${n === 1 ? "session" : "sessions"}`;

/** The time tracked before the account was connected, and bringing it in. */
export function Carry({ local, connection }: { local: LocalData; connection: Connection }) {
	const api = useMemo(() => createApi(connection.token), [connection.token]);
	const [account, setAccount] = useState<Project[]>();
	const [progress, setProgress] = useState<{ done: number; of: number } | null>(null);
	const [refused, setRefused] = useState<Refused[]>([]);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		api.projects().then(setAccount, (e) => setError(said(e)));
	}, [api]);

	const rows = account ? carryPlan(local, account) : [];

	const bring = async () => {
		setError(null);
		setRefused([]);
		setProgress({ done: 0, of: local.sessions.length });
		try {
			setRefused(
				await carry(rows, api, {
					async onProject(id, accountId) {
						await ask({ type: "carried-project", id, accountId });
					},
					async onSession(id) {
						await ask({ type: "carried-session", id });
						setProgress((p) => p && { ...p, done: p.done + 1 });
					},
					sleep: (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
				}),
			);
		} catch (e) {
			setError(`${said(e)} What is left is still here: try again.`);
		}
		// What it made is among the account's projects now, for a second try.
		await api.projects().then(setAccount, () => {});
		await ask({ type: "refresh" });
		setProgress(null);
	};

	return (
		<section className="panel">
			<h2>Bring in what you tracked here</h2>
			<p>
				This browser holds {sessions(local.sessions.length)} from before you connected. All of it
				can go into your account, or stay: it is here again if you disconnect.
			</p>
			{account && (
				<ul className="carry">
					{rows.map((row) => (
						<li key={row.id}>
							<span className="dot" style={{ background: row.color }} />
							<span className="truncate grow">{row.name}</span>
							<span className="soft">
								{row.sessions.length > 0 &&
									`${sessions(row.sessions.length)}, ${duration(row.minutes)}, `}
								{row.joins ? `into your ${row.joins.name}` : "as a new project"}
							</span>
						</li>
					))}
				</ul>
			)}
			{refused.length > 0 && (
				<p className="error" role="alert">
					{sessions(refused.length)} stayed here. The first was refused with: {refused[0]?.reason}
				</p>
			)}
			{error && (
				<p className="error" role="alert">
					{error}
				</p>
			)}
			<div className="buttons">
				<button
					type="button"
					className="btn primary"
					disabled={!account || progress !== null}
					onClick={bring}
				>
					{progress ? `Bringing in ${progress.done} of ${progress.of}…` : "Bring it in"}
				</button>
			</div>
		</section>
	);
}
