import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart' show rootBundle;
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:path_provider/path_provider.dart';

import '../brand.dart';
import '../ui/pete.dart' show Pete, PeteMood;

/// One tap event from the notification surface. [actionId] is null when
/// the user tapped the notification body itself (rather than a specific
/// action button); routers switch on it to decide between "open the
/// relevant tab" and "execute the action button's effect".
class NotificationTap {
  final String? payload;
  final String? actionId;

  const NotificationTap({this.payload, this.actionId});
}

/// Identifier for the auto-timer "Start" action button. Stable string —
/// used both for registration (Android `AndroidNotificationAction.id`,
/// iOS `DarwinNotificationAction.identifier`) and for routing in the
/// tap consumer.
const String kStartAutoTimerActionId = 'start-auto-timer';

/// iOS `DarwinNotificationCategory` identifier carrying the Start action.
/// `notifyAutoTimerSuggestion` sets this on the iOS payload so the user
/// long-presses (or 3D touches) into the action; on Android the same
/// action is attached per-message via `actions`.
const String _autoTimerCategoryId = 'beats.auto-timer';

/// The "Take it off" action on a time-away notification: the running
/// session is cut where input stopped and resumed where it came back.
const String kTakeOffAwayActionId = 'take-off-away';
const String _awayCategoryId = 'lifepete.away';

/// What a nudge's payload starts with; the kind follows it.
const String kNudgePayloadPrefix = 'nudge:';

/// Singleton wrapper around `flutter_local_notifications` that handles init,
/// permission, scheduling, and tap routing.
///
/// **Free-tier path**: this is purely local notifications — no APNs/FCM, no
/// server-side push. `notifyBriefAvailable`, `notifyAutoTimerSuggestion`,
/// etc. fire instantly. The companion's [NotificationPoller] checks the API
/// on a 5-minute foreground loop and calls these when new content arrives —
/// so they only fire while the app is alive.
class NotificationsService {
  NotificationsService._();
  static final NotificationsService instance = NotificationsService._();

  final FlutterLocalNotificationsPlugin _plugin = FlutterLocalNotificationsPlugin();
  bool _ready = false;

  /// Pete's face in each mood as a PNG file, written out of the asset bundle
  /// the first time a notification asks for it and kept for the launch; null
  /// when it couldn't be written, and then not tried again until the next.
  final Map<PeteMood, Future<String?>> _faceFiles = {};

  /// Notification IDs are stable so re-firing a notification overwrites
  /// the previous one rather than stacking duplicates.
  static const int _idBrief = 101;
  static const int _idAutoTimer = 103;
  static const int _idDrift = 104;
  static const int _idAway = 105;

  /// Channel identifiers (Android only — iOS uses a single global channel).
  static const String _channelId = 'beats.coach';
  static const String _channelName = '$appName · $assistantName';
  static const String _channelDesc = 'Brief and auto-timer prompts';

  /// Pete's nudges have a channel of their own on Android, so the system's
  /// settings can silence them apart from the brief, and a thread of their
  /// own on iOS and macOS, so they stack together.
  static const String _nudgeChannelId = 'lifepete.nudges';
  static const String _nudgeChannelName = '$assistantName\'s nudges';
  static const String _nudgeChannelDesc = 'A goal slipping or met, a balance far off, a timer running late';
  static const String _nudgeThreadId = 'lifepete.nudges';

  /// Streams every tap on a Beats notification. Subscribers get the
  /// payload + the optional actionId (null when the user tapped the body
  /// rather than an action button). Routers switch on actionId to decide
  /// "open the right tab" vs "execute the button's effect".
  final StreamController<NotificationTap> _taps =
      StreamController<NotificationTap>.broadcast();
  Stream<NotificationTap> get taps => _taps.stream;

