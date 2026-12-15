import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Fingerprint, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { useCountReportLinks } from "@/entities/billing";
import { useClients } from "@/entities/client";
import {
	type CredentialInfo,
	linkedSignInsQuery,
	passkeysQuery,
	rememberOwnPasskey,
	SignInAgainNote,
	signsIn,
	useFreshSignIn,
} from "@/features/auth";
import { describeError } from "@/shared/api";
import { formatDate } from "@/shared/lib";
import { type ConfirmRequest, Panel, useConfirm } from "@/shared/ui";
import { CHIP_BUTTON, HEADING, HEADING_ICON, LEAD, LINKISH, LIST, REMOVE, ROW } from "./styles";

/**
 * What removing a passkey costs, asked before it happens: the passkey by name and
 * date (two can share a device's name), what is left when one or none will be, and the
 * report links still working. Those need no sign-in, so removing a passkey after a
 * session was stolen leaves every link that session made. `liveLinks` is null when
 * they could not be counted; the question is asked all the same.
 */
function removalQuestion(
	passkey: CredentialInfo,
	others: CredentialInfo[],
	liveLinks: number | null,
): ConfirmRequest {
	const sentences = [
		`Added ${formatDate(passkey.created_at)}, it stops signing you in on every device that holds it.`,
	];
	if (others.length === 0) {
		sentences.push("It is your only passkey: you will sign in through single sign-on alone.");
	} else if (others.length === 1) {
		const [last] = others;
		sentences.push(
			last.device_name
				? `The ${last.device_name} passkey will be the only one left.`
				: "Your other passkey will be the only one left.",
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
	return {
		title: passkey.device_name
			? `Remove the ${passkey.device_name} passkey?`
			: "Remove this passkey?",
		detail: sentences.join(" "),
		confirmLabel: "Remove",
		cancelLabel: "Keep it",
		tone: "danger",
	};
}

export function PasskeysSection() {
	// null until the first load answers, so an account with no passkeys (one that signs in
	// through single sign-on) isn't mistaken for one still loading.
	const {
		data: credentials = null,
		isError,
		refetch,
	} = useQuery({ ...passkeysQuery(), staleTime: 0 });
	const { data: links } = useQuery({ ...linkedSignInsQuery(), staleTime: 0 });
	// The last passkey goes only where a linked sign-in still works, as the API has it.
	const keepsOne = !links?.some(signsIn);
	const cache = useQueryClient();
	const [deleting, setDeleting] = useState<string | null>(null);
	const [adding, setAdding] = useState(false);
	const { confirm, confirmDialog } = useConfirm();
	const fresh = useFreshSignIn(
		"A passkey signs in to your account, so adding one needs a recent sign-in. Use a passkey you already have, then add the new one.",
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
			fresh.setProviderOnly(false);
			// Before the list is read again, which the notice of a new one reads too.
			await rememberOwnPasskey(added);
			await refetch();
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

	const handleDelete = async (passkey: CredentialInfo, all: CredentialInfo[]) => {
		setDeleting(passkey.id);
		try {
			const others = all.filter((cred) => cred.id !== passkey.id);
			const ok = await confirm(removalQuestion(passkey, others, await liveReportLinks()));
			if (!ok) return;
			const { deleteCredential } = await import("@/features/auth");
			await deleteCredential(passkey.id);
			cache.setQueryData(passkeysQuery().queryKey, (prev) =>
				prev?.filter((p) => p.id !== passkey.id),
			);
			toast.success("Passkey removed");
		} catch (err) {
			toast.error(describeError(err, "Failed to remove passkey"));
		} finally {
			setDeleting(null);
		}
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
					{credentials?.length && keepsOne ? " You must keep at least one registered." : null}
					{credentials?.length === 1 && keepsOne
						? " Add one on a second device, so losing this one doesn't lock you out."
						: null}
				</p>

				{credentials === null && !isError && <p className={LEAD}>Loading...</p>}

				{credentials?.length === 0 && (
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

				{credentials && credentials.length > 0 && (
					<div className={LIST}>
						{credentials.map((cred) => (
							<div key={cred.id} className={ROW}>
								<Fingerprint className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
								<span className="text-foreground font-bold truncate flex-1">
									{cred.device_name || "Unnamed passkey"}
								</span>
								<span className="text-[11.5px] font-medium text-muted-foreground shrink-0">
									{formatDate(cred.created_at)}
								</span>
								{(credentials.length > 1 || !keepsOne) && (
									<button
										type="button"
										onClick={() => handleDelete(cred, credentials)}
										disabled={deleting === cred.id}
										className={REMOVE}
										title="Remove passkey"
									>
										<Trash2 className="w-3 h-3" />
									</button>
								)}
							</div>
						))}
					</div>
				)}

				{fresh.providerOnly && <SignInAgainNote needs="Adding a passkey" act="add it" />}

				{credentials !== null && (
					<button type="button" onClick={handleAdd} disabled={adding} className={CHIP_BUTTON}>
						<Plus className="w-3 h-3 mr-1.5" />
						{adding ? "Waiting for your device…" : "Add a passkey"}
					</button>
				)}
			</Panel>
			{confirmDialog}
			{fresh.confirmDialog}
		</section>
	);
}
