import { useEffect } from "react";
import { useLocation, useNavigate, useParams } from "react-router";

/**
 * The secret of a link somebody was sent: a report's (`/r#…`) or an invitation's
 * (`/organisations/join#…`). Behind the `#` the browser keeps it to itself, where a
 * path is read by whoever delivers the page (PRIVACY.md, *The website*).
 *
 * Links made before 2026-12-24 have it as the path's last part and go on working. The
 * address is put right as such a page opens, so a reload does not send it again.
 */
export function useLinkSecret(): string {
	const { token } = useParams<{ token: string }>();
	const { pathname, hash } = useLocation();
	const navigate = useNavigate();

	useEffect(() => {
		if (!token) return;
		const page = pathname.slice(0, pathname.lastIndexOf("/"));
		navigate({ pathname: page, hash: encodeURIComponent(token) }, { replace: true });
	}, [token, pathname, navigate]);

	if (token) return token;
	try {
		return decodeURIComponent(hash.slice(1));
	} catch {
		return "";
	}
}
