/** Why a step on the way in did not work. */
export function Alert({ why }: { why: string | null }) {
	if (!why) return null;
	return (
		<div
			role="alert"
			className="px-4 py-3 rounded-[1.125rem] bg-destructive/10 text-destructive-ink text-sm font-medium"
		>
			{why}
		</div>
	);
}
