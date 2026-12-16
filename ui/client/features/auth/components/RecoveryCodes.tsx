import { useState } from "react";
import { toast } from "sonner";
import { APP_NAME } from "@/shared/config";
import { takeFocus } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { LEAD } from "./styles";

/** The recovery codes, this once. */
export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
	const [copied, setCopied] = useState(false);

	const copy = async () => {
		try {
			await navigator.clipboard.writeText(codes.join("\n"));
			setCopied(true);
			setTimeout(() => setCopied(false), 2000);
		} catch {
			// Refused: no permission, or an insecure origin.
			toast.error("Couldn't copy. Select the codes and copy them by hand.");
		}
	};
	const save = () => {
		const text = `${APP_NAME} recovery codes. Each works once.\n\n${codes.join("\n")}\n`;
		const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
		const a = document.createElement("a");
		a.href = url;
		a.download = "recovery-codes.txt";
		a.click();
		URL.revokeObjectURL(url);
	};

	return (
		<div className="space-y-3">
			<p
				ref={takeFocus}
				tabIndex={-1}
				className="outline-hidden text-[12.5px] font-bold text-foreground"
			>
				Your authenticator app is on. Keep these recovery codes somewhere safe now: they are not
				shown again.
			</p>
			<p className={LEAD}>
				Each works once, in place of a code from the app, for when you don't have your phone.
			</p>
			<ul
				aria-label="Recovery codes"
				className="grid gap-x-6 gap-y-1.5 rounded-xl bg-secondary px-4 py-3 font-code text-[13px] text-foreground sm:grid-cols-2"
			>
				{codes.map((code) => (
					<li key={code}>{code}</li>
				))}
			</ul>
			<div className="flex flex-wrap gap-2">
				<Button variant="secondary" size="sm" onClick={() => void copy()}>
					{copied ? "Copied" : "Copy"}
				</Button>
				<Button variant="secondary" size="sm" onClick={save}>
					Save as a file
				</Button>
				<Button size="sm" onClick={onDone}>
					I've saved them
				</Button>
			</div>
		</div>
	);
}