  Future<void> init() async {
    if (_ready) return;

    const androidInit = AndroidInitializationSettings('@mipmap/ic_launcher');
    // Register the auto-timer action category on iOS / macOS up-front so
    // every notification with `categoryIdentifier: _autoTimerCategoryId`
    // shows the "Start" button when the user expands it.
    final darwinInit = DarwinInitializationSettings(
      requestAlertPermission: false,
      requestBadgePermission: false,
      requestSoundPermission: false,
      notificationCategories: [
        DarwinNotificationCategory(
          _awayCategoryId,
          actions: [
            DarwinNotificationAction.plain(kTakeOffAwayActionId, 'Take it off'),
          ],
        ),
        DarwinNotificationCategory(
          _autoTimerCategoryId,
          actions: [
            DarwinNotificationAction.plain(
              kStartAutoTimerActionId,
              'Start',
              options: const {DarwinNotificationActionOption.foreground},
            ),
          ],
        ),
      ],
    );
    const linuxInit = LinuxInitializationSettings(defaultActionName: 'Open');

    final settings = InitializationSettings(
      android: androidInit,
      iOS: darwinInit,
      macOS: darwinInit,
      linux: linuxInit,
    );

    await _plugin.initialize(
      settings: settings,
      onDidReceiveNotificationResponse: (response) {
        _taps.add(NotificationTap(
          payload: response.payload,
          actionId: response.actionId,
        ));
      },
    );

    _ready = true;
  }

  /// Triggers the OS permission prompt on platforms where notifications are
  /// opt-in. Safe to call repeatedly; the OS only shows the dialog once.
  /// Returns true if the user has granted permission.
  Future<bool> requestPermissions() async {
    if (!_ready) await init();

    if (Platform.isIOS || Platform.isMacOS) {
      final granted = await _plugin
              .resolvePlatformSpecificImplementation<
                  IOSFlutterLocalNotificationsPlugin>()
              ?.requestPermissions(alert: true, badge: true, sound: true) ??
          await _plugin
              .resolvePlatformSpecificImplementation<
                  MacOSFlutterLocalNotificationsPlugin>()
              ?.requestPermissions(alert: true, badge: true, sound: true);
      return granted ?? false;
    }

    if (Platform.isAndroid) {
      final granted = await _plugin
          .resolvePlatformSpecificImplementation<
              AndroidFlutterLocalNotificationsPlugin>()
          ?.requestNotificationsPermission();
      return granted ?? false;
    }

    return true; // Linux / Windows have no opt-in dialog
  }

  NotificationDetails _details({
    String? subtitle,
    List<AndroidNotificationAction>? androidActions,
    String? darwinCategoryIdentifier,
    String channelId = _channelId,
    String channelName = _channelName,
    String channelDescription = _channelDesc,
    String? threadIdentifier,
    _Face face = _Face.none,
  }) {
    final attachments = [
      if (face.attachment case final path?) DarwinNotificationAttachment(path),
    ];
    return NotificationDetails(
      android: AndroidNotificationDetails(
        channelId,
        channelName,
        channelDescription: channelDescription,
        importance: Importance.defaultImportance,
        priority: Priority.defaultPriority,
        actions: androidActions,
        largeIcon: switch (face.file) {
          final path? => FilePathAndroidBitmap(path),
          null => null,
        },
      ),
      iOS: DarwinNotificationDetails(
        subtitle: subtitle,
        categoryIdentifier: darwinCategoryIdentifier,
        threadIdentifier: threadIdentifier,
        attachments: attachments,
      ),
      macOS: DarwinNotificationDetails(
        subtitle: subtitle,
        categoryIdentifier: darwinCategoryIdentifier,
        threadIdentifier: threadIdentifier,
        attachments: attachments,
      ),
      linux: LinuxNotificationDetails(
        icon: switch (face.file) {
          final path? => FilePathLinuxIcon(path),
          null => null,
        },
      ),
    );
  }

  /// Shows a notification of Pete's with his face in [mood]: Android's
  /// large icon, a thumbnail on iOS and macOS, the icon on Linux. The small
  /// icon stays the monochrome one Android requires. When the face can't be
  /// had, or the platform refuses the picture, the words go out without it.
  Future<void> _showAsPete({
    required int id,
    required String title,
    required String body,
    required String payload,
    required PeteMood mood,
    required NotificationDetails Function(_Face face) details,
  }) async {
    final face = await _face(mood, id);
    try {
      await _plugin.show(
        id: id,
        title: title,
        body: body,
        notificationDetails: details(face),
        payload: payload,
      );
    } catch (_) {
      if (identical(face, _Face.none)) rethrow;
      await _plugin.show(
        id: id,
        title: title,
        body: body,
        notificationDetails: details(_Face.none),
        payload: payload,
      );
    }
  }

