import { type SyntheticEvent, useId, useState } from "react";
import { describeError } from "@/shared/api";
import { Button } from "@/shared/ui";
import { startEmailSignIn } from "../api/authApi";
import { type CodeWaiting, waitingFor } from "../lib/codeWaiting";
import { FIELD } from "./styles";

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
		if (!to) return;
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
		<form onSubmit={(e) => void submit(e)}>
			{/* Read out, not shown: the field's example and its button say what it is, and a
			    label here would be a second small heading after the "or" above it. */}
			<label htmlFor={id} className="sr-only">
				Email
			</label>
			{/* The address and its button on one line where there is room, so the button
			    reads as the address's and not as a second field under it. Never out of use
			    for an empty field, where it looked like one: the field asks for the address. */}
			<div className="flex flex-col gap-2 sm:flex-row">
				<input
					id={id}
					type="email"
					autoComplete="email"
					required
					value={address}
					onChange={(e) => setAddress(e.target.value)}
					placeholder="you@example.com"
					className={`${FIELD} min-w-0 sm:flex-1`}
				/>
				<Button
					type="submit"
					variant="outline"
					// As wide while it sends as before, so the field does not jump.
					className="w-full sm:w-auto sm:min-w-[9.5rem] sm:px-5"
					size="lg"
					disabled={disabled || sending}
				>
					{sending ? "One moment..." : "Email me a code"}
				</Button>
			</div>
			{note && <p className="pt-3 text-center text-[12.5px] text-muted-foreground">{note}</p>}
		</form>
	);
}
