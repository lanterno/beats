import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { ApiError, describeError } from "@/shared/api";
import { formatDate } from "@/shared/lib";
import {
	actOnWayIn,
	type SecondFactorInfo,
	type WayIn,
	type WayInAct,
	type WayInActed,
} from "../api/authApi";
import { waysInChanged } from "../api/queries";
import { passkeyGaveUp } from "../lib/freshSignIn";
import { rememberAppOff } from "../lib/told";
import { type Confirmation, useConfirmYou } from "./useConfirmYou";

/** There is one at most, so the id says nothing. */
const THE_APP = { kind: "second_factor", id: "app" } as const;

/** "the Mac passkey", "your Google sign-in", "a code to ana@example.com". */
export function nameOf(way: WayIn): string {
	if (way.kind === "provider") return `your ${way.provider_name ?? way.id} sign-in`;
	if (way.kind === "address") return `a code to ${way.id}`;
	return way.name ? `the ${way.name} passkey` : "the passkey with no name";
}

/** What the person is told once it is done, here or on the way back from a provider. */
export function saidOf({ act, goes_at }: WayInActed): string {
	if (act.kind === "second_factor") {
		if (act.act === "keep") return "Your authenticator app stays on.";
		if (goes_at) return `It goes off on ${formatDate(goes_at)}. You can keep it until then.`;
		return "Your authenticator app is off.";
	}
	if (act.act === "keep") return "It stays, and signs you in as before.";
	if (act.kind === "address") {
		// Stopped, it is still on the account, where a stranger's can do more than be there.
		if (goes_at) return `It stops on ${formatDate(goes_at)}. You can keep it until then.`;
		return "It no longer signs you in. A sign-in made with it lasts until you sign out everywhere. If the address isn't yours, remove it too.";
	}
	if (goes_at) return `It goes on ${formatDate(goes_at)}. You can keep it until then.`;
	return "Removed. A sign-in made with it lasts until you sign out everywhere.";
}

/**
 * When it would go, said before it is asked for: what they confirm with decides,
 * by the API's reading of it (docs/account-controls.md § The ways into an account).
 */
export function whenItGoes(way: WayIn, all: readonly WayIn[]): string {
	const confirming = all.filter((w) => w.confirms);
	const atOnce = confirming.filter((w) =>
		way.goes_now_with.some((other) => other.kind === w.kind && other.id === w.id),
	);
	const address = way.kind === "address";
	const goes = address ? "stops" : "goes";
	// Nobody could sign in with it in the seven days, to keep it, so none begin.
	const stuck = address && !way.signs_in;
	if (atOnce.length === 0 && stuck) {
		return "Nothing else on your account has been there longer, so it can't be stopped while signing in by email is off here.";
	}
	if (atOnce.length === 0) {
		const until = way.signs_in ? "It signs you in until then, and you" : "You";
		return `Nothing${address ? " else" : ""} on your account has been there longer, so it ${goes} in seven days. ${until} can still keep it.`;
	}
	if (atOnce.length === confirming.length) {
		return `It ${goes} at once, whichever you confirm with${address ? "" : ", and can't be brought back"}.`;
	}
	const names = atOnce.map((w) => (w.id === way.id ? "this one itself" : nameOf(w))).join(" or ");
	const otherwise = stuck
		? "it can't be stopped while signing in by email is off here"
		: way.goes_at
			? `it still ${goes} on ${formatDate(way.goes_at)}`
			: `it ${goes} in seven days, and you can keep it until then`;
	return `Confirm with ${names} and it ${goes} at once. With any other ${otherwise}.`;
}

/** The same for the authenticator app, which its own code always turns off at once. */
export function whenTheAppGoes(app: SecondFactorInfo, all: readonly WayIn[]): string {
	const confirming = all.filter((w) => w.confirms);
	const atOnce = confirming.filter((w) => app.goes_now_with.includes(w.id));
	if (atOnce.length === confirming.length) {
		return "It goes off at once, whichever you confirm with.";
	}
	const otherwise = app.goes_at
		? `it still goes off on ${formatDate(app.goes_at)}`
		: "it goes off in seven days, and you can keep it until then";
	const names = ["a code from the app", ...atOnce.map(nameOf)].join(" or ");
	return `Confirm with ${names} and it goes off at once. With anything else ${otherwise}.`;
}

/** What was done is no news to this browser, or the notice would say it back. */
export function rememberActed({ act, goes_at }: WayInActed): void {
	if (act.kind === "second_factor" && act.act === "remove" && !goes_at) rememberAppOff();
}

/**
 * Removing a way in and keeping one that is to go, and the same of the authenticator
 * app, each signed for there and then however recent the sign-in is. `acting` is the one being asked about; a button
 * says so with `aria-disabled`, since one that is disabled loses the focus that
 * the dialog gives back. Nothing is asked twice all the same.
 */
export function useWayInActs() {
	const cache = useQueryClient();
	const { confirmYou, confirmYouDialog } = useConfirmYou();
	const [acting, setActing] = useState<string | null>(null);
	const busy = useRef(false);

	const act = async (
		way: Pick<WayInAct, "kind" | "id">,
		what: WayInAct["act"],
		confirmation: Confirmation,
	) => {
		if (busy.current) return;
		busy.current = true;
		const wanted = { act: what, kind: way.kind, id: way.id };
		setActing(way.id);
		try {
			const how = await confirmYou({ ...confirmation, act: wanted });
			if (!how) return;
			// With a code it is done by now.
			const done = how === "passkey" ? await actOnWayIn(wanted) : how.done;
			if (!done) return;
			rememberActed(done);
			toast.success(saidOf(done));
			await waysInChanged(cache);
		} catch (error) {
			toast.error(
				passkeyGaveUp(error)
					? "Confirming with your passkey was cancelled or timed out."
					: describeError(error, "That did not work. Try again."),
			);
			// Refused, what is on screen is likely out of date.
			if (error instanceof ApiError) await waysInChanged(cache);
		} finally {
			busy.current = false;
			setActing(null);
		}
	};

	return {
		acting,
		/** `detail` is what removing it means, beside when it goes. */
		remove: (way: WayIn, all: readonly WayIn[], detail: string) =>
			act(way, "remove", {
				title:
					way.kind === "address" ? `Stop signing in with ${way.id}?` : `Remove ${nameOf(way)}?`,
				detail,
				when: whenItGoes(way, all),
				verb: way.kind === "address" ? "Confirm with" : "Remove with",
				tone: "danger",
			}),
		keep: (way: WayIn) =>
			act(way, "keep", {
				title: way.kind === "address" ? `Keep signing in with ${way.id}?` : `Keep ${nameOf(way)}?`,
				detail:
					"Confirm with it, or with one you have had for longer, and it stays as it was before somebody asked to remove it.",
				verb: "Keep it with",
			}),
		turnOffApp: (app: SecondFactorInfo, all: readonly WayIn[]) =>
			act(THE_APP, "remove", {
				title: "Turn off your authenticator app?",
				detail:
					"Signing in without a passkey asks for no code from then on, and your recovery codes stop working.",
				when: whenTheAppGoes(app, all),
				verb: "Turn off with",
				tone: "danger",
			}),
		keepApp: () =>
			act(THE_APP, "keep", {
				title: "Keep your authenticator app?",
				detail:
					"Confirm with a code from it, or with something you have signed in with for longer, and it stays on.",
				verb: "Keep it with",
			}),
		actsDialog: confirmYouDialog,
	};
}
