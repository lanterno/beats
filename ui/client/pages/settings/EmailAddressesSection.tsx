import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Mail, Plus, Trash2 } from "lucide-react";
import { type SyntheticEvent, useState } from "react";
import { toast } from "sonner";
import { organisationKeys } from "@/entities/organisation";
import {
	type AddressInfo,
	addressesQuery,
	CodeEntry,
	emailDoorQuery,
	makeAddressMain,
	removeAddress,
	setUser,
	useAuth,
	useFreshSignIn,
	useProveAddress,
	useWayInActs,
	type WayIn,
	waysInChanged,
	waysInQuery,
} from "@/features/auth";
import { describeError } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { cn } from "@/shared/lib";
import { Button, Chip, Panel, useConfirm } from "@/shared/ui";
import { canBeRemoved, GoesOn } from "./GoesOn";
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
 * The addresses on the account: confirmed with a code, made the main one, let sign the
 * person in and stopped from it, removed.
 * Not there where nothing can be confirmed and nothing ever was: a deployment that
 * sends no mail, and an API from before it could.
 */
export function EmailAddressesSection() {
	const { data } = useQuery({ ...addressesQuery(), staleTime: 0 });
	const { data: ways = [] } = useQuery({ ...waysInQuery(), staleTime: 0 });
	const { data: door = false } = useQuery(emailDoorQuery());
	const cache = useQueryClient();
	const { user } = useAuth();
	const [adding, setAdding] = useState(false);
	const [acting, setActing] = useState(false);
	const { confirm, confirmDialog } = useConfirm();
	const { acting: waying, remove: stop, keep, actsDialog } = useWayInActs();
	const fresh = useFreshSignIn(
		`${APP_NAME} writes to these addresses about your account, so changing them needs a recent sign-in.`,
	);
	const prove = useProveAddress(fresh.freshly, (address, toSignIn) => {
		setAdding(false);
		toast.success(toSignIn ? `${address} signs you in now` : `${address} is confirmed`);
		readInvitations();
	});
	/** Those sent to an address come and go with it. */
	const readInvitations = () =>
		void cache.invalidateQueries({ queryKey: organisationKeys.invitations() });

	const addresses = data?.addresses;
	if (!addresses || !(data.sendsMail || addresses.some((a) => a.proved_at))) return null;
	const busy = acting || prove.busy || waying !== null;
	/** The way in that an address is, where it opens the account. */
	const wayOf = (one: AddressInfo) =>
		ways.find((way) => way.kind === "address" && way.added_at === one.signs_in_since);
	const signsIn = addresses.some((one) => wayOf(one)?.signs_in);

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

	const handleLetIn = async ({ address }: AddressInfo) => {
		if (busy) return;
		const sure = await confirm({
			title: `Let ${address} sign you in?`,
			detail: `A code sent to it will open your account, so anyone who can read its mail could get in too. That includes an employer or a school that gave you the address. We send one now, to see that it is still yours.`,
			confirmLabel: "Send the code",
		});
		if (sure) await prove.ask(address, true);
	};

	const handleStop = (way: WayIn) => {
		if (!busy) {
			void stop(
				way,
				ways,
				"A code sent to it opens your account no more. The address itself stays on it.",
			);
		}
	};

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
						`${APP_NAME} writes to your confirmed addresses when what opens your account changes. `}
					An invitation sent to any of them reaches you.{" "}
					{door || signsIn
						? "Those you let can also sign you in, with a code sent to them."
						: "None of them signs anybody in."}{" "}
					To remove the main one, make another the main one first.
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
								<SigningIn
									one={one}
									way={wayOf(one)}
									offered={door && !prove.waiting}
									busy={busy}
									onLetIn={() => void handleLetIn(one)}
									onStop={handleStop}
									onKeep={(way) => !busy && void keep(way)}
								/>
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
										{/* One that signs in is stopped first, which goes by the rule for a way in. */}
										{!wayOf(one) && (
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
										)}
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
							onResend={() => void prove.another()}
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
			{actsDialog}
		</section>
	);
}

/** What a confirmed address has to do with signing in, and what may be done about that. */
function SigningIn({
	one,
	way,
	offered,
	busy,
	onLetIn,
	onStop,
	onKeep,
}: {
	one: AddressInfo;
	way: WayIn | undefined;
	offered: boolean;
	busy: boolean;
	onLetIn: () => void;
	onStop: (way: WayIn) => void;
	onKeep: (way: WayIn) => void;
}) {
	if (!way) {
		if (!offered || !one.proved_at) return null;
		return (
			<button
				type="button"
				onClick={onLetIn}
				aria-disabled={busy}
				aria-label={`Let it sign me in: ${one.address}`}
				className={LINKISH}
			>
				Let it sign me in
			</button>
		);
	}
	return (
		<>
			{way.goes_at ? (
				<GoesOn way={way} onKeep={() => onKeep(way)} busy={busy} what="Stops signing you in on" />
			) : way.signs_in ? (
				<Chip>Signs you in</Chip>
			) : (
				// Signing in by email was turned off here.
				<span className="text-[11.5px] text-muted-foreground">
					Doesn't sign you in here for now
				</span>
			)}
			{canBeRemoved(way) ? (
				<button
					type="button"
					onClick={() => onStop(way)}
					aria-disabled={busy}
					aria-label={`Stop signing in with it: ${one.address}`}
					className={cn(LINKISH, "text-muted-foreground hover:text-destructive-ink")}
				>
					Stop
				</button>
			) : (
				way.only && <span className="text-[11.5px] text-muted-foreground">Your only way in</span>
			)}
		</>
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
