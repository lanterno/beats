import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../brand.dart';
import '../screens/palette.dart';
import '../screens/timer_actions.dart';
import '../services/api_client.dart';
import '../services/offline_api.dart';
import '../services/shortcuts.dart';
import '../services/sync_story.dart';
import '../services/time_format.dart';
import '../services/token_storage.dart';
import '../state/hour.dart';
import '../state/timer_controller.dart';
import '../state/week_controller.dart';
import '../theme/sky.dart';
import '../ui/kit.dart';
import '../ui/sync_note.dart';

/// The menu bar popover: a second Flutter engine started by
/// `StatusItemController.swift` on the first click, through `popoverMain`
/// in main.dart. It reads the same token and API as the window and keeps
/// its own timer state; the two tell each other over the native side when
/// either changes the timer.
Future<void> runPopover() async {
  WidgetsFlutterBinding.ensureInitialized();
  final hour = HourController();
  await hour.load();
  runApp(PopoverApp(hour: hour));
}

const _channel = MethodChannel('companion/popover');

class PopoverApp extends StatefulWidget {
  final HourController hour;
  const PopoverApp({super.key, required this.hour});

  @override
  State<PopoverApp> createState() => _PopoverAppState();
}

class _PopoverAppState extends State<PopoverApp> {
  TimerController? _timer;
  WeekController? _week;
  bool _loaded = false;
  String _mode = 'panel';
  String _timerKey = '';
  // What `_connect` built its client from. Kept so showing the popover can
  // tell whether the pairing it holds is still the stored one: this engine
  // read the token once, at startup, and an unpair or a re-pair in the
  // window never reached it, so it went on calling the API with a token
  // that had been revoked (#376).
  String? _token;
  String? _apiUrl;
  // The shortcuts as the window last stored them, read on every show, so a
  // hint names the keys in force.
  ShortcutBindings _keys = ShortcutBindings.decode(null);

  @override
  void initState() {
    super.initState();
    _channel.setMethodCallHandler(_onCall);
    _connect();
  }

  /// Build the clients from the stored pairing, after dropping any built
  /// from an older one. Safe to call again: `_disconnect` is a no-op when
  /// there is nothing to drop.
  Future<void> _connect() async {
    final storage = TokenStorage();
    final token = await storage.loadToken();
    final apiUrl = await storage.loadApiUrl();
    _disconnect();
    _token = token;
    _apiUrl = apiUrl;
    if (token != null && apiUrl != null) {
      // The window's store, the window's queue: a start or stop made here
      // offline waits there, and the window replays it.
      final client = OfflineApi(ApiClient(baseUrl: apiUrl, deviceToken: token), drains: false);
      final timer = TimerController(client)..start();
      timer.addListener(_onTimer);
      _timer = timer;
      _week = WeekController(client, timer)..start();
    }
    if (mounted) setState(() => _loaded = true);
  }

  void _disconnect() {
    _timer?.removeListener(_onTimer);
    _week?.dispose();
    _timer?.dispose();
    _week = null;
    _timer = null;
    _timerKey = '';
  }

  /// Rebuild when the stored pairing is no longer the one in hand — the
  /// window unpaired, or paired somewhere else — and leave everything alone
  /// when it is. Called every time the popover is shown, which is the only
  /// time it is being read.
  Future<bool> _repairedPairing() async {
    final storage = TokenStorage();
    final token = await storage.loadToken();
    final apiUrl = await storage.loadApiUrl();
    if (token == _token && apiUrl == _apiUrl) return false;
    await _connect();
    return true;
  }

  /// Tells the window (through the native side) when this popover changed
  /// the timer, so it doesn't wait for its next poll.
  void _onTimer() {
    final t = _timer!;
    final key = '${t.current?.id}@${t.since}';
    if (_timerKey.isNotEmpty && key != _timerKey) {
      _channel.invokeMethod('timer.changed');
    }
    _timerKey = key;
  }

