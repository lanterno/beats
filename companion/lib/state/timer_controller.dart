import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/painting.dart';

import '../services/api_client.dart';
import '../services/offline_api.dart';
import '../services/paused_timer.dart';
import '../services/recent_projects.dart';
import '../services/sync_story.dart';
import '../ui/kit.dart';

/// One project, as every screen needs it.
class Project {
  final String id;
  final String name;
  final Color color;

  /// `day_job`, `freelance` or `side_project`.
  final String kind;
  final bool archived;
  final double? weeklyGoal;

  /// The organisation that owns the project, when it is not the person
  /// tracking on it (docs/organisations.md): its name marks the project
  /// wherever the kind is shown. Tracking on it is no different.
  final String? organisationName;

  /// The day from which the contract on another of the organisation's
  /// projects counts the hours on this one, null when none does or will
  /// (docs/organisations.md, decision 39).
  final DateTime? countedElsewhereFrom;

  const Project({
    required this.id,
    required this.name,
    required this.color,
    required this.kind,
    this.archived = false,
    this.weeklyGoal,
    this.organisationName,
    this.countedElsewhereFrom,
  });

  factory Project.fromJson(Map<String, dynamic> j) => Project(
        id: j['id'] as String? ?? '',
        name: j['name'] as String? ?? 'Untitled',
        color: projectColor(j['color'] as String?),
        kind: j['kind'] as String? ?? 'side_project',
        archived: j['archived'] == true,
        weeklyGoal: (j['weekly_goal'] as num?)?.toDouble(),
        organisationName: (j['organisation'] as Map?)?['name'] as String?,
        countedElsewhereFrom: DateTime.tryParse(
            ((j['organisation'] as Map?)?['counted_by'] as Map?)?['from_day'] as String? ?? ''),
      );

  bool countedElsewhere(DateTime now) {
    final from = countedElsewhereFrom;
    return from != null && !from.isAfter(now);
  }

  /// "Day job", or on an organisation's project "Day job · Acme" — the one
  /// line every list and the menu bar put under a project's name.
  String get kindLabel {
    final base = switch (kind) {
      'day_job' => 'Day job',
      'freelance' => 'Freelance',
      _ => 'Side project',
    };
    final org = organisationName;
    return org == null || org.isEmpty ? base : '$base · $org';
  }
}

/// The most a note holds (`UpdateBeatRequest.note` in the API), in
/// characters as the API counts them: code points, so an emoji is one, not
/// the two UTF-16 units of `String.length`.
const noteLimit = 2000;

/// [existing] with [text] after it, on the one line a note is (the web
/// edits it in a single-line field): joined by "; ", or by a space after a
/// sentence that ended. [text] is trimmed and its line breaks become
/// spaces; an empty [text] leaves the note as it was. `beatsd note` is the
/// same rule (`appendNote` in daemon/cmd/beatsd/timer.go), and the tests
/// of each hold the same cases.
String appendToNote(String? existing, String text) {
  final add = text.replaceAll(RegExp(r'\s*\n\s*'), ' ').trim();
  final have = (existing ?? '').trimRight();
  if (add.isEmpty) return have;
  if (have.isEmpty) return add;
  final ended = RegExp(r'[.;:!?…]$').hasMatch(have);
  return '$have${ended ? ' ' : '; '}$add';
}

/// Why a line could not be added to the running session's note, in words
/// to show as they are.
class NoteRefused implements Exception {
  final String message;
  const NoteRefused(this.message);
  @override
  String toString() => message;
}

/// The session a stop just closed, kept for a minute so it can be undone.
class StoppedSession {
  final Map<String, dynamic> beat;
  final Project project;
  final Duration length;
  final DateTime at;
  const StoppedSession(this.beat, this.project, this.length, this.at);
}

/// The timer, shared by every surface that shows or drives it: Today, the
/// sidebar, the palette, focus mode. Polls the API every 15 seconds (another
/// device, the web app or the daemon may have started or stopped it) and
/// ticks [now] every second while a timer runs.
///
/// Over an [OfflineApi] it keeps going without a network: the timer reads
/// as this device last had it, with what waits to sync applied, and a
/// start, stop or moved start made offline waits in the queue
/// (docs/companion-offline.md).
class TimerController extends ChangeNotifier {
  final ApiClient client;
  final RecentProjects _recents;
  int _settled = 0;
  bool _disposed = false;

  TimerController(this.client, {RecentProjects? recents}) : _recents = recents ?? RecentProjects() {
    sync?.addListener(_onSync);
  }

  /// Whether the API is reachable and what waits to sync; null on a client
  /// that keeps nothing (sample data).
  SyncStatus? get sync => switch (client) {
        OfflineApi api => api.status,
        _ => null,
      };

