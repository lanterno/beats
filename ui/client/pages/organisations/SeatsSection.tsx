/**
 * SeatsSection — an owner's, beside the members, since the members are the seats
 * (docs/pricing.md § What a seat is): how many there are, and what they will cost once
 * the beta is over, struck through while nothing is charged, and the address to ask
 * at: an account's address gets codes and notices and no other mail (PRIVACY.md), so a
 * firm that tries this in silence has to be told that it can write. On lifepete.com alone;
 * a copy somebody runs charges nobody.
 */

import { ReceiptEuro } from "lucide-react";
import { useMembers } from "@/entities/organisation";
import { APP_NAME, CONTACT_EMAIL, FREE_SEATS, SEAT_PRICE } from "@/shared/config";
import { QueryBody, Section } from "./Section";
import { euros, seats, seatsCost } from "./seats";
import { LEAD } from "./styles";

const TEXT = "text-[13px] leading-normal font-medium text-foreground";
const FIGURE = "font-heading text-lg font-extrabold text-foreground";

function Seats({ count }: { count: number }) {
	const cost = seatsCost(count);
	const next = seatsCost(FREE_SEATS + 1);
	return (
		<>
			<p className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
				<span className={FIGURE}>{seats(count)}</span>
				<span className="text-[13px] font-bold text-foreground">
					{cost ? (
						<>
							<s className="font-medium text-muted-foreground">{euros(cost.yearly)} a month</s> Free
							during the beta
						</>
					) : (
						"Free"
					)}
				</span>
			</p>
			{cost ? (
				<p className={TEXT}>
					After the beta, your {seats(count)} cost {euros(cost.yearly)} a month with a yearly bill (
					{euros(SEAT_PRICE.yearly)} for each seat), or {euros(cost.monthly)} a month with a monthly
					bill ({euros(SEAT_PRICE.monthly)} for each seat), plus VAT where it applies. Up to{" "}
					{FREE_SEATS} seats are free; with more, every seat is paid, the first {FREE_SEATS} too.
				</p>
			) : (
				<p className={TEXT}>
					Up to {FREE_SEATS} seats are free, also after the beta. With more, every seat is paid once
					the beta is over, the first {FREE_SEATS} too: {seats(FREE_SEATS + 1)} then cost{" "}
					{euros(next?.yearly ?? 0)} a month with a yearly bill, or {euros(next?.monthly ?? 0)} a
					month with a monthly bill, plus VAT where it applies.
				</p>
			)}
			<p className={TEXT}>Nobody pays before the beta ends, and you are told in advance.</p>
			<p className={LEAD}>
				Everybody who has joined counts as a seat, whatever their role. An invitation does not count
				until the person joins.
			</p>
			<p className={LEAD}>
				A question about the price, or about using {APP_NAME} in your firm? Write to{" "}
				<a
					href={`mailto:${CONTACT_EMAIL}`}
					className="font-bold text-accent-ink underline underline-offset-[3px] rounded-sm focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
				>
					{CONTACT_EMAIL}
				</a>
				.
			</p>
		</>
	);
}

export function SeatsSection({ organisationId }: { organisationId: string }) {
	const members = useMembers(organisationId);
	return (
		<Section label="Seats" icon={ReceiptEuro} bodyClassName="px-5 py-4 space-y-2.5">
			<QueryBody query={members} errorText="The seats could not be counted." empty="Nobody yet.">
				{(rows) => <Seats count={rows.length} />}
			</QueryBody>
		</Section>
	);
}
