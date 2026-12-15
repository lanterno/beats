import { useEffect, useRef } from "react";

/**
 * Finish connecting a service once it has sent the browser back: hands
 * `connectFn` what it sent, as a query string, and clears it from the URL.
 *
 * `state` is the API's own, from the address it sent the browser out with. It
 * says which account asked, so a link to a stranger's `code` connects nothing.
 */
export function useOAuthCallback(
	paramName: string,
	connectFn: (
		callback: string,
		opts: { onSuccess: () => void; onError: (err: unknown) => void },
	) => void,
	onSuccess: () => void,
	onError: (err: unknown) => void,
) {
	const onSuccessRef = useRef(onSuccess);
	const onErrorRef = useRef(onError);
	onSuccessRef.current = onSuccess;
	onErrorRef.current = onError;

	useEffect(() => {
		const params = new URLSearchParams(window.location.search);
		const code = params.get("code");
		if (params.get(paramName) !== "callback" || !code) return;
		const callback = new URLSearchParams({ code });
		const state = params.get("state");
		if (state) callback.set("state", state);
		connectFn(callback.toString(), {
			onSuccess: () => onSuccessRef.current(),
			onError: (err) => onErrorRef.current(err),
		});
		window.history.replaceState({}, "", window.location.pathname);
	}, [paramName, connectFn]);
}