  /// The connection as the status card and the sync lines say it.
  SyncLine get syncLine => describeSync(
        online: sync?.online ?? true,
        syncing: sync?.syncing ?? false,
        pending: sync?.pending ?? 0,
        failing: error != null,
      );

  /// A replay changed what the API holds: read the timer afresh. Anything
  /// else (offline, a count) only redraws.
  void _onSync() {
    final s = sync!;
    if (s.settled != _settled) {
      _settled = s.settled;
      unawaited(refresh());
    } else {
      notifyListeners();
    }
  }

  List<Project> projects = const [];
  List<String> recentIds = const [];
  bool loaded = false;
  Object? error;

  Project? current;
  DateTime? since;
  StoppedSession? lastStopped;
  PausedTimer? _paused;

  /// The pause to go on from, with its project: today's, while nothing runs.
  (Project, DateTime)? get paused {
    final pause = _paused;
    if (pause == null || running || !pause.standsOn(DateTime.now())) return null;
    final project = projectById(pause.projectId);
    return project == null || project.archived ? null : (project, pause.at);
  }

  /// It went on, here or on another device.
  void _forgetPause() {
    if (_paused == null) return;
    _paused = null;
    unawaited(PausedTimer.keep(null));
  }

  /// The project of the session running, or else of the last one, as the
  /// API last said: whichever device or surface tracked it.
  String? lastProjectId;

  /// What "start the last project" starts: [lastProjectId]'s project while
  /// it is live; null for an archived one or none.
  Project? get lastProject => switch (projectById(lastProjectId)) {
        final p? when !p.archived => p,
        _ => null,
      };

  /// Ticks every second while a timer runs; listen to it for the clock
  /// rather than to the controller, which only notifies when state changes.
  final ValueNotifier<DateTime> now = ValueNotifier(DateTime.now());

  Timer? _poll;
  Timer? _tick;

  bool get running => current != null && since != null;
  Duration get elapsed => running ? now.value.toUtc().difference(since!) : Duration.zero;

  /// Live projects, the recently used first.
  List<Project> get recentFirst {
    final live = projects.where((p) => !p.archived).toList();
    int rank(Project p) {
      final i = recentIds.indexOf(p.id);
      return i < 0 ? recentIds.length : i;
    }

    live.sort((a, b) => rank(a).compareTo(rank(b)));
    return live;
  }

  Project? projectById(String? id) => projects.where((p) => p.id == id).firstOrNull;

  void start() {
    unawaited(refresh());
    unawaited(_loadRecents());
    _poll = Timer.periodic(const Duration(seconds: 15), (_) => refresh());
  }

  Future<void> _loadRecents() async {
    recentIds = await _recents.load();
    if (!running) _paused ??= await PausedTimer.load();
    if (_disposed) return;
    notifyListeners();
  }

  Future<void> refresh() async {
    try {
      final results = await Future.wait([client.getTimerStatus(), client.getProjects()]);
      final status = results[0] as Map<String, dynamic>;
      projects = (results[1] as List<Map<String, dynamic>>).map(Project.fromJson).toList();
      final beating = status['isBeating'] == true && status['since'] != null;
      if (beating) {
        final p = status['project'] as Map<String, dynamic>?;
        current = projectById(p?['id'] as String?) ?? (p != null ? Project.fromJson(p) : null);
        since = DateTime.tryParse(status['since'] as String)?.toUtc();
        lastProjectId = current?.id;
        _forgetPause();
      } else {
        current = null;
        since = null;
        lastProjectId = (status['last_beat'] as Map<String, dynamic>?)?['project_id'] as String?;
      }
      error = null;
    } catch (e) {
      error = e;
    }
    // A replay that settles can set off a read just as the window lets go
    // of this controller (unpairing).
    if (_disposed) return;
    loaded = true;
    _syncTicker();
    notifyListeners();
  }

  void _syncTicker() {
    if (running && _tick == null) {
      _tick = Timer.periodic(const Duration(seconds: 1), (_) => now.value = DateTime.now());
    } else if (!running) {
      _tick?.cancel();
      _tick = null;
    }
    now.value = DateTime.now();
  }

  /// Starts [project] at [at] (default now). Throws on failure, leaving the
  /// state as the server reports it.
  Future<void> startProject(Project project, {DateTime? at}) async {
    final start = (at ?? DateTime.now()).toUtc();
    current = project;
    since = start;
    lastStopped = null;
    _forgetPause();
    _syncTicker();
    notifyListeners();
    try {
      await client.startTimer(project.id, startTime: start.toIso8601String());
      await _recents.markUsed(project.id);
      recentIds = await _recents.load();
    } finally {
      await refresh();
    }
  }

