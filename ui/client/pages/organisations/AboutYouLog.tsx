/**
 * AboutYouLog — the organisation's audit entries about the caller, inside
 * "What Acme can see": what it holds includes what it did, so the member
 * reads those lines too — time entered for them, their contract written,
 * their months and days off decided, their role changed. The API returns
 * only entries whose subject is the caller, names the acting member rather
 * than giving an id, and leaves out any detail that is not theirs to read.
 * The latest few come first; "Show earlier" pages back by instant.
 */

import { useId } from "react";
import { describeMyAuditEvent, type MyAuditEvent, useMyAuditLog } from "@/entities/organisation";
import { describeError } from "@/shared/api";
import { formatDate, formatTime } from "@/shared/lib";
import { Button } from "@/shared/ui";
import { LABEL, LEAD, LINKISH, LIST } from "./styles";

export function AboutYouLog({
	organisationId,
	organisationName,
}: {
	organisationId: string;
	organisationName: string;
}) {
	const log = useMyAuditLog(organisationId);
	const events: MyAuditEvent[] = log.data?.pages.flat() ?? [];
	const headingId = useId();

	return (
		<div className="pt-3 mt-1 border-t border-border">
			<h3 id={headingId} className={LABEL}>
				What {organisationName} has done on your record
			</h3>
			{log.error ? (
				<p className={LEAD} role="alert">
					{describeError(log.error, "This log could not be read.")}{" "}
					<button
						type="button"
						onClick={() => void log.refetch()}
						disabled={log.isFetching}
						className={LINKISH}
					>
						{log.isFetching ? "Trying…" : "Try again"}
					</button>
				</p>
			) : !log.data ? (
				<p className={LEAD}>Loading…</p>
			) : events.length === 0 ? (
				<p className={LEAD}>Nothing in {organisationName}'s log is about you yet.</p>
			) : (
				<>
					<ul className={LIST} aria-labelledby={headingId}>
						{events.map((event, i) => {
							const words = describeMyAuditEvent(event, organisationName);
							return (
								<li key={`${event.at}-${event.event}-${i}`} className="py-2 text-[12.5px]">
									<p className="text-foreground">
										<span className="font-bold">
											{words.who} {words.what}
										</span>
										{words.project && (
											<span className="text-muted-foreground"> · {words.project}</span>
										)}
									</p>
									<p className="text-muted-foreground">
										<time dateTime={event.at}>
											{formatDate(event.at)}, {formatTime(event.at)}
										</time>
										{words.detail && <> · {words.detail}</>}
									</p>
								</li>
							);
						})}
					</ul>
					{log.hasNextPage && (
						<Button
							type="button"
							variant="secondary"
							size="sm"
							className="mt-2"
							onClick={() => void log.fetchNextPage()}
							disabled={log.isFetchingNextPage}
						>
							{log.isFetchingNextPage ? "Reading…" : "Show earlier"}
						</Button>
					)}
				</>
			)}
		</div>
	);
}
