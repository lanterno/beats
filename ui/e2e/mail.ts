import { type APIRequestContext, expect } from "@playwright/test";

/** The web address of the mail catcher, where the API under test sends to one. */
export const CATCHER = process.env.MAIL_CATCHER;

/** The text of the newest mail to an address, once `mails` of them have come. */
export async function newest(
	request: APIRequestContext,
	to: string,
	mails: number,
): Promise<string> {
	const search = `${CATCHER}/api/v1/search?query=to:${to}`;
	const read = async () => (await request.get(search)).json();
	await expect.poll(async () => (await read()).messages_count).toBe(mails);
	const { ID } = (await read()).messages[0];
	return (await (await request.get(`${CATCHER}/api/v1/message/${ID}`)).json()).Text;
}

/** The code in it. */
export const codeIn = (text: string): string => /\d{4} \d{4}/.exec(text)?.[0] ?? "";
