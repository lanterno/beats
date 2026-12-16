import { useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { type SyntheticEvent, useState } from "react";
import { ApiError, describeError } from "@/shared/api";
import { Button, CodeBlock } from "@/shared/ui";
import { type AppSetup, turnOnApp } from "../api/authApi";
import { waysInChanged } from "../api/queries";
import { rememberOwnApp } from "../lib/told";
import { CodeField } from "./CodeField";
import { Failure } from "./Failure";
import { LEAD, LINKISH } from "./styles";
import { useAttempt } from "./useAttempt";

/** After which there is no code to try again with this secret. */
const OVER = ["SETUP_EXPIRED", "SECOND_FACTOR_ON"];

/**
 * The secret an authenticator app takes, and the first code it shows for it, which
 * turns the app on (docs/account-controls.md § The authenticator app).
 */
export function AppSetUp({
	setup,
	onCodes,
	onOver,
	onCancel,
}: {
	/** In the caller's state alone: a reload begins again with another. */
	setup: AppSetup;
	/** It is on. The recovery codes are shown this once (`RecoveryCodes`). */
	onCodes: (codes: string[]) => void;
	/** The secret is good for nothing more, and why. */
	onOver: (why: string) => void;
	onCancel: () => void;
}) {
	const cache = useQueryClient();
	const [code, setCode] = useState("");
	const { busy, error, attempt } = useAttempt();

	const submit = (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		void attempt(async () => {
			try {
				onCodes(await turnOnApp(setup.setup, code));
			} catch (err) {
				if (!(err instanceof ApiError && OVER.includes(err.code ?? ""))) throw err;
				onOver(describeError(err, "That did not work. Try again."));
				await waysInChanged(cache);
				return;
			}
			// Before the account is read again, which the notice of a new one reads too.
			await rememberOwnApp();
			await waysInChanged(cache);
		});
	};

	return (
		// Beside each other where the panel has room for both, whatever the window has.
		<div className="@container">
			<div className="flex flex-col gap-5 @md:flex-row">
				{/* Dark on white in both hours: not every app reads an inverted code. */}
				<div className="shrink-0 self-start rounded-2xl bg-white p-1">
					<QRCodeSVG
						value={setup.uri}
						size={168}
						level="M"
						marginSize={4}
						bgColor="#ffffff"
						fgColor="#000000"
						title="QR code for your authenticator app"
					/>
				</div>
				<div className="min-w-0 flex-1 space-y-3">
					<p className={LEAD}>
						Scan this with the app, or{" "}
						<a href={setup.uri} className={LINKISH}>
							open it in the app
						</a>{" "}
						if it is on this device.
					</p>
					<CodeBlock
						label="Or give the app this key"
						code={setup.secret.replace(/(.{4})(?=.)/g, "$1 ")}
					/>
					<form onSubmit={submit} className="space-y-3">
						<CodeField label="Code the app shows" value={code} onChange={setCode} />
						<Failure why={error} />
						<p className={LEAD}>
							Turning it on signs you out everywhere else. Your assistants stay connected.
						</p>
						<div className="flex gap-2">
							<Button type="submit" size="sm" disabled={busy || !code.trim()}>
								{busy ? "One moment..." : "Turn it on"}
							</Button>
							<Button
								type="button"
								variant="secondary"
								size="sm"
								onClick={onCancel}
								disabled={busy}
							>
								Cancel
							</Button>
						</div>
					</form>
				</div>
			</div>
		</div>
	);
}
