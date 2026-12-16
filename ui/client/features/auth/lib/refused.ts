import { ApiError } from "@/shared/api";

/** The API said no, as against an answer that never came or a fault of its own. */
export const wasRefused = (err: unknown) => err instanceof ApiError && err.statusCode < 500;

export const hasCode = (err: unknown, codes: string[]) =>
	err instanceof ApiError && err.code !== undefined && codes.includes(err.code);
