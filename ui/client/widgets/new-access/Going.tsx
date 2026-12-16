import { DoorClosed } from "lucide-react";
import { Link } from "react-router";
import { useWayInActs } from "@/features/auth";
import { formatDate } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { FLOATING } from "./styles";
import type { GoingWay } from "./useGoing";

/**
 * Says that a way into the account is to be removed, and until when it can be
 * kept (docs/account-controls.md § The ways into an account). Somebody who added
 * one of their own may have asked for it.
 */
export function Going({ going, hide }: { going: GoingWay[]; hide: () => void }) {
	const { keep, acting, actsDialog } = useWayInActs();
	return (
		<>
			<Panel role="region" aria-labelledby="going" padding="px-5 py-4" className={FLOATING}>
				<p id="going" className="flex items-center gap-2 font-heading font-extrabold">
					<DoorClosed className="w-4 h-4 text-muted-foreground" aria-hidden />
					{going.length > 1
						? `${going.length} ways into your account are to be removed`
						: "A way into your account is to be removed"}
				</p>
				<ul className="max-h-32 space-y-1.5 overflow-y-auto">
					{going.map((way) => (
						<li key={`${way.kind} ${way.id}`} className="flex items-center gap-3">
							<span className="min-w-0 flex-1 break-words">
								{way.kind === "passkey" ? "Passkey" : `${way.provider_name ?? way.id} sign-in`}{" "}
								<bdi className="inline-block max-w-full truncate align-bottom font-bold">
									{way.name ?? "with no name"}
								</bdi>{" "}
								{way.signs_in ? "signs you in until" : "goes on"} {formatDate(way.goes_at)}.
							</span>
							<Button
								variant="secondary"
								size="sm"
								onClick={() => keep(way)}
								aria-disabled={acting !== null}
								className="aria-disabled:opacity-50"
							>
								Keep it
							</Button>
						</li>
					))}
				</ul>
				<p className="text-[12.5px] text-muted-foreground">
					If you didn't ask for this, keep it. Then remove whatever you didn't add yourself, and
					sign out everywhere.
				</p>
				<div className="flex flex-wrap items-center gap-2">
					<Button variant="secondary" size="sm" onClick={hide}>
						Hide for now
					</Button>
					<Button variant="link" size="sm" asChild>
						<Link to="/settings?tab=security">Security settings</Link>
					</Button>
				</div>
			</Panel>
			{actsDialog}
		</>
	);
}