  Future<void> _onCall(MethodCall call) async {
    switch (call.method) {
      case 'popover.show':
        final mode = (call.arguments as Map?)?['mode'] as String? ?? 'panel';
        // Settings live in the window's engine; pick up a changed hour and
        // changed shortcuts.
        final prefs = await SharedPreferences.getInstance();
        await prefs.reload();
        await widget.hour.load();
        _keys = ShortcutBindings.decode(prefs.getString(ShortcutBindings.prefsKey));
        // The token is in the keychain, which both engines read live, and
        // SharedPreferences was just reloaded above for the API URL — so
        // this reads the window's pairing, not this engine's cached view.
        final repaired = await _repairedPairing();
        if (_timer == null && !repaired) await _connect();
        unawaited(_timer?.refresh());
        if (mounted) setState(() => _mode = mode);
      case 'popover.hidden':
        if (mounted) setState(() => _mode = 'panel');
      case 'timer.refresh':
        unawaited(_timer?.refresh());
    }
  }

  @override
  void dispose() {
    _disconnect();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder(
      valueListenable: widget.hour,
      builder: (context, _, _) => MaterialApp(
        title: appName,
        debugShowCheckedModeBanner: false,
        theme: buildSkyTheme(SkyPalette.afternoon, Brightness.light),
        darkTheme: buildSkyTheme(SkyPalette.dusk, Brightness.dark),
        themeMode: widget.hour.themeMode,
        home: Builder(builder: (context) {
          final p = context.sky;
          final timer = _timer;
          Widget body;
          if (!_loaded) {
            body = const Center(child: CircularProgressIndicator());
          } else if (timer == null) {
            body = _NotPaired();
          } else if (_mode == 'note') {
            body = _QuickNote(timer: timer, keys: _keys, onDone: () => _channel.invokeMethod('popover.close'));
          } else if (_mode == 'palette') {
            body = Padding(
              padding: const EdgeInsets.all(10),
              child: QuickStartPalette(
                host: context,
                timer: timer,
                onDone: () => _channel.invokeMethod('popover.close'),
                actions: [
                  PaletteAction('Open $appName', Icons.open_in_new_rounded, () => _open()),
                  PaletteAction('Focus mode', Icons.fullscreen_rounded, () => _open(route: 'focus')),
                ],
              ),
            );
          } else {
            body = _Panel(timer: timer, week: _week!, keys: _keys, onOpen: _open);
          }
          return Scaffold(backgroundColor: p.panel.withValues(alpha: 1), body: body);
        }),
      ),
    );
  }

  void _open({String? section, String? route}) {
    _channel.invokeMethod('app.open', {'section': ?section, 'route': ?route});
  }
}

class _NotPaired extends StatelessWidget {
  @override
  Widget build(BuildContext context) => Center(
        child: EmptyNote(
          icon: Icons.link_rounded,
          title: 'Pair $appName first',
          body: 'Open the window and type the code from the web.',
          action: SkyButton(
            label: 'Open $appName',
            kind: SkyButtonKind.primary,
            onPressed: () => _channel.invokeMethod('app.open', const <String, Object>{}),
          ),
        ),
      );
}

class _Panel extends StatelessWidget {
  final TimerController timer;
  final WeekController week;
  final ShortcutBindings keys;
  final void Function({String? section, String? route}) onOpen;
  const _Panel({required this.timer, required this.week, required this.keys, required this.onOpen});

