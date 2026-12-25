/**
 * What a panel shows of its read: the answer for as long as there has been
 * one, with when it came once a later try has failed; and that it failed only
 * when nothing ever came. So one lost try neither empties a panel nor takes
 * its buttons away, and a figure that stopped moving says so.
 */

import type { UseQueryResult } from "@tanstack/react-query";
import { type ReactNode, useRef } from "react";
import { minuteOf } from "@/shared/lib/format";
import { Failed, Loading } from "@/shared/ui";

/** Whether an answer is older than the last try, which failed. */
export const isOld = (query: Pick<UseQueryResult, "dataUpdatedAt" | "errorUpdatedAt">): boolean =>
	query.errorUpdatedAt > query.dataUpdatedAt;

/** That what stands here is from before the last try, and from when; nothing while it is not. */
export function AsOf({
	of: query,
}: {
	of: Pick<UseQueryResult, "dataUpdatedAt" | "errorUpdatedAt">;
}) {
	return isOld(query) ? (
		<p className="px-6 pb-5 text-[13px] text-ink-muted">
			As of {minuteOf(new Date(query.dataUpdatedAt).toISOString())} UTC. It has not answered since.
		</p>
	) : null;
}

export function Answer<T>({
	of: query,
	children,
}: {
	of: UseQueryResult<T>;
	children: (data: T) => ReactNode;
}) {
	// While a first read is tried again it is no error to TanStack, but still
	// one to the reader: the panel keeps saying so rather than blink.
	const last = useRef<unknown>(null);
	if (query.error) last.current = query.error;

	if (query.data !== undefined) {
		return (
			<>
				{children(query.data)}
				<AsOf of={query} />
			</>
		);
	}
	if (query.errorUpdatedAt > 0) {
		return (
			<Failed
				bare
				error={last.current}
				onRetry={() => query.refetch()}
				retrying={query.isFetching}
			/>
		);
	}
	return <Loading />;
}
