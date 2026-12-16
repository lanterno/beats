import { type SyntheticEvent, useState } from "react";
import { useNow } from "@/shared/lib";
import { Button } from "@/shared/ui";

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

const QUIET =
	"font-bold text-muted-foreground hover:text-foreground transition-colors rounded-full disabled:hover:text-muted-foreground focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";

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
			<div>
				<label
					htmlFor="auth-code"
					className="block font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground mb-[5px]"
				>
					Code
				</label>
				<input
					id="auth-code"
					type="text"
					inputMode="numeric"
					autoComplete="one-time-code"
					required
					value={code}
					onChange={(e) => setCode(e.target.value)}
					className="w-full rounded-xl bg-secondary py-2.5 px-3 font-mono text-xl text-center tracking-[0.2em] text-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent"
					autoFocus
				/>
			</div>
			<Button type="submit" className="w-full" size="lg" disabled={busy || !code.trim()}>
				{busy ? "One moment..." : "Confirm"}
			</Button>
			<div className="flex flex-wrap justify-center gap-x-5 gap-y-2 text-[12.5px]">
				<button type="button" className={QUIET} onClick={onResend} disabled={busy || wait > 0}>
					{wait > 0 ? `Send another in ${wait} s` : "Send another"}
				</button>
				<button type="button" className={QUIET} onClick={onLeave} disabled={busy}>
					{leaveLabel}
				</button>
			</div>
		</form>
	);
}
