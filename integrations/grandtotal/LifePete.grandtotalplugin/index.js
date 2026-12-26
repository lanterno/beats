/*
	Billable sessions out of LifePete, for File > Import Time Entries.

	GrandTotal runs this file and takes the value of its last line: a list of
	entries, or a string, which it shows as a warning. `token`, `address` and
	`loadAll` are the settings in Info.plist. How it calls a plugin and what it
	gives one are in https://github.com/mediaatelier/GrandTotal-Plugins.
*/

var PAGES_AT_MOST = 1000;
var TRIES = 5;

function dayOf(date) {
	function two(n) {
		return (n < 10 ? "0" : "") + n;
	}
	return date.getFullYear() + "-" + two(date.getMonth() + 1) + "-" + two(date.getDate());
}

function firstDay() {
	if (loadAll) {
		return "2000-01-01";
	}
	var date = new Date();
	date.setFullYear(date.getFullYear() - 1);
	return dayOf(date);
}

// One answer of the API, or a string that says why there is none. A refusal comes
// from loadURL as {"grandtotal_error", "http_error", "server_error"}, the last being
// what the server said.
function ask(url) {
	for (var tried = 1; ; tried++) {
		var text = loadURL("GET", url, { Authorization: "Bearer " + token.trim() });
		if (!text) {
			return localize("LifePete did not answer. Check your internet connection and the server in this plugin's settings.");
		}
		var said;
		try {
			said = JSON.parse(text);
		} catch (error) {
			return localize("The server in this plugin's settings did not answer as LifePete does. If you run your own, it may need an update.");
		}
		if (said.sessions) {
			return said;
		}
		var status = Number(said.http_error);
		if (status === 429 && tried < TRIES) {
			// 60 requests a minute for a key.
			grandtotal.sleep(15);
			continue;
		}
		if (status === 401) {
			return localize("LifePete refused the API key. It may have expired or been revoked. Make a new one in LifePete under Settings → Integrations → API keys.");
		}
		if (status === 404) {
			return localize("The server in this plugin's settings did not answer as LifePete does. If you run your own, it may need an update.");
		}
		var refusal = said.server_error || said;
		return "LifePete: " + (refusal.detail || said.grandtotal_error || localize("LifePete did not answer. Check your internet connection and the server in this plugin's settings."));
	}
}

// The web app beside an API. On lifepete.com it has an address of its own.
function appOf(server) {
	return server === "https://api.lifepete.com" ? "https://lifepete.com" : server;
}

function entryOf(session, server) {
	var rate =
		session.rate_minor === null
			? Number(defaultRate) || 0 // GrandTotal's own, or none
			: session.rate_minor / Math.pow(10, session.minor_units);
	return {
		uid: "com.lifepete." + session.id,
		startDate: session.start,
		minutes: session.duration_seconds / 60,
		client: session.client_name,
		project: session.project_name,
		notes: session.note || "",
		cost: (rate * session.duration_seconds) / 3600,
		url: appOf(server) + "/project/" + session.project_id,
	};
}

function timeEntries() {
	if (!token || !token.trim()) {
		return localize("Enter your LifePete API key in this plugin's settings.");
	}
	var server = (address || "https://api.lifepete.com").trim().replace(/\/+$/, "");
	var list = server + "/api/v1/billing/sessions?start_date=" + firstDay();
	var entries = [];
	var cursor = null;
	for (var page = 0; page < PAGES_AT_MOST; page++) {
		var said = ask(list + (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""));
		if (typeof said === "string") {
			// Never a part of the list: a month would be billed short, and look whole.
			return said;
		}
		said.sessions.forEach(function (session) {
			if (session.billable) {
				entries.push(entryOf(session, server));
			}
		});
		cursor = said.next_cursor;
		if (!cursor) {
			return entries.length ? entries : localize("There are no billable sessions. A session is billable when its project is freelance and is billed to a client.");
		}
	}
	return localize("There are more sessions than this plugin can load.");
}

timeEntries();
