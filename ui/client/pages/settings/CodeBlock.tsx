import { useState } from "react";
import { cn } from "@/shared/lib";

/** A copyable snippet, on one line unless it is `prose`, which wraps. */
export function CodeBlock({
	label,
	code,
	prose = false,
}: {
	label: string;
	code: string;
	prose?: boolean;
}) {
	const [copied, setCopied] = useState(false);
	const handleCopy = () => {
		navigator.clipboard.writeText(code);
		setCopied(true);
		setTimeout(() => setCopied(false), 1500);
	};
	return (
		<div>
			<p className="text-[11px] font-medium text-muted-foreground mb-1">{label}</p>
			<button
				type="button"
				onClick={handleCopy}
				className={cn(
					"w-full text-left text-[11.5px] font-code text-foreground bg-secondary rounded-xl px-3 py-2 overflow-x-auto cursor-pointer hover:bg-sidebar-accent transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
					prose ? "whitespace-pre-line leading-relaxed" : "whitespace-nowrap",
				)}
				title="Click to copy"
			>
				{code}
				{copied && (
					<span className="ml-2 font-body font-bold text-foreground text-[10.5px]">copied!</span>
				)}
			</button>
		</div>
	);
}
