/** An address no page has: a mistyped link, or a page that has moved. */

import { Page, Panel, Prose } from "@/shared/ui";

export function NotFound() {
	return (
		<Page title="There is no page here." back={{ to: "/", label: "Today" }}>
			<Panel>
				<Prose>
					The address may be mistyped, or the page may have moved. The menu has them all.
				</Prose>
			</Panel>
		</Page>
	);
}
