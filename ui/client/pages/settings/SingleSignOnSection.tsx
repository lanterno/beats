import { useQuery } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import {
	comeBackHere,
	getSsoProviders,
	type SSOProvider,
	useFreshSignIn,
	useWayInActs,
	type WayIn,
	waysInQuery,
} from "@/features/auth";
import { describeError } from "@/shared/api";
import { cn } from "@/shared/lib";
import { Panel } from "@/shared/ui";
import { canBeRemoved, GoesOn } from "./GoesOn";
import { HEADING, HEADING_ICON, LEAD, LINKISH } from "./styles";

interface Row {
	id: string;
	name: string;
	linked: WayIn | null;
	/** False for an identity whose provider this instance no longer offers. */
	offered: boolean;
}

/**
 * One row per provider this instance offers, plus any identity linked through
 * a provider it has since dropped — still listed, so it can be removed.
 */
function rows(providers: SSOProvider[], linked: WayIn[]): Row[] {
	const offered: Row[] = providers.map((p) => ({
		id: p.id,
		name: p.name,
		linked: linked.find((way) => way.id === p.id) ?? null,
		offered: true,
	}));
	const dropped: Row[] = linked
		.filter((way) => !providers.some((p) => p.id === way.id))
		.map((way) => ({
			id: way.id,
			name: way.provider_name ?? way.id,
			linked: way,
			offered: false,
		}));
	return [...offered, ...dropped];
}

export function SingleSignOnSection() {
	const [providers, setProviders] = useState<SSOProvider[]>([]);
	const [busy, setBusy] = useState<string | null>(null);
	const fresh = useFreshSignIn(
		"A linked account signs in to this one, so linking needs a recent sign-in. Confirm with what you already have, then link it.",
	);

	const { data: ways = [] } = useQuery({ ...waysInQuery(), staleTime: 0 });
	const { acting, remove, keep, actsDialog } = useWayInActs();

	useEffect(() => {
		// Without them, the identities linked already are still listed.
		getSsoProviders()
			.then(setProviders)
			.catch(() => {});
	}, []);

	const handleLink = async (row: Row) => {
		setBusy(row.id);
		try {
			const { startSsoLink } = await import("@/features/auth");
			// Leaves for the provider; `/auth/callback` brings the browser back
			// here. Linking takes a recent sign-in (`useFreshSignIn`).
			const left = await fresh.freshly(async () => {
				await comeBackHere(() => startSsoLink(row.id));
				return true;
			});
			if (!left) setBusy(null);
		} catch (err) {
			toast.error(describeError(err, `Couldn't reach ${row.name}`));
			setBusy(null);
		}
	};

	// While one is being linked, the page is about to be left.
	const handleUnlink = (row: Row, linked: WayIn) => {
		if (busy === null)
			remove(linked, ways, `${linked.name || row.name} will sign in here no more.`);
	};
	const handleKeep = (linked: WayIn) => {
		if (busy === null) keep(linked);
	};

	const list = rows(
		providers,
		ways.filter((way) => way.kind === "provider"),
	);
	if (list.length === 0) return null;

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<KeyRound className={HEADING_ICON} />
				Single sign-on
			</h2>
			<Panel padding="p-5" className="space-y-3">
				<p className={LEAD}>
					Link an account you have elsewhere to sign in here with it, alongside your passkeys.
					Linking never replaces them — either way in keeps working.
				</p>
				<ul className="divide-y divide-border">
					{list.map((row) => (
						<li key={row.id} className="flex items-center gap-3 py-2.5">
							<div className="min-w-0 flex-1">
								<p className="text-[13px] font-bold text-foreground truncate">{row.name}</p>
								{row.linked && (
									<p className="text-[11.5px] text-muted-foreground truncate">
										{row.linked.name || "Linked"}
										{!row.offered && " · no longer offered here"}
									</p>
								)}
							</div>
							{row.linked ? (
								<LinkedActs
									way={row.linked}
									busy={busy !== null || acting !== null}
									onKeep={handleKeep}
									onUnlink={(linked) => handleUnlink(row, linked)}
								/>
							) : (
								<button
									type="button"
									onClick={() => handleLink(row)}
									disabled={busy !== null || acting !== null}
									className={LINKISH}
								>
									{busy === row.id ? "Opening..." : "Link"}
								</button>
							)}
						</li>
					))}
				</ul>
			</Panel>
			{fresh.confirmDialog}
			{actsDialog}
		</section>
	);
}

function LinkedActs({
	way,
	busy,
	onKeep,
	onUnlink,
}: {
	way: WayIn;
	busy: boolean;
	onKeep: (way: WayIn) => void;
	onUnlink: (way: WayIn) => void;
}) {
	return (
		<>
			<GoesOn way={way} onKeep={() => onKeep(way)} busy={busy} />
			{canBeRemoved(way) ? (
				<button
					type="button"
					onClick={() => onUnlink(way)}
					aria-disabled={busy}
					className={cn(LINKISH, "text-muted-foreground hover:text-destructive-ink")}
				>
					Unlink
				</button>
			) : (
				way.only && <span className="text-[11.5px] text-muted-foreground">Your only way in</span>
			)}
		</>
	);
}
