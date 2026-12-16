import { type SyntheticEvent, useState } from "react";
import { useNow } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { CodeField } from "./CodeField";
import { LINKISH_QUIET } from "./styles";

interface CodeEntryProps {
	/** Where the code went. */
	sentTo: string;
	/** From when another may be asked for, in ms. */
	resendAt: number;
	busy: boolean;
	onCode: (code: string) => void;
	onResend: () => void;
	/** What the last button does instead, and says. */
	onLeave: () => void;
	leaveLabel: string;
}

/** The code sent to an address, typed in or pasted as it was written. */
export function CodeEntry({
	sentTo,
	resendAt,
	busy,
	onCode,
	onResend,
	onLeave,
	leaveLabel,
}: CodeEntryProps) {
	const [code, setCode] = useState("");
	const now = useNow(1000);
	const wait = Math.ceil((resendAt - now) / 1000);

	const submit = (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		onCode(code);
	};

	return (
		<form onSubmit={submit} className="space-y-4">
			<p className="text-sm text-muted-foreground text-center">
				We sent a code to <span className="text-foreground font-medium break-words">{sentTo}</span>.
				It can take a minute, and may land in spam.
			</p>
			<CodeField label="Code" value={code} onChange={setCode} />
			<Button type="submit" className="w-full" size="lg" disabled={busy || !code.trim()}>
				{busy ? "One moment..." : "Confirm"}
			</Button>
			<div className="flex flex-wrap justify-center gap-x-5 gap-y-2">
				<button
					type="button"
					className={LINKISH_QUIET}
					onClick={onResend}
					disabled={busy || wait > 0}
				>
					{wait > 0 ? `Send another in ${wait} s` : "Send another"}
				</button>
				<button type="button" className={LINKISH_QUIET} onClick={onLeave} disabled={busy}>
					{leaveLabel}
				</button>
			</div>
		</form>
	);
}
