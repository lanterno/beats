import { Cpu } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { useFreshSignIn } from "@/features/auth";
import { del, describeError, get, post } from "@/shared/api";
import { APP_NAME, config, isLoopbackUrl, publicApiBase } from "@/shared/config";
import { cn, formatDate } from "@/shared/lib";
import { Button, Panel } from "@/shared/ui";
import { pairCommand } from "./pairCommand";
import { pairingQrPayload } from "./pairingQr";
import { DANGER_HOVER, HEADING, HEADING_ICON, LABEL, LEAD, LINKISH } from "./styles";

export interface DeviceRegistrationInfo {
	id: string;
	device_id: string;
	device_name: string | null;
	/** Which app it is; not sent by an older API, null where it never said. */
	app?: string | null;
	created_at: string;
	last_seen: string | null;
}

/** A code on screen, and the wall-clock moment it stops being any use. */
interface PairingCode {
	code: string;
	expiresInSeconds: number;
	/** `Date.now()` milliseconds at which the code is cleared. */
	deadline: number;
}

const APPS: Record<string, string> = {
	beatsd: "daemon",
	companion: "phone or Mac app",
	browser_extension: "browser extension",
	wall_clock: "wall clock",
};

/** From HomebrewFormula/README.md. */
const INSTALL = [
	"brew tap lanterno/beats https://github.com/lanterno/beats",
	"brew trust --formula lanterno/beats/beatsd",
	"brew install beatsd",
].join("\n");

const RELEASES = "https://github.com/lanterno/beats/releases/latest";

/** Lines for a terminal, and a button that copies them. */
function Paste({ lines, what }: { lines: string; what: string }) {
	const copy = async () => {
		try {
			await navigator.clipboard.writeText(lines);
			toast.success("Copied");
		} catch {
			toast.error("Couldn't copy. Select the text instead.");
		}
	};
	return (
		<div className="flex items-start gap-2 rounded-xl bg-secondary p-3">
			<pre className="flex-1 min-w-0 font-code text-[12px] leading-relaxed text-foreground whitespace-pre-wrap wrap-anywhere">
				{lines}
			</pre>
			<Button variant="secondary" size="sm" onClick={copy} aria-label={`Copy ${what}`}>
				Copy
			</Button>
		</div>
	);
}

function expiryLine(seconds: number): string {
	const minutes = Math.max(1, Math.round(seconds / 60));
	return `Expires in ${minutes} ${minutes === 1 ? "minute" : "minutes"}. One-time use.`;
}

