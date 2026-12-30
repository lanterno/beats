/**
 * Application Root Component
 * Sets up providers and routing with auth protection.
 */
import "../global.css";

import { useEffect, useRef } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from "react-router";
import { holdsSession, initializeAuth, useAuth } from "@/features/auth";
import AssistantRequestPage from "@/pages/assistant-request";
import Clients from "@/pages/clients";
import Coach from "@/pages/coach/Coach";
import ConnectAssistantPage from "@/pages/connect-assistant";
import ConnectBrowserPage from "@/pages/connect-browser";
import HomePage from "@/pages/homepage/HomePage";
import Index from "@/pages/index";
import Insights from "@/pages/insights";
import Digests from "@/pages/insights/Digests";
import MonthlyRetrospective from "@/pages/insights/MonthlyRetrospective";
import YearInReview from "@/pages/insights/YearInReview";
import { OrganisationMonthSheets, OwnMonthSheet } from "@/pages/month-sheet";
import NotFound from "@/pages/not-found";
import Organisations from "@/pages/organisations";
import ArchivePage from "@/pages/organisations/ArchivePage";
import JoinPage from "@/pages/organisations/JoinPage";
import Organisation from "@/pages/organisations/Organisation";
import Record from "@/pages/organisations/Record";
import Visible from "@/pages/organisations/Visible";
import PlanPage from "@/pages/plan";
import ProjectDetails from "@/pages/project-details";
import ProjectsIndex from "@/pages/projects-index";
import Report from "@/pages/report";
import Settings from "@/pages/settings";
import SignIn from "@/pages/sign-in";
import SsoCallback from "@/pages/sso-callback";
import { Status } from "@/pages/status/Status";
import { config } from "@/shared/config";
import { leaveLanding, rememberReturnTo, takeReturnTo, useSuspensionNotice } from "@/shared/lib";
import { sessionAccountId } from "@/shared/session";
import { Toaster, TooltipProvider } from "@/shared/ui";
import { StatusBanner } from "@/shared/ui/status-banner";
import { ErrorBoundary } from "./ErrorBoundary";
import { Layout } from "./Layout";
import { QueryProvider } from "./providers";
import { newReleaseWaiting } from "./release";

/**
 * The account is suspended: the API's own sentence, full-page, instead of the
 * app (docs/account-controls.md). It names the address to write to; the
 * session has already ended, the sync engine has stopped, and every queued
 * write waits under its own account. A reload starts from the login screen —
 * where a suspended sign-in is refused with the same sentence.
 */
function SuspendedNotice({ detail }: { detail: string }) {
	return (
		<div className="min-h-screen bg-background flex items-center justify-center p-6">
			<div className="max-w-md text-center space-y-4">
				<h1 className="text-xl font-heading font-bold">Account suspended</h1>
				<p className="text-muted-foreground">{detail}</p>
				<p className="text-muted-foreground text-sm">
					Nothing you tracked has been deleted, and anything saved on this device waits here.
				</p>
			</div>
		</div>
	);
}

/**
 * A page that needs a session: whoever has none signs in first.
 */
function ProtectedRoute({ children }: { children: React.ReactNode }) {
	const { isAuthenticated, isLoading } = useAuth();
	const location = useLocation();
	const account = useRef<string | null>(null);

	useEffect(() => {
		if (isAuthenticated) account.current = sessionAccountId();
	}, [isAuthenticated]);

	if (isLoading) {
		return (
			<div className="min-h-screen bg-background flex items-center justify-center">
				<div className="text-muted-foreground">Loading...</div>
			</div>
		);
	}

	if (!isAuthenticated) {
		// Kept for after sign-in: an invite URL or a project link opened while
		// signed out must not be lost while they sign in.
		rememberReturnTo(location.pathname + location.search + location.hash, account.current);
		return <Navigate to="/sign-in" replace />;
	}

	return <>{children}</>;
}

/**
 * Public-or-dashboard route: shows homepage if logged out, dashboard if logged in, but for
 * an address that names a section of the homepage, such as `/#pricing` from a page beside it:
 * whoever follows that wants to read it, signed in or not.
 * A copy somebody runs themselves has no use for a page that sells lifepete.com, so it
 * opens on signing in. It is the build whose API is on its own origin (ui/Dockerfile).
 */
function HomeOrDashboard() {
	const { isAuthenticated, isLoading } = useAuth();
	const navigate = useNavigate();
	const left = useRef(false);
	const ownCopy = config.apiBaseUrl === "";
	const reading = useLocation().hash.length > 1 && !ownCopy;

	// Signed in, on arrival or in another tab since: on to where the visitor was
	// going, else the dashboard, leaving the landing page's analytics behind
	// (leaveLanding says why it matters how). Once only: the return path is
	// taken as it is read, and a second pass would land on /app instead.
	useEffect(() => {
		if (isLoading || !isAuthenticated || reading || left.current) return;
		left.current = true;
		leaveLanding(takeReturnTo() ?? "/app", navigate);
	}, [isLoading, isAuthenticated, reading, navigate]);

	// Whoever holds no session reads the page at once: it is in the HTML already where the
	// deploy wrote it there (scripts/prerender-home.mjs), and "Loading..." would blank it.
	if (!reading && (isAuthenticated || (isLoading && (ownCopy || holdsSession())))) {
		return (
			<div className="min-h-screen bg-background flex items-center justify-center">
				<div className="text-muted-foreground">Loading...</div>
			</div>
		);
	}

	return ownCopy ? <Navigate to="/sign-in" replace /> : <HomePage />;
}

