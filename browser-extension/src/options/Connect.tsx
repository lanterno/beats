import { useState } from "react";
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

const NOT_CONNECTED = "Nothing was connected. Press Connect to try again.";

/**
 * Have the person say yes in the web app, in a window the browser opens for it and
 * closes on the answer: the code, or null when they said no or closed it. The
 * answer comes back to an address the browser gives to this extension alone.
 */
async function askForCode(): Promise<string | null> {
	const query = new URLSearchParams({ redirect_uri: chrome.identity.getRedirectURL() });
	const answer = await chrome.identity
		.launchWebAuthFlow({ url: `${WEB_URL}/connect-browser?${query}`, interactive: true })
		.catch(() => undefined);
	return answer ? new URLSearchParams(new URL(answer).hash.slice(1)).get("code") : null;
}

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
	const [typed, setTyped] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	const submit = async (codeFrom: () => Promise<string | null>) => {
		setError(null);
		// First, before anything is awaited: the browser only asks while it can
		// still see the click.
		const asked = requestAccess();
		setBusy(true);
		if (await asked) {
			const code = await codeFrom();
			setError(code ? await connect(code) : NOT_CONNECTED);
		} else {
			setError(
				"Without that permission this browser can't reach your account. The timer works as before.",
			);
		}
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
			{running ? (
				<p>
					A timer is running in this browser. Stop it first.{" "}
					<button type="button" className="btn" onClick={() => ask({ type: "stop" })}>
						Stop it
					</button>
				</p>
			) : (
				<>
					<p>
						<button
							type="button"
							className="btn primary"
							disabled={busy}
							onClick={() => submit(askForCode)}
						>
							{busy ? "Connecting…" : "Connect"}
						</button>
					</p>
					<details>
						<summary>Type a code instead</summary>
						<p>
							Make one in{" "}
							<a href={`${WEB_URL}/settings?tab=daemon`} target="_blank" rel="noreferrer">
								{APP_NAME}'s settings
							</a>{" "}
							with “Pair new device”.
						</p>
						<form
							className="code"
							onSubmit={(event) => {
								event.preventDefault();
								void submit(async () => tidy(typed));
							}}
						>
							<input
								className="field figures"
								aria-label="Pairing code"
								placeholder="ABC234"
								autoComplete="off"
								spellCheck={false}
								value={typed}
								onChange={(e) => setTyped(e.target.value)}
							/>
							<button type="submit" className="btn" disabled={busy || tidy(typed).length !== 6}>
								Use the code
							</button>
						</form>
					</details>
				</>
			)}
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
