/**
 * "Where did you hear of LifePete?", one line once a first session is finished: a fixed list
 * and Skip, never a dialog. An answer adds one to that week's count of the place and is kept
 * nowhere with the account (PRIVACY.md, *Where you heard of LifePete*), so that it was asked
 * is remembered here, in this browser. Skip sends nothing.
 *
 * Only on lifepete.com: whoever runs a copy knows where its people come from. And not for
 * somebody whose browser asks not to be tracked.
 */
import { useId, useState } from "react";
import { post, type Schemas } from "@/shared/api";
import { APP_NAME, config } from "@/shared/config";
import { visitorDeclined } from "@/shared/lib";
import { useSessionUserKey } from "@/shared/session";
import { Panel } from "@/shared/ui";

/** The API's `Place` (domain/heard_of.py): an id it does not take fails the typecheck. */
const PLACES = [
	["friend", "A friend"],
	["report", "A report or sheet sent to me"],
	["work", "Work"],
	["search", "A search"],
	["assistant", "An AI assistant"],
	["forum", "A forum or social network"],
	["article", "An article or video"],
	["github", "GitHub"],
	["store", "An app store"],
	["obsidian", "Obsidian"],
	["elsewhere", "Somewhere else"],
] as const satisfies ReadonlyArray<readonly [Schemas["Place"], string]>;

const PILL =
	"rounded-full px-3.5 py-1.5 text-[13px] font-bold focus-visible:outline-hidden focus-visible:ring-[3px] focus-visible:ring-ring";

const keyFor = (account: string) => `beats:heard-of-asked:v1:${account}`;

function asked(account: string): boolean {
	try {
		return window.localStorage.getItem(keyFor(account)) !== null;
	} catch {
		// What cannot be remembered would be asked for ever.
		return true;
	}
}

export function HeardOf() {
	const account = useSessionUserKey();
	const heading = useId();
	const [state, setState] = useState<"asking" | "thanked" | "gone">("asking");

	if (config.apiBaseUrl === "" || visitorDeclined() || !account || state === "gone") return null;
	if (state === "thanked") {
		return (
			<p role="status" className="mt-5 text-sm font-bold">
				Thank you, that helps.
			</p>
		);
	}
	if (asked(account)) return null;

	const remember = () => window.localStorage.setItem(keyFor(account), "1");
	const answer = (place: Schemas["Place"]) => {
		remember();
		setState("thanked");
		// A lost answer is one tap fewer: nobody is asked twice for it.
		post("/api/heard-of", { place }).catch(() => {});
	};

	return (
		<Panel className="mt-5" padding="px-5 py-4" role="group" aria-labelledby={heading}>
			<p id={heading} className="text-sm font-bold">
				Where did you hear of {APP_NAME}?
			</p>
			<p className="mt-0.5 text-[13px] text-muted-foreground">
				One tap. It is counted, and not kept with your account.
			</p>
			<div className="mt-3 flex flex-wrap gap-2">
				{PLACES.map(([place, label]) => (
					<button
						key={place}
						type="button"
						onClick={() => answer(place)}
						className={`${PILL} bg-secondary text-foreground hover:bg-secondary/70`}
					>
						{label}
					</button>
				))}
				<button
					type="button"
					onClick={() => {
						remember();
						setState("gone");
					}}
					className={`${PILL} text-muted-foreground hover:text-foreground`}
				>
					Skip
				</button>
			</div>
		</Panel>
	);
}
