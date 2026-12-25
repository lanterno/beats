/** A button that puts text on the clipboard and says whether it did. */

import { type ReactNode, useState } from "react";
import { buttonClass } from "@/shared/ui";

export function CopyButton({
	text,
	children,
	kind = "secondary",
	done = "Copied",
}: {
	text: string | (() => string);
	children: ReactNode;
	kind?: "primary" | "secondary";
	/** What it says once copied. */
	done?: string;
}) {
	const [said, setSaid] = useState<string | null>(null);
	const copy = async () => {
		try {
			await navigator.clipboard.writeText(typeof text === "string" ? text : text());
			setSaid(done);
		} catch {
			setSaid("This browser did not let it be copied.");
		}
	};
	return (
		<span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1">
			<button type="button" onClick={copy} className={buttonClass(kind)}>
				{children}
			</button>
			<span role="status" className="text-[13px]">
				{said}
			</span>
		</span>
	);
}
