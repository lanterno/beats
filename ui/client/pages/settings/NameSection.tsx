import { useQuery, useQueryClient } from "@tanstack/react-query";
import { UserRound } from "lucide-react";
import { type SyntheticEvent, useState } from "react";
import { toast } from "sonner";
import { organisationKeys } from "@/entities/organisation";
import { displayNameQuery, setName, setUser, useAuth, waysInChanged } from "@/features/auth";
import { describeError } from "@/shared/api";
import { cn } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { FIELD, HEADING, HEADING_ICON, LEAD } from "./styles";

/**
 * What the person is called: to an organisation they are in, beside their address, and on
 * a month they print. A sign-up asks for it and lets it be left out, and an invitation is
 * often taken in a hurry, so this is where it is made good.
 */
export function NameSection() {
	const { data: stored } = useQuery(displayNameQuery());
	const cache = useQueryClient();
	const { user } = useAuth();
	// The stored name until it is typed over.
	const [typed, setTyped] = useState<string | null>(null);
	const [saving, setSaving] = useState(false);
	if (stored === undefined) return null;
	const name = (typed ?? stored).trim();

	const save = async (event: SyntheticEvent) => {
		event.preventDefault();
		setSaving(true);
		try {
			await setName(name);
			await Promise.all([
				waysInChanged(cache),
				cache.invalidateQueries({ queryKey: organisationKeys.all }),
			]);
			if (user) setUser({ ...user, displayName: name || null });
			setTyped(null);
			toast.success(name ? "Name saved" : "Name removed");
		} catch (error) {
			toast.error(describeError(error, "The name could not be saved."));
		} finally {
			setSaving(false);
		}
	};

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<UserRound className={HEADING_ICON} />
				Your name
			</h2>
			<Panel padding="p-5" className="space-y-3">
				<p className={LEAD}>
					It stands on a month you print, and an organisation you are in shows it to its members
					beside your address. Without one you go by your address.
				</p>
				<form onSubmit={save} className="flex flex-wrap gap-2">
					<input
						type="text"
						autoComplete="name"
						aria-label="Your name"
						value={typed ?? stored}
						onChange={(e) => setTyped(e.target.value)}
						maxLength={100}
						className={cn(FIELD, "flex-1")}
					/>
					<Button type="submit" size="sm" disabled={saving || name === stored}>
						{saving ? "Saving…" : "Save"}
					</Button>
				</form>
			</Panel>
		</section>
	);
}
