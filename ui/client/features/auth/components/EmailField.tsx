import { type SyntheticEvent, useId, useState } from "react";
import { describeError } from "@/shared/api";
import { Button } from "@/shared/ui";
import { startEmailSignIn } from "../api/authApi";
import { type CodeWaiting, waitingFor } from "../lib/codeWaiting";
import { FIELD, LABEL } from "./styles";

/** The address to sign in with, and the code it asks for. */
export function EmailField({
	disabled,
	note,
	onBusy,
	onCode,
	onFailed,
}: {
	/** While another way in is being tried. */
	disabled: boolean;
	note?: string;
	onBusy: (busy: boolean) => void;
	onCode: (waiting: CodeWaiting) => void;
	/** Why no code was sent, and null as one is asked for. */
	onFailed: (why: string | null) => void;
}) {
	const id = useId();
	const [address, setAddress] = useState("");
	const [sending, setSending] = useState(false);

	const submit = async (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		if (disabled || sending) return;
		const to = address.trim();
		setSending(true);
		onBusy(true);
		onFailed(null);
		try {
			const sent = await startEmailSignIn(to);
			onCode(waitingFor(to, sent));
		} catch (err) {
			onFailed(describeError(err, "Couldn't send a code. Try again."));
		} finally {
			setSending(false);
			onBusy(false);
		}
	};

	return (
		<form onSubmit={(e) => void submit(e)} className="space-y-2">
			<div>
				<label htmlFor={id} className={LABEL}>
					Email
				</label>
				<input
					id={id}
					type="email"
					autoComplete="email"
					required
					value={address}
					onChange={(e) => setAddress(e.target.value)}
					placeholder="you@example.com"
					className={FIELD}
				/>
			</div>
			<Button
				type="submit"
				variant="outline"
				className="w-full"
				size="lg"
				disabled={disabled || sending || !address.trim()}
			>
				{sending ? "One moment..." : "Email me a code"}
			</Button>
			{note && <p className="pt-1 text-center text-[12.5px] text-muted-foreground">{note}</p>}
		</form>
	);
}
