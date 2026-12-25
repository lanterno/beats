/**
 * Fitbit and Oura, which can't be connected any more.
 *
 * Fitbit closed the service on 30 October 2026 and Oura ended the tokens it was
 * connected with. Somebody who connected one before still has a token kept here,
 * so they are told and can remove it; nobody else sees anything.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Heart } from "lucide-react";
import { toast } from "sonner";
import { del, describeError, get } from "@/shared/api";
import { APP_NAME } from "@/shared/config";
import { Button, Panel } from "@/shared/ui";
import { DANGER_HOVER, HEADING, HEADING_ICON, LEAD } from "./styles";

const CLOSED = {
	fitbit: {
		title: "Fitbit",
		why: "Fitbit closed the service this connected to on 30 October 2026.",
	},
	oura: { title: "Oura", why: "Oura ended the access tokens this connected with." },
};

export function ClosedServiceSection({ service }: { service: keyof typeof CLOSED }) {
	const { title, why } = CLOSED[service];
	const queryClient = useQueryClient();
	const queryKey = ["integration", service, "status"];

	const status = useQuery({
		queryKey,
		queryFn: () => get<{ connected: boolean }>(`/api/${service}/status`),
		staleTime: 30_000,
	});

	const remove = useMutation({
		mutationFn: () => del(`/api/${service}/disconnect`),
		onSuccess: () => {
			toast.success(`${title} removed`);
			return queryClient.invalidateQueries({ queryKey });
		},
		onError: (err) => toast.error(describeError(err, `Failed to remove ${title}`)),
	});

	if (!status.data?.connected) return null;

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<Heart className={HEADING_ICON} />
				{title}
			</h2>
			<Panel padding="p-5" className="space-y-3">
				<p className={LEAD}>
					{why} {APP_NAME} never read anything from it. The access you gave is still kept here until
					you remove it.
				</p>
				<Button
					variant="secondary"
					size="sm"
					onClick={() => remove.mutate()}
					disabled={remove.isPending}
					className={DANGER_HOVER}
				>
					{remove.isPending ? "Removing…" : `Remove ${title}`}
				</Button>
			</Panel>
		</section>
	);
}