  @override
  Widget build(BuildContext context) {
    final p = context.sky;
    return ListenableBuilder(
      listenable: Listenable.merge([timer, week]),
      builder: (context, _) {
        final current = timer.current;
        return Padding(
          padding: const EdgeInsets.fromLTRB(18, 18, 18, 10),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (current != null) ..._running(context, current) else ..._idle(context),
            const SizedBox(height: 14),
            _progress(context),
            const SizedBox(height: 10),
            Expanded(child: _projects(context)),
            if (timer.syncLine.tone != SyncTone.synced)
              Padding(padding: const EdgeInsets.fromLTRB(4, 0, 4, 10), child: SyncNote(timer.syncLine)),
            Divider(height: 1, color: p.hairline),
            const SizedBox(height: 4),
            Row(children: [
              LinkButton(label: 'Focus mode', onPressed: () => onOpen(route: 'focus')),
              LinkButton(label: 'Open window', onPressed: () => onOpen()),
              const Spacer(),
              IconButton(
                tooltip: 'Settings',
                onPressed: () => onOpen(route: 'settings'),
                icon: Icon(Icons.settings_outlined, size: 18, color: p.inkMuted),
              ),
            ]),
          ]),
        );
      },
    );
  }

  List<Widget> _running(BuildContext context, Project current) {
    final p = context.sky;
    return [
      Row(children: [
        ProjectDot(color: current.color),
        const SizedBox(width: 8),
        Flexible(
          child: Text(current.name,
              overflow: TextOverflow.ellipsis, style: SkyType.body(15, weight: FontWeight.w700)),
        ),
        const SizedBox(width: 8),
        Text(current.kindLabel, style: SkyType.body(13).copyWith(color: p.inkMuted)),
      ]),
      const SizedBox(height: 10),
      ValueListenableBuilder(
        valueListenable: timer.now,
        builder: (context, _, _) => FittedBox(
          fit: BoxFit.scaleDown,
          alignment: Alignment.centerLeft,
          child: Text(formatClock(timer.elapsed), style: SkyType.figure(54)),
        ),
      ),
      const SizedBox(height: 6),
      Text('since ${formatTimeOfDay(timer.since!)}', style: SkyType.body(13).copyWith(color: p.inkOnSky)),
      const SizedBox(height: 14),
      SkyButton(
        label: 'Stop',
        icon: Icons.stop_rounded,
        kind: SkyButtonKind.primary,
        large: true,
        onPressed: () => TimerActions.stop(context, timer),
      ),
    ];
  }

  List<Widget> _idle(BuildContext context) {
    final p = context.sky;
    final stopped = timer.lastStopped;
    final fresh = stopped != null && DateTime.now().difference(stopped.at) < const Duration(minutes: 10);
    return [
      if (fresh) ...[
        Container(
          padding: const EdgeInsets.fromLTRB(12, 2, 2, 2),
          decoration: BoxDecoration(
            color: p.leaf.withValues(alpha: 0.14),
            borderRadius: BorderRadius.circular(14),
          ),
          child: Row(children: [
            Icon(Icons.check_rounded, size: 16, color: p.leafInk),
            const SizedBox(width: 8),
            Expanded(
              child: Text('${formatDuration(stopped.length)} logged to ${stopped.project.name}',
                  style: SkyType.body(13).copyWith(color: p.leafInk)),
            ),
            LinkButton(
              label: 'Undo',
              bold: true,
              color: p.leafInk,
              onPressed: () => TimerActions.undo(ScaffoldMessenger.of(context), timer),
            ),
          ]),
        ),
        const SizedBox(height: 12),
      ],
      Text('Nothing running', style: SkyType.display(22)),
      const SizedBox(height: 4),
      Text(
          switch (keys[ShortcutAction.palette]) {
            final k? => 'Pick a project below, or press ${k.label} anywhere to type one.',
            null => 'Pick a project below.',
          },
          style: SkyType.body(13).copyWith(color: p.inkMuted)),
      Align(
        alignment: Alignment.centerLeft,
        child: LinkButton(label: 'Log time you forgot...', onPressed: () => onOpen(route: 'log')),
      ),
    ];
  }

  Widget _progress(BuildContext context) {
    final p = context.sky;
    return ValueListenableBuilder(
      valueListenable: timer.now,
      builder: (context, now, _) {
        final today = week.todayMinutes(now);
        final target = week.dailyTargetMinutes(now);
        // Which project anchors the week can change until it has all arrived.
        final anchor = week.complete ? week.anchor : null;
        Widget line(String label, String value, String? of, double fraction, Color color) => Padding(
              padding: const EdgeInsets.symmetric(vertical: 5),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Row(children: [
                  Text(label, style: SkyType.body(13)),
                  const Spacer(),
                  Text(value, style: SkyType.figure(13, weight: FontWeight.w700)),
                  if (of != null) Text(' / $of', style: SkyType.body(13).copyWith(color: p.inkMuted)),
                ]),
                const SizedBox(height: 6),
                ProgressBar(fraction: fraction, color: color),
              ]),
            );
        return Container(
          padding: const EdgeInsets.fromLTRB(14, 6, 14, 6),
          decoration: BoxDecoration(color: p.wash, borderRadius: BorderRadius.circular(16)),
          child: Column(children: [
            line('Today', formatMinutes(today), target == null ? null : formatMinutes(target),
                target == null || target == 0 ? 0 : today / target, p.sun),
            if (anchor != null)
              line('Week · ${anchor.project.name}', formatMinutes((anchor.towardsTarget * 60).round()),
                  formatMinutes((anchor.target! * 60).round()), anchor.towardsTarget / anchor.target!, anchor.project.color),
          ]),
        );
      },
    );
  }

  Widget _projects(BuildContext context) {
    final p = context.sky;
    final projects = timer.recentFirst.where((x) => x.id != timer.current?.id).take(6).toList();
    return ListView(padding: EdgeInsets.zero, children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(4, 4, 4, 4),
        child: Text(timer.running ? 'Switch to' : 'Start',
            style: SkyType.body(12, weight: FontWeight.w700).copyWith(color: p.inkMuted)),
      ),
      for (final project in projects)
        InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: () => TimerActions.start(context, timer, project),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
            child: Row(children: [
              Icon(Icons.play_arrow_rounded, size: 18, color: project.color),
              const SizedBox(width: 8),
              Expanded(child: Text(project.name, overflow: TextOverflow.ellipsis, style: SkyType.body(14))),
              if (week.weekOf(project.id) != null && week.weekOf(project.id)!.worked > 0)
                Text(formatMinutes((week.weekOf(project.id)!.worked * 60).round()),
                    style: SkyType.figure(12, weight: FontWeight.w500).copyWith(color: p.inkMuted)),
            ]),
          ),
        ),
    ]);
  }
}

