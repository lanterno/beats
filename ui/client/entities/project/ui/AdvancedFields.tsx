/**
 * Advanced project fields — category, GitHub repo, and autostart_repos.
 * Surface inside the ProjectForm behind a disclosure so the default form
 * stays tight; the Advanced disclosure is where these "previously
 * invisible" backend fields finally become editable from the UI.
 *
 * P1.2b of the project-management revamp.
 */

import { GitBranch, Plus, Trash2 } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import { APP_NAME } from "@/shared/config";

export interface AdvancedFieldsValues {
	category: string;
	githubRepo: string;
	autostartRepos: string[];
}

export interface AdvancedFieldsProps {
	values: AdvancedFieldsValues;
	onChange: (next: AdvancedFieldsValues) => void;
	/** Pre-existing category strings to seed the combobox. */
	categorySuggestions?: string[];
	/** Whether the user has GitHub OAuth connected — surfaces a hint if not. */
	githubConnected?: boolean;
	/** When the parent form opens with focus targeting an Advanced field
	 *  (only 'githubRepo' for now), autofocus that input on mount. */
	autoFocusField?: "githubRepo";
	/** A refused save's messages for these fields, shown beside their inputs. */
	errors?: { category?: string; githubRepo?: string; autostartRepos?: string };
	/**
	 * The category and GitHub repo are an organisation's, not the member's
	 * (docs/organisations.md): shown, not edited. The autostart paths stay
	 * the member's own.
	 */
	locked?: boolean;
}

// Loose owner/repo match: word chars, dots, hyphens, exactly one slash.
const GITHUB_REPO_RE = /^[A-Za-z0-9._-]+\/[A-Za-z0-9._-]+$/;

/**
 * True iff the input is empty (no validation needed) OR matches owner/repo
 * shape. Empty is allowed because the field is optional.
 */
export function isValidGithubRepo(input: string): boolean {
	const trimmed = input.trim();
	if (trimmed === "") return true;
	return GITHUB_REPO_RE.test(trimmed);
}

const inputCls =
	"w-full rounded-xl bg-secondary py-2 px-3 text-base text-foreground placeholder:text-muted-foreground focus:outline-hidden focus:ring-[3px] focus:ring-accent aria-invalid:ring-2 aria-invalid:ring-destructive/60 disabled:opacity-60 disabled:cursor-not-allowed";
const labelCls =
	"block font-body text-[10.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground mb-1.5";

let rowIdCounter = 0;
function newRowId(): string {
	rowIdCounter += 1;
	return `autostart-row-${rowIdCounter}`;
}