  /// The face in [mood] for notification [id]. Android and Linux read the
  /// launch's file as it is. iOS and macOS move an attachment's file into
  /// their own store once the notification is added, so each one is handed
  /// a copy of that file rather than the file itself.
  Future<_Face> _face(PeteMood mood, int id) async {
    final file = await (_faceFiles[mood] ??= _writeFace(mood));
    if (file == null) return _Face.none;
    if (!Platform.isIOS && !Platform.isMacOS) return _Face(file: file);
    try {
      final copy = await File(file).copy('${File(file).parent.path}/sent-$id.png');
      return _Face(file: file, attachment: copy.path);
    } catch (_) {
      return _Face.none;
    }
  }

  /// Writes Pete's face in [mood] out of the asset bundle, which no
  /// platform's notifications can read, to a file in the temporary
  /// directory; null when that fails.
  static Future<String?> _writeFace(PeteMood mood) async {
    try {
      final png = await rootBundle.load(Pete.avatarPng(mood));
      final dir = Directory('${(await getTemporaryDirectory()).path}/pete_faces');
      await dir.create(recursive: true);
      final file = File('${dir.path}/avatar-${mood.name}.png');
      await file.writeAsBytes(
        png.buffer.asUint8List(png.offsetInBytes, png.lengthInBytes),
        flush: true,
      );
      return file.path;
    } catch (_) {
      return null;
    }
  }

  /// One-shot "your morning brief is ready" prompt, with Pete's face at
  /// rest. Caller is responsible for de-duplication (only call once per
  /// brief).
  Future<void> notifyBriefAvailable({String? preview}) async {
    if (!_ready) await init();
    await _showAsPete(
      id: _idBrief,
      title: '$assistantName\'s morning brief is ready',
      body: preview ?? 'Tap to read what $assistantName has for you today.',
      payload: 'brief',
      mood: PeteMood.happy,
      details: (face) => _details(subtitle: assistantName, face: face),
    );
  }

  /// One of Pete's nudges (`GET /api/coach/nudges`), in the API's own
  /// words and with his face in the nudge's [mood]: [title] and [body] are
  /// already in Pete's voice, so they are shown as they come. Each nudge has its own notification id, read off
  /// its [key], so two at once (one project slipping, another met) both
  /// stay. The payload is `nudge:<kind>`, which the tap router reads to
  /// pick the place to open. Caller is responsible for de-duplication.
  Future<void> notifyNudge({
    required String key,
    required String kind,
    required String title,
    required String body,
    required PeteMood mood,
  }) async {
    if (!_ready) await init();
    await _showAsPete(
      id: _nudgeId(key),
      title: title,
      body: body,
      payload: '$kNudgePayloadPrefix$kind',
      mood: mood,
      details: (face) => _details(
        subtitle: assistantName,
        channelId: _nudgeChannelId,
        channelName: _nudgeChannelName,
        channelDescription: _nudgeChannelDesc,
        threadIdentifier: _nudgeThreadId,
        face: face,
      ),
    );
  }

  /// A nudge's notification id: an FNV-1a hash of its key, above the fixed
  /// ids the other notifications use. A key is fixed text, so the id is the
  /// same on every run, and Android needs it to fit in 32 bits.
  static int _nudgeId(String key) {
    var hash = 0x811c9dc5;
    for (final unit in key.codeUnits) {
      hash = ((hash ^ unit) * 0x01000193) & 0xffffffff;
    }
    return 1000 + hash % 1000000000;
  }