/// A line for the running session's note, from the note shortcut: Return
/// adds it after what the note holds ([TimerController.addToNote]), Esc
/// closes. On an organisation's project it says the organisation can read
/// the note, as every input that writes one does (docs/organisations.md).
class _QuickNote extends StatefulWidget {
  final TimerController timer;
  final ShortcutBindings keys;
  final VoidCallback onDone;
  const _QuickNote({required this.timer, required this.keys, required this.onDone});

  @override
  State<_QuickNote> createState() => _QuickNoteState();
}

class _QuickNoteState extends State<_QuickNote> {
  final _text = TextEditingController();
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  Future<void> _add() async {
    if (_saving || _text.text.trim().isEmpty) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await widget.timer.addToNote(_text.text);
      _text.clear();
      widget.onDone();
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = context.sky;
    return CallbackShortcuts(
      bindings: {const SingleActivator(LogicalKeyboardKey.escape): widget.onDone},
      child: ListenableBuilder(
        listenable: widget.timer,
        builder: (context, _) {
          final current = widget.timer.current;
          if (current == null) {
            final start = widget.keys[ShortcutAction.startLast]?.label;
            return Center(
              child: EmptyNote(
                icon: Icons.notes_rounded,
                title: 'Nothing is running',
                body: start == null
                    ? 'Start a timer, then add to its note.'
                    : 'Start a timer, then add to its note. $start starts the last project.',
              ),
            );
          }
          final reader = current.organisationName;
          final quiet = SkyType.body(12).copyWith(color: p.inkMuted);
          return Padding(
            padding: const EdgeInsets.fromLTRB(20, 18, 20, 14),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                ProjectDot(color: current.color),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(current.name,
                      overflow: TextOverflow.ellipsis, style: SkyType.body(15, weight: FontWeight.w700)),
                ),
                ValueListenableBuilder(
                  valueListenable: widget.timer.now,
                  builder: (context, _, _) => Text(formatClock(widget.timer.elapsed), style: SkyType.figure(15)),
                ),
              ]),
              const SizedBox(height: 12),
              TextField(
                controller: _text,
                autofocus: true,
                enabled: !_saving,
                textInputAction: TextInputAction.done,
                style: SkyType.display(20, weight: FontWeight.w500),
                decoration: InputDecoration(
                  hintText: 'Add to the note',
                  hintStyle: SkyType.display(20, weight: FontWeight.w400).copyWith(color: p.inkMuted),
                  filled: false,
                  border: InputBorder.none,
                  focusedBorder: InputBorder.none,
                  contentPadding: const EdgeInsets.symmetric(vertical: 8),
                ),
                onSubmitted: (_) => _add(),
              ),
              Divider(height: 1, color: p.hairline),
              const SizedBox(height: 10),
              if (reader != null) ...[
                Text('$reader can read this note', style: quiet),
                const SizedBox(height: 4),
              ],
              if (_error != null) ...[
                Text(_error!, style: SkyType.body(13).copyWith(color: p.persimmonInk)),
                const SizedBox(height: 4),
              ],
              const Spacer(),
              Text('Return adds it after the note · Esc closes', style: quiet),
            ]),
          );
        },
      ),
    );
  }
}
