import type { FirstSignInWaiting } from "../lib/firstSignIn";
import { LEAD } from "./styles";

/**
 * The account at the provider, so that nobody links or begins with one they did not
 * mean: a family's browser is often signed in to somebody else's.
 */
export function WhoCame({ asked }: { asked: FirstSignInWaiting }) {
	const { provider_name: provider, name, email, email_verified, managed } = asked;
	return (
		<div className="space-y-2">
			{(email || name) && (
				<div className="rounded-xl bg-secondary px-4 py-3">
					<p className={LEAD}>{provider}</p>
					{email && <p className="text-sm font-bold text-foreground break-words">{email}</p>}
					{/* What they typed there, which is proof of nothing, also where it reads
					    like an address. */}
					{name && <p className={LEAD}>Calls itself {name}</p>}
				</div>
			)}
			{email && !email_verified && (
				<p className={LEAD}>{provider} hasn't confirmed that this address is theirs.</p>
			)}
			{!email && name && (
				<p className={LEAD}>
					{provider} gives no address for it, and anybody can call themselves that.
				</p>
			)}
			{managed && (
				<p className={LEAD}>
					It is a work or school account. Whoever runs it can get into it, and so into whatever it
					signs in to.
				</p>
			)}
		</div>
	);
}
