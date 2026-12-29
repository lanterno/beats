/**
 * Trigger an authenticated file download.
 *
 * `<a href>` won't carry the JWT Bearer token the rest of the API uses,
 * so we fetch the response into a Blob, build a temporary object URL,
 * and click() a dynamic anchor. A refusal throws the API's own error
 * (`apiErrorFrom`), so a caller's toast can say why — and an expired
 * session signs out, as on every other call. The caller names the file:
 * a cross-origin response's Content-Disposition is not readable here.
 *
 * `saveFile` is the same last step for text the page wrote itself: no
 * request, so nothing to refuse.
 */
import { apiErrorFrom } from "@/shared/api";
import { config } from "@/shared/config";
import { sessionToken } from "@/shared/session";

function save(blob: Blob, filename: string): void {
	const a = document.createElement("a");
	a.href = URL.createObjectURL(blob);
	a.download = filename;
	a.click();
	URL.revokeObjectURL(a.href);
}

export async function downloadFile(path: string, filename: string): Promise<void> {
	const token = sessionToken();
	const res = await fetch(`${config.apiBaseUrl}${path}`, {
		headers: token ? { Authorization: `Bearer ${token}` } : {},
	});
	if (!res.ok) throw await apiErrorFrom(res, token);
	save(await res.blob(), filename);
}

/** Save `text` as a file named `filename`, of MIME type `type`. */
export function saveFile(text: string, filename: string, type: string): void {
	save(new Blob([text], { type }), filename);
}
