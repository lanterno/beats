import { useState } from "react";
import { API_ORIGINS, WEB_URL } from "../config.ts";
import { ask } from "../lib/browser.ts";
import type { Connection } from "../messages.ts";

export function Connected({ connection }: { connection: Connection }) {
	const [asking, setAsking] = useState(false);
	const disconnect = async () => {
		await ask({ type: "disconnect" });
		await chrome.permissions.remove({ origins: API_ORIGINS });
	};
	return (
		<section className="panel" data-device={connection.deviceId}>
			<h2>Connected</h2>
			<p>
				The timer runs in your account at{" "}
				<a href={WEB_URL} target="_blank" rel="noreferrer">
					{new URL(WEB_URL).host}
				</a>
				, the same on every device.
			</p>
			{asking ? (
				<>
					<p>
						This browser will forget your account and keep time on its own again. Nothing in the
						account changes. To take the browser off its list of devices, use Settings there.
					</p>
					<div className="buttons">
						<button type="button" className="btn danger" onClick={disconnect}>
							Disconnect
						</button>
						<button type="button" className="btn" onClick={() => setAsking(false)}>
							Stay connected
						</button>
					</div>
				</>
			) : (
				<div className="buttons">
					<button type="button" className="btn" onClick={() => setAsking(true)}>
						Disconnect…
					</button>
				</div>
			)}
		</section>
	);
}