  /// Stops the running timer at [at] (default now) and keeps the closed
  /// session in [lastStopped] for [undoStop].
  Future<StoppedSession?> stop({DateTime? at}) async {
    final project = current;
    final started = since;
    if (project == null || started == null) return null;
    final end = (at ?? DateTime.now()).toUtc();
    current = null;
    since = null;
    _syncTicker();
    notifyListeners();
    try {
      // Named, so the API stops this session and no other: another device
      // may have switched the timer since this one last looked.
      final beat = await client.stopTimer(
        stopTime: end.toIso8601String(),
        expected: ExpectedBeat(projectId: project.id, start: started),
      );
      lastStopped = StoppedSession(beat, project, end.difference(started), DateTime.now());
      return lastStopped;
    } finally {
      await refresh();
    }
  }

  /// Stops the running timer and remembers that it was to go on ([paused]).
  Future<StoppedSession?> pause() async {
    final at = DateTime.now().toUtc();
    final stopped = await stop(at: at);
    if (stopped == null) return null;
    final pause = PausedTimer(stopped.project.id, at);
    _paused = pause;
    notifyListeners();
    await PausedTimer.keep(pause);
    return stopped;
  }

  /// Stops whatever runs at [at] and starts [project] from the same moment,
  /// so no minute is lost or counted twice.
  Future<void> switchTo(Project project, {DateTime? at}) async {
    final t = (at ?? DateTime.now()).toUtc();
    if (running) await stop(at: t);
    await startProject(project, at: t);
  }

  /// Reopens the session the last stop closed, as if it had never stopped.
  /// A stop still waiting to sync is simply taken back.
  Future<void> undoStop() async {
    final s = lastStopped;
    if (s == null || running) return;
    lastStopped = null;
    _forgetPause();
    notifyListeners();
    try {
      final queued = s.beat['queued'];
      if (queued is int && client is OfflineApi) {
        if (await (client as OfflineApi).cancelQueued(queued)) return;
        throw const NotWhileOffline('That stop is already on its way to the server.');
      }
      final start = DateTime.parse(s.beat['start'] as String);
      await client.updateBeat(
        id: s.beat['id'] as String,
        projectId: s.beat['project_id'] as String,
        start: start,
        expected: ExpectedBeat(
          projectId: s.beat['project_id'] as String,
          start: start,
          end: DateTime.parse(s.beat['end'] as String),
        ),
      );
    } finally {
      await refresh();
    }
  }

  /// Moves the running timer's start to [start] ("I started earlier"). A
  /// start still waiting to sync is rewritten where it waits.
  Future<void> moveStart(DateTime start) async {
    final project = current;
    final started = since;
    if (project == null || started == null) return;
    // Sessions are asked for by the UTC day they started on.
    final beats = await client.getBeatsOn(started.toUtc());
    final active = beats.where((b) => b['end'] == null && b['project_id'] == project.id).firstOrNull;
    if (active == null) throw StateError('The running session was not found');
    final queued = active['queued'];
    if (queued is int && client is OfflineApi) {
      if (!await (client as OfflineApi).retimeQueued(queued, start)) {
        throw const NotWhileOffline('That start is already on its way to the server; move it once it has synced.');
      }
    } else {
      await client.updateBeat(
        id: active['id'] as String,
        projectId: project.id,
        start: start,
        expected: ExpectedBeat(projectId: project.id, start: DateTime.parse(active['start'] as String)),
      );
    }
    await refresh();
  }

  /// Adds [text] to the running session's note ([appendToNote]). Throws
  /// [NoteRefused] when nothing runs, when the start has not reached the
  /// server yet, or when the note would pass [noteLimit]; offline, the
  /// client refuses it ([OfflineApi.updateBeat]).
  Future<void> addToNote(String text) async {
    final project = current;
    final started = since;
    if (project == null || started == null) throw const NoteRefused('Nothing is running.');
    // Sessions are asked for by the UTC day they started on.
    final beats = await client.getBeatsOn(started.toUtc());
    final active = beats.where((b) => b['end'] == null && b['project_id'] == project.id).firstOrNull;
    if (active == null) throw const NoteRefused('The running session was not found.');
    if (active['queued'] is int) {
      throw const NoteRefused('That start is still on its way to the server; add to its note once it has synced.');
    }
    final note = appendToNote(active['note'] as String?, text);
    if (note.runes.length > noteLimit) {
      throw const NoteRefused('That would take the note past $noteLimit characters.');
    }
    final start = DateTime.parse(active['start'] as String);
    await client.updateBeat(
      id: active['id'] as String,
      projectId: project.id,
      start: start,
      expected: ExpectedBeat(projectId: project.id, start: start),
      note: note,
    );
  }

  /// Dismisses the writes the API refused, once they have been read.
  Future<void> dismissRefused() async {
    if (client case OfflineApi api) await api.dismissRefused();
  }

  void forgetStopped() {
    if (lastStopped == null) return;
    lastStopped = null;
    notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    sync?.removeListener(_onSync);
    _poll?.cancel();
    _tick?.cancel();
    now.dispose();
    super.dispose();
  }
}