/** A page outside the shell, with the status banner over it (docs/status-page.md). */
function Public({ children }: { children: React.ReactNode }) {
	return (
		<>
			{children}
			<StatusBanner floating />
		</>
	);
}

/**
 * Loads the new release, when one has taken control while this page was open,
 * as the visitor moves to another page: never at once, which would throw away
 * whatever is half-typed (app/release.ts). Nor on the way to signing in, where a
 * session that ended leads by itself: a stop pressed as it did may still be on its
 * way, and what is said of it would go with the page.
 */
function LoadNewReleaseOnNavigation() {
	const { pathname } = useLocation();
	useEffect(() => {
		if (pathname !== "/sign-in" && newReleaseWaiting()) window.location.reload();
	}, [pathname]);
	return null;
}

function AuthInitializer({ children }: { children: React.ReactNode }) {
	useEffect(() => {
		initializeAuth();
	}, []);

	return <>{children}</>;
}

/** `router` is the browser's, but for the home page written at build time (prerender.tsx). */
export function App({ router: Router = BrowserRouter }: { router?: typeof BrowserRouter }) {
	const suspended = useSuspensionNotice();
	if (suspended !== null) {
		return (
			<ErrorBoundary>
				<SuspendedNotice detail={suspended} />
			</ErrorBoundary>
		);
	}
	return (
		<ErrorBoundary>
			<QueryProvider>
				<TooltipProvider>
					<Toaster />
					<AuthInitializer>
						<Router>
							<LoadNewReleaseOnNavigation />
							<Routes>
								{/* Public routes */}
								<Route
									path="/"
									element={
										<Public>
											<HomeOrDashboard />
										</Public>
									}
								/>
								<Route
									path="/sign-in"
									element={
										<Public>
											<SignIn />
										</Public>
									}
								/>
								{/* Where sign-in providers send the browser back, each to its
								    own: public, since a sign-in arrives before there is a session. */}
								<Route
									path="/auth/callback/:provider?"
									element={
										<Public>
											<SsoCallback />
										</Public>
									}
								/>
								{/* A report link (docs/billing.md, phase 1c): a client opens it
								    with no account, so it sits outside ProtectedRoute and
								    outside Layout — there is nothing here to navigate to. */}
								<Route
									path="/r/:token?"
									element={
										<Public>
											<Report />
										</Public>
									}
								/>
								{/* The status page (docs/status-page.md): public, and only where a
								    deployment names its status file. */}
								{config.statusUrl ? <Route path="/status" element={<Status />} /> : null}
								{/* A month to print (docs/work-contracts.md): behind the session but
								    outside Layout, so the page is the paper and nothing else. */}
								<Route
									path="/project/:projectId/month"
									element={
										<ProtectedRoute>
											<OwnMonthSheet />
										</ProtectedRoute>
									}
								/>
								<Route
									path="/organisations/:id/record/month"
									element={
										<ProtectedRoute>
											<OrganisationMonthSheets of="record" />
										</ProtectedRoute>
									}
								/>
								<Route
									path="/organisations/:id/visible/month"
									element={
										<ProtectedRoute>
											<OrganisationMonthSheets of="visible" />
										</ProtectedRoute>
									}
								/>
								{/* Protected routes with persistent layout */}
								<Route
									element={
										<ProtectedRoute>
											<Layout />
										</ProtectedRoute>
									}
								>
									<Route path="/app" element={<Index />} />
									<Route path="/insights" element={<Insights />} />
									<Route path="/insights/digests" element={<Digests />} />
									<Route path="/insights/month/:yearMonth" element={<MonthlyRetrospective />} />
									<Route path="/insights/year/:year" element={<YearInReview />} />
									<Route path="/projects" element={<ProjectsIndex />} />
									<Route path="/project/:projectId" element={<ProjectDetails />} />
									<Route path="/clients" element={<Clients />} />
									<Route path="/organisations" element={<Organisations />} />
									<Route path="/organisations/join/:token?" element={<JoinPage />} />
									<Route path="/organisations/:id" element={<Organisation />} />
									<Route path="/organisations/:id/record" element={<Record />} />
									<Route path="/organisations/:id/visible" element={<Visible />} />
									<Route path="/organisations/:id/archive" element={<ArchivePage />} />
									<Route path="/plan" element={<PlanPage />} />
									<Route path="/coach" element={<Coach />} />
									<Route path="/settings" element={<Settings />} />
									{/* Where an assistant sends the person to approve a change (docs/mcp.md). */}
									<Route path="/assistant-requests/:id" element={<AssistantRequestPage />} />
									{/* Where an assistant that signs in sends the person to let it in: the
									    authorization endpoint the API names (CONSENT_PAGE in auth/oauth.py). */}
									<Route path="/connect-assistant" element={<ConnectAssistantPage />} />
									{/* Where the browser extension sends the person to connect it. */}
									<Route path="/connect-browser" element={<ConnectBrowserPage />} />
								</Route>

								{/* Fallback */}
								<Route
									path="*"
									element={
										<Public>
											<NotFound />
										</Public>
									}
								/>
							</Routes>
						</Router>
					</AuthInitializer>
				</TooltipProvider>
			</QueryProvider>
		</ErrorBoundary>
	);
}
