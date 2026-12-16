import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Mail, Plus, Trash2 } from "lucide-react";
import { type SyntheticEvent, useState } from "react";
import { toast } from "sonner";
import { organisationKeys } from "@/entities/organisation";
import {
	type AddressInfo,
	addressesQuery,
	CodeEntry,
	makeAddressMain,
	removeAddress,
	setUser,
	useAuth,
	useFreshSignIn,
	useProveAddress,
	waysInChanged,
} from "@/features/auth";
import { describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { Button, Chip, Panel, useConfirm } from "@/shared/ui";
import {
	CHIP_BUTTON,
	FIELD,
	HEADING,
	HEADING_ICON,
	LEAD,
	LINKISH,
	LIST,
	REMOVE,
	ROW,
} from "./styles";

/**
 * The addresses on the account: confirmed with a code, made the main one, removed.
 * Not there where nothing can be confirmed and nothing ever was: a deployment that
 * sends no mail, and an API from before it could.
 */
export function EmailAddressesSection() {
	const { data } = useQuery({ ...addressesQuery(), staleTime: 0 });
	const cache = useQueryClient();
	const { user } = useAuth();
	const [adding, setAdding] = useState(false);
	const [acting, setActing] = useState(false);
	const { confirm, confirmDialog } = useConfirm();
	const fresh = useFreshSignIn(
		`${APP_NAME} writes to these addresses about your account, so changing them needs a recent sign-in.`,
	);
	const prove = useProveAddress(fresh.freshly, (address) => {
		setAdding(false);
		toast.success(`${address} is confirmed`);
		readInvitations();
	});
	/** Those sent to an address come and go with it. */
	const readInvitations = () =>
		void cache.invalidateQueries({ queryKey: organisationKeys.invitations() });

	const addresses = data?.addresses;
	if (!addresses || !(data.sendsMail || addresses.some((a) => a.proved_at))) return null;
	const busy = acting || prove.busy;

	/** One change, and the list read again whatever came of it. */
	const change = async (what: () => Promise<string | null>) => {
		if (busy) return;
		setActing(true);
		try {
			const said = await what();
			if (said) toast.success(said);
		} catch (error) {
			toast.error(describeError(error, "That did not work. Try again."));
		} finally {
			await waysInChanged(cache);
			readInvitations();
			// The sidebar's, also where the answer that it changed was lost.
			const now = cache.getQueryData(addressesQuery().queryKey)?.addresses?.find((a) => a.main);
			if (now && now.address !== user?.email) {
				setUser({ email: now.address, displayName: user?.displayName ?? null });
			}
			setActing(false);
		}
	};

	const handleMain = ({ address }: AddressInfo) =>
		change(async () => {
			const typed = addresses.find((a) => a.main && !a.proved_at)?.address;
			const sure =
				!typed ||
				(await confirm({
					title: "Change your main address?",
					detail: `${typed} was never confirmed, so it goes from your account. Confirm it first to keep it.`,
					confirmLabel: "Change it",
				}));
			if (!sure) return null;
			const email = await fresh.freshly(() => makeAddressMain(address));
			return email && `${email} is your main address now`;
		});

	const handleRemove = ({ address }: AddressInfo) =>
		change(async () => {
			const sure = await confirm({
				title: "Remove this address?",
				detail: data.sendsMail
					? `${APP_NAME} stops writing to ${address}, and an invitation sent to it no longer reaches you. You can add it again with a code.`
					: `An invitation sent to ${address} no longer reaches you. No mail is sent here, so it can't be added again.`,
				confirmLabel: "Remove",
				tone: "danger",
			});
			if (!sure) return null;
			const done = await fresh.freshly(() => removeAddress(address).then(() => true));
			return done ? `${address} is removed` : null;
		});

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<Mail className={HEADING_ICON} />
				Email addresses
			</h2>
			<Panel padding="p-5" className="space-y-3">
				<p className={LEAD}>
					{data.sendsMail &&
						`${APP_NAME} writes to your confirmed addresses when an address on your account changes. `}
					An invitation sent to any of them reaches you. None of them signs anybody in. To remove
					the main one, make another the main one first.
				</p>
				{addresses.length > 0 && (
					<ul className={LIST}>
						{addresses.map((one) => (
							<li key={one.address} className={`${ROW} flex-wrap`}>
								<span className="min-w-0 basis-full break-all font-bold text-foreground sm:flex-1 sm:basis-0">
									{one.address}
								</span>
								{one.main && one.proved_at && <Chip>Main</Chip>}
								{!one.proved_at && <Chip tone="warn">Not confirmed</Chip>}
								{!one.proved_at && data.sendsMail && !prove.waiting && (
									<button
										type="button"
										onClick={() => void prove.ask(one.address)}
										aria-disabled={busy}
										className={LINKISH}
									>
										Confirm
									</button>
								)}
								{!one.main && (
									<>
										<button
											type="button"
											onClick={() => void handleMain(one)}
											aria-disabled={busy}
											aria-label={`Make it the main one: ${one.address}`}
											className={LINKISH}
										>
											Make it the main one
										</button>
										<button
											type="button"
											onClick={() => void handleRemove(one)}
											aria-disabled={busy}
											aria-label={`Remove ${one.address}`}
											title="Remove address"
											className={REMOVE}
										>
											<Trash2 className="w-3 h-3" />
										</button>
									</>
								)}
							</li>
						))}
					</ul>
				)}

				{prove.error && (
					<p role="alert" className="text-[12.5px] font-medium text-destructive-ink">
						{prove.error}
					</p>
				)}
				{prove.waiting ? (
					<div className="mx-auto max-w-sm py-2">
						<CodeEntry
							// Empty for each new code.
							key={prove.waiting.ticket}
							sentTo={prove.waiting.email}
							resendAt={prove.waiting.resendAt}
							busy={prove.busy}
							onCode={(code) => void prove.confirm(code)}
							onResend={() => void prove.ask(prove.waiting?.email ?? "")}
							onLeave={prove.stop}
							leaveLabel="Cancel"
						/>
					</div>
				) : (
					data.sendsMail &&
					(adding ? (
						<NewAddress busy={busy} onAsk={prove.ask} />
					) : (
						<button type="button" onClick={() => setAdding(true)} className={CHIP_BUTTON}>
							<Plus className="w-3 h-3 mr-1.5" />
							Add an address
						</button>
					))
				)}
			</Panel>
			{confirmDialog}
			{fresh.confirmDialog}
		</section>
	);
}

function NewAddress({ busy, onAsk }: { busy: boolean; onAsk: (address: string) => void }) {
	const [address, setAddress] = useState("");
	const submit = (e: SyntheticEvent<HTMLFormElement>) => {
		e.preventDefault();
		onAsk(address);
	};
	return (
		<form onSubmit={submit} className="flex gap-2">
			<input
				type="email"
				required
				value={address}
				maxLength={254}
				onChange={(e) => setAddress(e.target.value)}
				placeholder="you@example.com"
				aria-label="Email address to add"
				autoComplete="email"
				className={`${FIELD} flex-1`}
				autoFocus
			/>
			<Button type="submit" variant="secondary" size="sm" disabled={busy || !address.trim()}>
				{busy ? "One moment..." : "Send a code"}
			</Button>
		</form>
	);
}