  /// Fired when the API surfaces a pending auto-timer suggestion. The
  /// notification carries a "Start" action button that, when tapped, fires
  /// a [NotificationTap] with `actionId == kStartAutoTimerActionId` —
  /// the main app's tap router calls `client.startTimer(projectId)`
  /// without ever opening a screen.
  ///
  /// Payload encoding: `auto-timer:<projectId>|<projectName>` so the tap
  /// router can both POST `/api/timer/start` (needs the id) and write a
  /// confirmation toast (needs the human-readable name). Encoded as a
  /// single string because flutter_local_notifications only carries one
  /// payload string per notification. See [parseAutoTimerPayload].
  Future<void> notifyAutoTimerSuggestion({
    required String projectId,
    required String projectName,
  }) async {
    if (!_ready) await init();
    await _plugin.show(
      id: _idAutoTimer,
      title: 'Start tracking?',
      body: 'You\'ve been deep in $projectName for a while.',
      notificationDetails: _details(
        subtitle: appName,
        androidActions: const [
          AndroidNotificationAction(
            kStartAutoTimerActionId,
            'Start',
            showsUserInterface: false,
            cancelNotification: true,
          ),
        ],
        darwinCategoryIdentifier: _autoTimerCategoryId,
      ),
      payload: 'auto-timer:$projectId|$projectName',
    );
  }

  /// Fired when the daemon's shield records a drift event (a stretch of
  /// time on a known distraction bundle). [appLabel] is a human-readable
  /// label derived from the bundle id (see [driftAppLabel] in
  /// `notification_poller.dart`); [durationSeconds] is the length of the
  /// drift window so the user understands the magnitude.
  /// The timer ran through a stretch with no keyboard or mouse.
  Future<void> notifyAwayWhileRunning({
    required String projectName,
    required String from,
    required String to,
    required int minutes,
  }) async {
    if (!_ready) await init();
    await _plugin.show(
      id: _idAway,
      title: 'Away ${minutes}m while $projectName ran',
      body: 'No keyboard or mouse from $from to $to. Keep that time, or take it off?',
      notificationDetails: _details(
        subtitle: appName,
        androidActions: const [
          AndroidNotificationAction(kTakeOffAwayActionId, 'Take it off', cancelNotification: true),
        ],
        darwinCategoryIdentifier: _awayCategoryId,
      ),
      payload: 'away',
    );
  }

  Future<void> notifyDriftAlert({
    required String appLabel,
    required double durationSeconds,
  }) async {
    if (!_ready) await init();
    final mins = (durationSeconds / 60).round();
    final body = mins >= 1
        ? 'You\'ve been on $appLabel for ${mins}m while a timer is running.'
        : 'You\'ve drifted to $appLabel while a timer is running.';
    await _plugin.show(
      id: _idDrift,
      title: 'Drift detected',
      body: body,
      notificationDetails: _details(subtitle: appName),
      payload: 'drift:$appLabel',
    );
  }

  Future<void> dispose() async {
    await _taps.close();
  }
}

/// Pete's face as one notification carries it: [file] is the launch's PNG,
/// which Android and Linux read; [attachment] is the copy iOS and macOS take
/// away with the notification.
class _Face {
  final String? file;
  final String? attachment;
  const _Face({this.file, this.attachment});

  static const none = _Face();
}

/// Parsed `auto-timer` payload. `null` from [parseAutoTimerPayload] means
/// the payload didn't match the expected `auto-timer:<id>|<name>` shape —
/// the router should ignore it rather than trying to start a timer with
/// missing data.
class AutoTimerPayload {
  final String projectId;
  final String projectName;
  const AutoTimerPayload({required this.projectId, required this.projectName});
}

/// Decode the payload encoded by [NotificationsService.notifyAutoTimerSuggestion].
/// Pure: extracted so the encoding contract can be locked in by unit tests
/// without booting the notifications plugin.
///
/// Returns null when the payload is null, doesn't start with `auto-timer:`,
/// or carries an empty project id. The project name is allowed to be empty
/// (the toast just falls back to a generic confirmation in that case).
AutoTimerPayload? parseAutoTimerPayload(String? payload) {
  if (payload == null) return null;
  const prefix = 'auto-timer:';
  if (!payload.startsWith(prefix)) return null;
  final rest = payload.substring(prefix.length);
  // Project id is everything before the first '|'; everything after is the
  // human-readable name (which may itself contain '|' characters — split
  // on the first separator only so a stray pipe in the name doesn't
  // truncate it).
  final sep = rest.indexOf('|');
  final projectId = sep < 0 ? rest : rest.substring(0, sep);
  if (projectId.isEmpty) return null;
  final projectName = sep < 0 ? '' : rest.substring(sep + 1);
  return AutoTimerPayload(projectId: projectId, projectName: projectName);
}
