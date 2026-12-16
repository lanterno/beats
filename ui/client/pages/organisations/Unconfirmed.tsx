import { Chip } from "@/shared/ui";

/** Under somebody's address that anybody could have typed: they haven't shown it's theirs.
 * Under it and not beside the row's controls, which would leave no room for the name. */
export function Unconfirmed() {
	return <Chip className="mt-1">Address not confirmed</Chip>;
}
