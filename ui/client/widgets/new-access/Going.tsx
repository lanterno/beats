import { DoorClosed } from "lucide-react";
import { Link } from "react-router";
import { useWayInActs } from "@/features/auth";
import { formatDate } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { FLOATING } from "./styles";
import type { GoingWay } from "./useGoing";

/**
 * Says that a way into the account is to be removed, or its authenticator app turned
 * off, and until when it can be kept (docs/account-controls.md § The ways into an
 * account). Somebody who added one of their own may have asked for it, or for the app,
 * somebody with the provider's account alone.
 */
export function Going({
	going,
	appGoesAt,
	hide,
}: {
	going: GoingWay[];
	appGoesAt: string | null;
	hide: () => void;
}) {
	const { keep, keepApp, acting, actsDialog } = useWayInActs();
	return (
		<>
			<Panel role="region" aria-labelledby="going" padding="px-5 py-4" className={FLOATING}>
				<p id="going" className="flex items-center gap-2 font-heading font-extrabold">
					<DoorClosed className="w-4 h-4 text-muted-foreground" aria-hidden />
					{titleOf(going.length, appGoesAt !== null)}
				</p>
				<ul className="max-h-32 space-y-1.5 overflow-y-auto">
					{going.map((way) => (
						<li key={`${way.kind} ${way.id}`} className="flex items-center gap-3">
							<span className="min-w-0 flex-1 break-words">
								{KIND[way.kind] ?? `${way.provider_name ?? way.id} sign-in`}{" "}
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
					{appGoesAt && (
						<li className="flex items-center gap-3">
							<span className="min-w-0 flex-1 break-words">
								{going.length > 0
									? "The authenticator app is on until"
									: "Signing in asks for its code until"}{" "}
								{formatDate(appGoesAt)}.
							</span>
							<Button
								variant="secondary"
								size="sm"
								onClick={() => keepApp()}
								aria-disabled={acting !== null}
								className="aria-disabled:opacity-50"
							>
								Keep it
							</Button>
						</li>
					)}
				</ul>
				<p className="text-[12.5px] text-muted-foreground">
					If you didn't ask for this, keep it. Then remove whatever you didn't add yourself, and
					sign out everywhere.
					{appGoesAt &&
						" Change the password of the account or mailbox you sign in with too, or whoever asked can ask again."}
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

const KIND: Partial<Record<GoingWay["kind"], string>> = {
	passkey: "Passkey",
	address: "Email address",
};

function titleOf(ways: number, app: boolean): string {
	if (ways === 0) return "Your authenticator app is to be turned off";
	if (app) return `${ways + 1} things on your account are to go`;
	return ways > 1
		? `${ways} ways into your account are to be removed`
		: "A way into your account is to be removed";
}
