import type { WayIn } from "@/features/auth";
import { formatDate } from "@/shared/lib";
import { LINKISH } from "./styles";

/** One that is to go already can only be hurried. */
export const canBeRemoved = (way: WayIn) =>
	!way.only && (way.goes_at === null || way.goes_now_with.length > 0);

/** Under a way in whose removal waits: the day it goes, and the way to keep it. */
export function GoesOn({
	way,
	onKeep,
	busy,
	what = "Goes on",
}: {
	way: WayIn;
	onKeep: () => void;
	busy: boolean;
	what?: string;
}) {
	if (!way.goes_at) return null;
	return (
		<span className="flex items-center gap-2 text-[11.5px] font-bold text-destructive-ink">
			{what} {formatDate(way.goes_at)}
			<button type="button" onClick={onKeep} aria-disabled={busy} className={LINKISH}>
				Keep it
			</button>
		</span>
	);
}