export function AdvancedFields({
	values,
	onChange,
	categorySuggestions,
	githubConnected,
	autoFocusField,
	errors = {},
	locked = false,
}: AdvancedFieldsProps) {
	const catListId = useId();
	const repoInvalid = Boolean(errors.githubRepo) || !isValidGithubRepo(values.githubRepo);

	const suggestions = useMemo(
		() => [...new Set(categorySuggestions ?? [])].sort((a, b) => a.localeCompare(b)),
		[categorySuggestions],
	);

	const set = <K extends keyof AdvancedFieldsValues>(k: K, v: AdvancedFieldsValues[K]) =>
		onChange({ ...values, [k]: v });

	// FF.4: stable per-row ids so React keys autostart rows by identity
	// instead of index. Deleting a middle row was unmounting the trailing
	// input and dropping any focus / in-progress IME composition on it,
	// because the array shift reused the lower index for a different value.
	const [autostartIds, setAutostartIds] = useState<string[]>(() =>
		values.autostartRepos.map(() => newRowId()),
	);

	// Re-sync ids if the value length changes from outside this component
	// (e.g., a parent resets the form). Best-effort — if a caller reorders
	// the array, ids and values will be misaligned, but no caller does that.
	useEffect(() => {
		if (autostartIds.length === values.autostartRepos.length) return;
		setAutostartIds((prev) => {
			const next = prev.slice(0, values.autostartRepos.length);
			while (next.length < values.autostartRepos.length) next.push(newRowId());
			return next;
		});
	}, [values.autostartRepos.length, autostartIds.length]);

	const setRepo = (i: number, v: string) => {
		const next = values.autostartRepos.slice();
		next[i] = v;
		set("autostartRepos", next);
	};

	const removeRepo = (i: number) => {
		const next = values.autostartRepos.slice();
		next.splice(i, 1);
		setAutostartIds((prev) => {
			const out = prev.slice();
			out.splice(i, 1);
			return out;
		});
		set("autostartRepos", next);
	};

	const addRepo = () => {
		setAutostartIds((prev) => [...prev, newRowId()]);
		set("autostartRepos", [...values.autostartRepos, ""]);
	};

	return (
		<div className="space-y-4">
			<div>
				<label htmlFor="project-form-category" className={labelCls}>
					Category
				</label>
				<input
					id="project-form-category"
					value={values.category}
					onChange={(e) => set("category", e.target.value)}
					disabled={locked}
					list={catListId}
					placeholder="coding, design, writing…"
					aria-invalid={errors.category ? true : undefined}
					aria-describedby={errors.category ? "project-form-category-error" : undefined}
					className={inputCls}
				/>
				<datalist id={catListId}>
					{suggestions.map((s) => (
						<option key={s} value={s} />
					))}
				</datalist>
				{errors.category ? (
					<p id="project-form-category-error" className="text-[11px] text-destructive mt-1">
						{errors.category}
					</p>
				) : (
					<p className="text-[11px] text-muted-foreground/60 mt-1">
						Used by the daemon's flow-score category-fit matcher.
					</p>
				)}
			</div>

			<div>
				<label htmlFor="project-form-github-repo" className={labelCls}>
					GitHub repo
				</label>
				<div className="flex items-center gap-2">
					<GitBranch className="w-4 h-4 text-muted-foreground/70 shrink-0" aria-hidden="true" />
					<input
						id="project-form-github-repo"
						value={values.githubRepo}
						onChange={(e) => set("githubRepo", e.target.value)}
						disabled={locked}
						placeholder="owner/repo"
						autoFocus={autoFocusField === "githubRepo"}
						aria-invalid={repoInvalid}
						aria-describedby={
							repoInvalid
								? "project-form-github-repo-error"
								: githubConnected === false
									? "project-form-github-repo-hint"
									: undefined
						}
						className={inputCls}
					/>
				</div>
				{repoInvalid && (
					<p
						id="project-form-github-repo-error"
						role="alert"
						className="text-[11px] text-destructive mt-1"
					>
						{errors.githubRepo ?? (
							<>
								Use the <code>owner/repo</code> format (e.g. <code>lanterno/beats</code>).
							</>
						)}
					</p>
				)}
				{!repoInvalid && githubConnected === false && (
					<p
						id="project-form-github-repo-hint"
						className="text-[11px] text-muted-foreground/70 mt-1"
					>
						Connect GitHub in Settings to populate commit counts for this project.
					</p>
				)}
			</div>

			<div>
				<span id="project-form-autostart-label" className={labelCls}>
					Folders on your computer
				</span>
				<p id="project-form-autostart-hint" className="text-[11px] text-muted-foreground/60 mb-2">
					After eight focused minutes in one of them in VS Code, with the {APP_NAME} extension and
					no timer running, the daemon can offer you one for this project. Only on Mac and Windows
					for now. It never starts a timer by itself.
				</p>
				{/* biome-ignore lint/a11y/useSemanticElements: <fieldset> is the rule's suggestion, but these group chart bars and filter chips rather than form controls, and fieldset's UA min-inline-size breaks the flex row. role="group" with an accessible name is the correct ARIA here. */}
				<div
					className="space-y-1.5"
					role="group"
					aria-labelledby="project-form-autostart-label"
					aria-describedby={
						errors.autostartRepos
							? "project-form-autostart-hint project-form-autostart-error"
							: "project-form-autostart-hint"
					}
				>
					{values.autostartRepos.map((repo, i) => (
						<div key={autostartIds[i] ?? `tail-${i}`} className="flex items-center gap-2">
							<input
								value={repo}
								onChange={(e) => setRepo(i, e.target.value)}
								placeholder="/Users/me/code/beats"
								aria-label={`Folder ${i + 1}`}
								className={`${inputCls} font-mono text-sm`}
							/>
							<button
								type="button"
								onClick={() => removeRepo(i)}
								aria-label={`Remove folder ${i + 1}`}
								className="p-2 rounded-full text-muted-foreground/60 hover:text-destructive-ink hover:bg-secondary transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-accent/40"
							>
								<Trash2 className="w-4 h-4" />
							</button>
						</div>
					))}
					<button
						type="button"
						onClick={addRepo}
						className="inline-flex items-center gap-1.5 text-xs text-accent-ink hover:underline focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-accent/40 rounded-full"
					>
						<Plus className="w-3.5 h-3.5" />
						{values.autostartRepos.length === 0 ? "Add a folder" : "Add another"}
					</button>
				</div>
				{errors.autostartRepos && (
					<p id="project-form-autostart-error" className="text-[11px] text-destructive mt-1">
						{errors.autostartRepos}
					</p>
				)}
			</div>
		</div>
	);
}
