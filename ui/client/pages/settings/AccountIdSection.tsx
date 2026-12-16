import { IdCard } from "lucide-react";
import { sessionAccountId } from "@/shared/session";
import { Panel } from "@/shared/ui";
import { CodeBlock } from "./CodeBlock";
import { HEADING, HEADING_ICON, LEAD } from "./styles";

/**
 * The account's id, for a mail about the account: two accounts can carry one
 * address, and then the address it came from does not say which is meant
 * (docs/account-controls.md § Addresses).
 */
export function AccountIdSection() {
	const id = sessionAccountId();
	if (!id) return null;
	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<IdCard className={HEADING_ICON} />
				Your account's id
			</h2>
			<Panel padding="p-5" className="space-y-3">
				<p className={LEAD}>
					Give it when you write about your account, to have it deleted for example. It says which
					account is yours if another one was made with the same address. It signs nobody in.
				</p>
				<CodeBlock label="Account id" code={id} />
			</Panel>
		</section>
	);
}
