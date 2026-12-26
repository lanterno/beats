import { HOSTED_WEB } from "@/shared/config";

/** What to paste so that `beatsd` pairs with the server this page belongs to. */
export function pairCommand(code: string, api: string, web: string): string {
	if (web === HOSTED_WEB) return `beatsd pair ${code}`;
	const command = `beatsd pair ${code} --server ${api}`;
	return api === web ? command : `${command} --web ${web}`;
}
