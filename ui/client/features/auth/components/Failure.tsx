/** What went wrong, beside what was tried (`useAttempt`). */
export function Failure({ why }: { why: string | null }) {
	if (!why) return null;
	return (
		<p role="alert" className="text-[12.5px] font-medium text-destructive-ink">
			{why}
		</p>
	);
}
