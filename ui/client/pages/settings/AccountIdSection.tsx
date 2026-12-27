import { IdCard } from "lucide-react";
import { CONTACT_EMAIL, config } from "@/shared/config";
import { sessionAccountId } from "@/shared/session";
import { CodeBlock, Panel } from "@/shared/ui";
import { HEADING, HEADING_ICON, LEAD, LINKISH } from "./styles";

/**
 * The account's id, for a mail about the account: two accounts can carry one
 * address, and then the address it came from does not say which is meant
 * (docs/account-controls.md § Addresses). On lifepete.com it also says how to have
 * the account deleted, in PRIVACY.md's words: a copy somebody runs has another
 * operator, and `docsUrl` is set on lifepete.com alone.
 */
export function AccountIdSection() {
	const id = sessionAccountId();
	if (!id) return null;
	const hosted = config.docsUrl !== "";
	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<IdCard className={HEADING_ICON} />
				{hosted ? "Your account's id, and deleting the account" : "Your account's id"}
			</h2>
			<Panel padding="p-5" className="space-y-3">
				<p className={LEAD}>
					Give it when you write about your account, to have it deleted for example. It says which
					account is yours if another one was made with the same address. It signs nobody in.
				</p>
				<CodeBlock label="Account id" code={id} />
				{hosted && (
					<>
						<p className={LEAD}>
							To delete your account, write to{" "}
							<a
								href={`mailto:${CONTACT_EMAIL}`}
								className="whitespace-nowrap font-bold text-accent-ink hover:underline"
							>
								{CONTACT_EMAIL}
							</a>{" "}
							from an address on it. The deletion runs seven days after it is queued, and your
							account is suspended for that week. Writing to the same address in that week stops it.
						</p>
						<p>
							<a
								href="/privacy.html#export-and-deletion"
								target="_blank"
								rel="noreferrer"
								className={LINKISH}
							>
								What is deleted, and what an organisation keeps
							</a>
						</p>
					</>
				)}
			</Panel>
		</section>
	);
}
