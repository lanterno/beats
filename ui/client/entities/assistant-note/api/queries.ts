/**
 * Assistant note TanStack Query hooks. The notes come from elsewhere, so each
 * of these is read again on coming back to the tab.
 */
import {
	keepPreviousData,
	useInfiniteQuery,
	useMutation,
	useQuery,
	useQueryClient,
} from "@tanstack/react-query";
import { assistantNotesRootKey } from "@/shared/api";
import { type AssistantNote, notesBySession } from "../model";
import { deleteAssistantNote, fetchAssistantNotes, fetchNotesOnSessions } from "./assistantNoteApi";

const assistantNoteKeys = {
	all: assistantNotesRootKey,
	project: (projectId?: string) => [...assistantNoteKeys.all, "project", projectId] as const,
	outOfReach: () => [...assistantNoteKeys.all, "out-of-reach"] as const,
	sessions: (ids: string[]) => [...assistantNoteKeys.all, "sessions", ids] as const,
};

export interface AssistantNotes {
	/** Newest first; empty while none is read, and when none can be. */
	notes: AssistantNote[];
	hasMore: boolean;
	loadMore: () => void;
	loadingMore: boolean;
}

const NONE: AssistantNote[] = [];

function useNotePages(
	queryKey: readonly unknown[],
	filter: Record<string, string>,
	enabled: boolean,
): AssistantNotes {
	const { data, hasNextPage, fetchNextPage, isFetching, isFetchingNextPage } = useInfiniteQuery({
		queryKey,
		queryFn: ({ pageParam }) => fetchAssistantNotes(new URLSearchParams(filter), pageParam),
		initialPageParam: null as string | null,
		getNextPageParam: (last) => last.nextBefore,
		select: ({ pages }) => pages.flatMap((page) => page.notes),
		enabled,
		staleTime: 0,
		refetchOnWindowFocus: true,
	});
	return {
		notes: data ?? NONE,
		hasMore: hasNextPage,
		loadMore: () => {
			if (!isFetching) fetchNextPage();
		},
		loadingMore: isFetchingNextPage,
	};
}

/** The notes on a project and its sessions, a page at a time. */
export function useProjectNotes(projectId: string | undefined): AssistantNotes {
	return useNotePages(
		assistantNoteKeys.project(projectId),
		{ project_id: projectId ?? "" },
		projectId !== undefined,
	);
}

/**
 * The notes on projects the person has left. No page shows those projects any
 * more, so this is the one place these can be read and deleted.
 */
export function useNotesOutOfReach(): AssistantNotes {
	return useNotePages(assistantNoteKeys.outOfReach(), { out_of_reach: "true" }, true);
}

const NO_NOTES: ReadonlyMap<string, AssistantNote[]> = new Map();

/**
 * The notes on the sessions a page shows, by session: one read for them all,
 * never one per session. While another week's are read the last one's stay,
 * which are on none of its sessions.
 */
export function useSessionNotes(
	sessionIds: readonly string[],
): ReadonlyMap<string, AssistantNote[]> {
	const ids = [...new Set(sessionIds)].sort();
	const { data } = useQuery({
		queryKey: assistantNoteKeys.sessions(ids),
		queryFn: () => fetchNotesOnSessions(ids),
		select: notesBySession,
		enabled: ids.length > 0,
		placeholderData: keepPreviousData,
		staleTime: 0,
		refetchOnWindowFocus: true,
	});
	return data ?? NO_NOTES;
}

export function useDeleteAssistantNote() {
	const queryClient = useQueryClient();
	return useMutation({
		mutationFn: deleteAssistantNote,
		onSuccess: () => queryClient.invalidateQueries({ queryKey: assistantNoteKeys.all }),
	});
}
