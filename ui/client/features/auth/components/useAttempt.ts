import { useState } from "react";
import { describeError } from "@/shared/api";

/** One call at a time, with what went wrong kept to be shown beside it (`Failure`). */
export function useAttempt() {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const attempt = async (what: () => Promise<unknown>) => {
		if (busy) return;
		setBusy(true);
		setError(null);
		try {
			await what();
		} catch (err) {
			setError(describeError(err, "That did not work. Try again."));
		} finally {
			setBusy(false);
		}
	};
	return { busy, error, attempt };
}
