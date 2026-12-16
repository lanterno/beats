import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Fingerprint, Plus, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { useCountReportLinks } from "@/entities/billing";
import { useClients } from "@/entities/client";
import {
	rememberOwnPasskey,
	useFreshSignIn,
	useWayInActs,
	type WayIn,
	waysInChanged,
	waysInQuery,
} from "@/features/auth";
import { describeError } from "@/shared/api";
import { formatDate } from "@/shared/lib";
import { Panel } from "@/shared/ui";
import { canBeRemoved, GoesOn } from "./GoesOn";
import { CHIP_BUTTON, HEADING, HEADING_ICON, LEAD, LINKISH, LIST, REMOVE, ROW } from "./styles";

/**
 * What removing a passkey costs, said as it is asked for: what is left when one or
 * none will be (two can share a device's name, so it goes by its date too), and the
 * report links still working. Those need no sign-in, so removing a passkey after a
 * session was stolen leaves every link that session made. `liveLinks` is null when
 * they could not be counted; the question is asked all the same.
 */
function removalCost(passkey: WayIn, others: WayIn[], liveLinks: number | null): string {
	const sentences = [
		`Added ${formatDate(passkey.added_at)}. Once removed, it stops signing you in on every device that holds it.`,
	];
	if (others.length === 0) {
		sentences.push("It is your only passkey: you will sign in through single sign-on alone.");
	} else if (others.length === 1) {
		const [last] = others;
		const going = last.goes_at ? `, and it is to go on ${formatDate(last.goes_at)}` : "";
		sentences.push(
			`${last.name ? `The ${last.name}` : "Your other"} passkey will be the only one left${going}.`,
		);
	}
	if (liveLinks === 1) {
		sentences.push(
			"Your report link keeps working, since it needs no sign-in; revoke it on the Clients page if it should stop too.",
		);
	} else if (liveLinks) {
		sentences.push(
			`Your ${liveLinks} report links keep working, since they need no sign-in; revoke them on the Clients page if they should stop too.`,
		);
	}
	return sentences.join(" ");
}

export function PasskeysSection() {
	// Undefined until the first load answers, so an account with no passkeys (one that
	// signs in through single sign-on) isn't mistaken for one still loading.
	const { data: ways, isError, refetch } = useQuery({ ...waysInQuery(), staleTime: 0 });
	const passkeys = ways?.filter((way) => way.kind === "passkey");
	const cache = useQueryClient();
	const [adding, setAdding] = useState(false);
	const { acting, remove, keep, actsDialog } = useWayInActs();
	const counting = useRef(false);
	const fresh = useFreshSignIn(
		"A passkey signs in to your account, so adding one needs a recent sign-in. Confirm with what you already have, then add the new one.",
	);
	// Both lists, since an archived client's links still serve. The sidebar reads them
	// as well, so they are usually in the cache already.
	const { data: activeClients } = useClients();
	const { data: archivedClients } = useClients({ archived: true });
	const countReportLinks = useCountReportLinks();

	const liveReportLinks = async (): Promise<number | null> => {
		if (!activeClients || !archivedClients) return null;
		try {
			return await countReportLinks([...activeClients, ...archivedClients].map((c) => c.id));
		} catch {
			return null;
		}
	};

	/**
	 * Enrol this device. The one thing that makes an account recoverable:
	 * with a second passkey, losing a device is not losing the account
	 * (#376). The browser refuses an authenticator the account already
	 * holds, which is InvalidStateError and not an error worth alarming
	 * anyone with. It takes a recent sign-in (`useFreshSignIn`).
	 */
	const handleAdd = async () => {
		setAdding(true);
		try {
			const { addPasskey } = await import("@/features/auth");
			const added = await fresh.freshly(addPasskey);
			if (!added) return;
			// Before the list is read again, which the notice of a new one reads too.
			await rememberOwnPasskey(added);
			await waysInChanged(cache);
			toast.success("Passkey added");
		} catch (err) {
			if (err instanceof Error && err.name === "NotAllowedError") {
				toast.error("Adding the passkey was cancelled or timed out.");
			} else if (err instanceof Error && err.name === "InvalidStateError") {
				toast.error("This device already has a passkey for your account.");
			} else {
				toast.error(describeError(err, "Failed to add a passkey"));
			}
		} finally {
			setAdding(false);
		}
	};

	const handleRemove = async (passkey: WayIn) => {
		if (counting.current) return;
		counting.current = true;
		const links = await liveReportLinks();
		counting.current = false;
		const others = passkeys?.filter((way) => way.id !== passkey.id) ?? [];
		await remove(passkey, ways ?? [], removalCost(passkey, others, links));
	};

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<Fingerprint className={HEADING_ICON} />
				Passkeys
			</h2>
			<Panel padding="p-5" className="space-y-3">
				<p className={LEAD}>
					Passkeys let you sign in securely without a password.
					{passkeys?.length === 1 && passkeys[0].only
						? " This one is the only way into your account, so it can't be removed. Add one on a second device, so losing this one doesn't lock you out."
						: null}
				</p>

				{!passkeys && !isError && <p className={LEAD}>Loading...</p>}

				{passkeys?.length === 0 && (
					<p className={LEAD}>No passkeys on this account. It signs in through single sign-on.</p>
				)}

				{isError && (
					<div className="flex items-center gap-2">
						<p className="text-[12.5px] text-destructive-ink">Failed to load passkeys.</p>
						<button type="button" onClick={() => refetch()} className={LINKISH}>
							Retry
						</button>
					</div>
				)}

				{passkeys && passkeys.length > 0 && (
					<ul className={LIST}>
						{passkeys.map((passkey) => (
							<li key={passkey.id} className={ROW}>
								<Fingerprint className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
								<div className="min-w-0 flex-1">
									<p className="text-foreground font-bold truncate">
										{passkey.name || "Unnamed passkey"}
									</p>
									<GoesOn way={passkey} onKeep={() => keep(passkey)} busy={acting !== null} />
								</div>
								<span className="text-[11.5px] font-medium text-muted-foreground shrink-0">
									{formatDate(passkey.added_at)}
								</span>
								{canBeRemoved(passkey) && (
									<button
										type="button"
										onClick={() => handleRemove(passkey)}
										aria-disabled={acting !== null}
										className={REMOVE}
										title="Remove passkey"
									>
										<Trash2 className="w-3 h-3" />
									</button>
								)}
							</li>
						))}
					</ul>
				)}

				{passkeys && (
					<button type="button" onClick={handleAdd} disabled={adding} className={CHIP_BUTTON}>
						<Plus className="w-3 h-3 mr-1.5" />
						{adding ? "Waiting for your device…" : "Add a passkey"}
					</button>
				)}
			</Panel>
			{actsDialog}
			{fresh.confirmDialog}
		</section>
	);
}
