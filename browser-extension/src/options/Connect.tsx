import { type FormEvent, useState } from "react";
import { APP_NAME } from "../brand.ts";
import { API_ORIGINS, TARGET, WEB_URL } from "../config.ts";
import { ask, browserName } from "../lib/browser.ts";
import { ApiError, createApi } from "../tracker/api.ts";

/**
 * Ask the browser to let this page reach the API, and in Firefox to let the
 * data go. Both only here, at the press of Connect: nobody who just wants the
 * timer is asked for anything.
 */
function requestAccess(): Promise<boolean> {
	const wanted = {
		origins: API_ORIGINS,
		...(TARGET === "firefox"
			? { data_collection: ["authenticationInfo", "personallyIdentifyingInfo"] }
			: {}),
	};
	return chrome.permissions.request(wanted);
}

/** A code as the API made it: six characters, capitals. */
const tidy = (code: string) => code.replace(/[\s-]/g, "").toUpperCase();

async function connect(code: string): Promise<string | null> {
	try {
		const made = await createApi(null).pair(code, await browserName());
		const answer = await ask({ type: "connect", ...made });
		return answer.ok ? null : answer.error;
	} catch (error) {
		if (error instanceof ApiError && error.status === 404) {
			return "That code is wrong or has run out. A code lasts five minutes and works once.";
		}
		return error instanceof Error ? error.message : "Something went wrong.";
	}
}

export function Connect({ running }: { running: boolean }) {
	const [code, setCode] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	const submit = async (event: FormEvent) => {
		event.preventDefault();
		setError(null);
		// First, before anything is awaited: the browser only asks while it can
		// still see the click.
		const asked = requestAccess();
		setBusy(true);
		const granted = await asked;
		setError(
			granted
				? await connect(tidy(code))
				: `Without that permission this browser can't reach your account. The timer works as before.`,
		);
		setBusy(false);
	};

	return (
		<section className="panel">
			<h2>Connect an account</h2>
			<p>
				You don't need one: the timer works without it, and your time stays in this browser. With a
				free {APP_NAME} account the same timer is on the web and every device you pair, and your
				time is kept if this browser goes.
			</p>
			<ol className="steps">
				<li>
					<p>Sign in, or make an account, and press “Pair new device”.</p>
					<a
						className="btn"
						href={`${WEB_URL}/settings?tab=daemon`}
						target="_blank"
						rel="noreferrer"
					>
						Get a code
					</a>
				</li>
				<li>
					<p>Type the code here.</p>
					{running ? (
						<p>
							A timer is running in this browser. Stop it first.{" "}
							<button type="button" className="btn" onClick={() => ask({ type: "stop" })}>
								Stop it
							</button>
						</p>
					) : (
						<form className="code" onSubmit={submit}>
							<input
								className="field figures"
								aria-label="Pairing code"
								placeholder="ABC234"
								autoComplete="off"
								spellCheck={false}
								value={code}
								onChange={(e) => setCode(e.target.value)}
							/>
							<button
								type="submit"
								className="btn primary"
								disabled={busy || tidy(code).length !== 6}
							>
								{busy ? "Connecting…" : "Connect"}
							</button>
						</form>
					)}
				</li>
			</ol>
			{error && (
				<p className="error" role="alert">
					{error}
				</p>
			)}
			<p className="soft">
				From then on your projects and sessions are sent to your account at {new URL(WEB_URL).host},
				and nothing else is. What you have tracked so far stays here until you say otherwise.
			</p>
		</section>
	);
}
