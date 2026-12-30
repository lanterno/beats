import 'package:material_ui/material_ui.dart';

import '../services/past_session.dart';
import '../services/time_format.dart';
import '../state/timer_controller.dart';

/// Timer actions that report back to the person: every surface that can
/// stop or start the timer goes through these so the confirmation, the
/// Undo and the failure message read the same everywhere.
class TimerActions {
  static Future<void> stop(BuildContext context, TimerController timer, {DateTime? at}) async {
    final messenger = ScaffoldMessenger.of(context);
    try {
      final stopped = await timer.stop(at: at);
      if (stopped == null) return;
      messenger.hideCurrentSnackBar();
      messenger.showSnackBar(SnackBar(
        content: Text('${formatDuration(stopped.length)} logged to ${stopped.project.name}'),
        duration: const Duration(seconds: 8),
        action: SnackBarAction(label: 'Undo', onPressed: () => undo(messenger, timer)),
      ));
    } catch (e) {
      _fail(messenger, 'Couldn\'t stop the timer', e);
    }
  }

  /// Asks when the work ended ("Stopped earlier?") and stops the timer then.
  static Future<void> stopEarlier(BuildContext context, TimerController timer) async {
    final project = timer.current;
    final since = timer.since;
    if (project == null || since == null) return;
    final messenger = ScaffoldMessenger.of(context);
    final picked = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.now(),
      helpText: 'When did you stop?',
      confirmText: 'Stop',
    );
    if (picked == null || !context.mounted) return;
    void refuse(String why) {
      messenger.hideCurrentSnackBar();
      messenger.showSnackBar(SnackBar(content: Text(why)));
    }

    // Another device may have stopped, switched or moved it meanwhile, and
    // the time was picked for the session that ran when the question opened.
    if (timer.current?.id != project.id || timer.since?.isAtSameMomentAs(since) != true) {
      return refuse('The timer changed in the meantime, so nothing was stopped.');
    }
    final at = stopTimeAt(since, picked.hour, picked.minute, DateTime.now());
    if (at == null) return refuse('Pick a time between ${formatTimeOfDay(since)}, when it started, and now.');
    await stop(context, timer, at: at);
  }

  /// Stops, and leaves the screen offering to go on.
  static Future<void> pause(BuildContext context, TimerController timer) async {
    final messenger = ScaffoldMessenger.of(context);
    try {
      await timer.pause();
    } catch (e) {
      _fail(messenger, 'Couldn\'t pause the timer', e);
    }
  }

  static Future<void> undo(ScaffoldMessengerState messenger, TimerController timer) async {
    try {
      await timer.undoStop();
    } catch (e) {
      _fail(messenger, 'Couldn\'t undo', e);
    }
  }

  /// Starts [project], or switches to it when something else is running.
  static Future<void> start(BuildContext context, TimerController timer, Project project, {DateTime? at}) async {
    final messenger = ScaffoldMessenger.of(context);
    final previous = timer.current;
    try {
      await timer.switchTo(project, at: at);
      if (previous != null && previous.id != project.id) {
        messenger.hideCurrentSnackBar();
        messenger.showSnackBar(SnackBar(content: Text('Switched from ${previous.name} to ${project.name}')));
      }
    } catch (e) {
      _fail(messenger, 'Couldn\'t start ${project.name}', e);
    }
  }

  static void _fail(ScaffoldMessengerState messenger, String what, Object e) {
    messenger.hideCurrentSnackBar();
    messenger.showSnackBar(SnackBar(content: Text('$what: $e'), duration: const Duration(seconds: 6)));
  }
}
