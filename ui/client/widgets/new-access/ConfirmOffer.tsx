import { Mail } from "lucide-react";
import { Link } from "react-router";
import { APP_NAME } from "@/shared/config";
import { Button, Panel } from "@/shared/ui";
import { FLOATING } from "./styles";

/** An offer and not a step to get past: the account works without it. */
export function ConfirmOffer({ address, answer }: { address: string; answer: () => void }) {
	return (
		<Panel role="region" aria-labelledby="confirm-offer" padding="px-5 py-4" className={FLOATING}>
			<p id="confirm-offer" className="flex items-center gap-2 font-heading font-extrabold">
				<Mail className="w-4 h-4 text-muted-foreground" aria-hidden />
				Confirm your email address
			</p>
			<p className="break-words">
				With a code sent to <span className="font-bold">{address}</span>, {APP_NAME} knows it is
				yours and can write to you when an address on your account changes. It won't sign anybody
				in.
			</p>
			<div className="flex flex-wrap items-center gap-2">
				<Button variant="secondary" size="sm" asChild>
					<Link to="/settings?tab=security" onClick={answer}>
						Confirm it in Settings
					</Link>
				</Button>
				<Button variant="link" size="sm" onClick={answer}>
					Not now
				</Button>
			</div>
		</Panel>
	);
}