export function DaemonSection() {
	const [pairing, setPairing] = useState<PairingCode | null>(null);
	const [loading, setLoading] = useState(false);
	const [devices, setDevices] = useState<DeviceRegistrationInfo[]>([]);
	const [revoking, setRevoking] = useState<string | null>(null);
	const { freshly, confirmDialog } = useFreshSignIn(
		"A paired device stays paired when you sign out everywhere, so pairing one needs a recent sign-in.",
	);

	const fetchDevices = useCallback(async () => {
		try {
			const data = await get<DeviceRegistrationInfo[]>("/api/device/registrations");
			setDevices(data);
		} catch {
			// Silently ignore — devices list is non-critical
		}
	}, []);

	useEffect(() => {
		fetchDevices();
	}, [fetchDevices]);

	// Clear the code once its deadline passes. The interval alone is not
	// enough: browsers throttle it in a hidden tab and it stalls while the
	// machine sleeps, so the deadline is checked again when the tab comes
	// back. The deadline is wall-clock, not a countdown, for the same reason.
	useEffect(() => {
		if (!pairing) return;
		const { deadline } = pairing;
		const clearIfExpired = () => {
			if (Date.now() >= deadline) setPairing(null);
		};
		const interval = window.setInterval(clearIfExpired, 1000);
		document.addEventListener("visibilitychange", clearIfExpired);
		window.addEventListener("focus", clearIfExpired);
		return () => {
			window.clearInterval(interval);
			document.removeEventListener("visibilitychange", clearIfExpired);
			window.removeEventListener("focus", clearIfExpired);
		};
	}, [pairing]);

	const handleGenerateCode = async () => {
		setLoading(true);
		try {
			const made = await freshly(async () => {
				// Taken before the request, so the deadline falls on or before the
				// server's own expiry and the page never shows a code it has dropped.
				// And before this one: confirming it's you can take a while.
				const requestedAt = Date.now();
				const data = await post<{ code: string; expires_in_seconds: number }>(
					"/api/device/pair/code",
				);
				return { data, requestedAt };
			});
			if (!made) return;
			setPairing({
				code: made.data.code,
				expiresInSeconds: made.data.expires_in_seconds,
				deadline: made.requestedAt + made.data.expires_in_seconds * 1000,
			});
			toast.success("Pairing code generated");
		} catch (error) {
			toast.error(describeError(error, "Failed to generate pairing code"));
		} finally {
			setLoading(false);
		}
	};

	const handleRevoke = async (deviceId: string) => {
		setRevoking(deviceId);
		try {
			await del(`/api/device/registrations/${deviceId}`);
			setDevices((prev) => prev.filter((d) => d.device_id !== deviceId));
			toast.success("Device revoked");
		} catch {
			toast.error("Failed to revoke device");
		} finally {
			setRevoking(null);
		}
	};

	// What the QR tells the phone: the API as seen from outside this page, and
	// this web app. A loopback API means this machine, which the phone is not.
	const web = window.location.origin;
	const api = publicApiBase(config.apiBaseUrl, web);
	const phoneCanReach = !isLoopbackUrl(api);

	return (
		<section className="mb-8">
			<h2 className={HEADING}>
				<Cpu className={HEADING_ICON} />
				Daemon
			</h2>
			<Panel padding="p-5" className="space-y-4">
				<p className={LEAD}>
					Pair the <code className="font-code text-foreground">beatsd</code> daemon to this account
					for ambient flow tracking, or the companion on your phone. A code for either is made here.
				</p>
				{/* The stores' extension talks to lifepete.com alone, so a copy somebody runs says nothing. */}
				{config.docsUrl && (
					<p className={LEAD}>
						There is a{" "}
						<a href={`${config.docsUrl}/browser-timer.html`} className={LINKISH}>
							timer for Chrome and Firefox
						</a>{" "}
						too. It connects from its own settings, or with a code from here under “Type a code
						instead” there.
					</p>
				)}
				<details className="text-[12.5px]">
					<summary className={cn(LINKISH, "cursor-pointer")}>Install the daemon</summary>
					<div className="mt-2 space-y-2">
						<p className={LEAD}>On a Mac or Linux with Homebrew:</p>
						<Paste lines={INSTALL} what="the lines to install" />
						<p className={LEAD}>
							Without Homebrew, and for Windows:{" "}
							<a href={RELEASES} className={LINKISH}>
								the latest release
							</a>
							.
						</p>
					</div>
				</details>

				{pairing && (
					<div className="space-y-2">
						<p className={LEAD}>In a terminal, for the daemon:</p>
						<Paste lines={pairCommand(pairing.code, api, web)} what="the line to pair" />
						<p className={LEAD}>
							Then <code className="font-code text-foreground">brew services start beatsd</code>, or{" "}
							<code className="font-code text-foreground">beatsd run</code> to watch it work.
							{phoneCanReach && " For your phone, scan this with the companion:"}
						</p>
					</div>
				)}

				{pairing ? (
					<div className="flex flex-col sm:flex-row sm:items-center gap-4">
						{phoneCanReach ? (
							// Dark on white in both hours: ML Kit, which the companion
							// scans with, does not reliably read an inverted code.
							<div className="self-start shrink-0 rounded-2xl bg-white p-1">
								<QRCodeSVG
									value={pairingQrPayload({ code: pairing.code, api, web })}
									size={152}
									level="M"
									marginSize={4}
									bgColor="#ffffff"
									fgColor="#000000"
									title="Pairing QR code"
								/>
							</div>
						) : (
							<p className={cn(LEAD, "sm:max-w-[13rem]")}>
								Your phone can't reach {new URL(api).host}. To pair a phone by QR, open {APP_NAME}{" "}
								at its network address, or type the code.
							</p>
						)}
						<div className="space-y-2 min-w-0">
							<div className="font-code text-2xl tracking-[0.3em] text-foreground font-bold">
								{pairing.code}
							</div>
							<p className="text-[11px] font-medium text-muted-foreground">
								{expiryLine(pairing.expiresInSeconds)}
							</p>
							<p className="text-[11px] font-medium text-muted-foreground break-all">
								Points at {api}
							</p>
							<Button variant="secondary" size="sm" onClick={() => setPairing(null)}>
								Dismiss
							</Button>
						</div>
					</div>
				) : (
					<Button variant="secondary" size="sm" onClick={handleGenerateCode} disabled={loading}>
						{loading ? "Generating..." : "Pair new device"}
					</Button>
				)}

				{devices.length > 0 && (
					<div className="pt-1">
						<p className={cn(LABEL, "mb-1")}>Paired devices</p>
						{devices.map((d) => (
							<div
								key={d.device_id}
								className="flex items-center justify-between gap-3 py-2 text-[12.5px] border-t border-border"
							>
								<div className="min-w-0">
									<span className="text-foreground font-bold">
										{d.device_name || "Unnamed device"}
									</span>
									{d.app && APPS[d.app] && (
										<span className="text-muted-foreground ml-2">{APPS[d.app]}</span>
									)}
									{d.last_seen && (
										<span className="text-muted-foreground ml-2">
											last seen {formatDate(d.last_seen)}
										</span>
									)}
								</div>
								<Button
									variant="secondary"
									size="sm"
									onClick={() => handleRevoke(d.device_id)}
									disabled={revoking === d.device_id}
									className={cn("h-7 px-3 text-xs shrink-0", DANGER_HOVER)}
								>
									{revoking === d.device_id ? "Revoking..." : "Revoke"}
								</Button>
							</div>
						))}
					</div>
				)}
			</Panel>
			{confirmDialog}
		</section>
	);
}
