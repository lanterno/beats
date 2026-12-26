import 'package:shared_preferences/shared_preferences.dart';

/// What the menu bar item shows while a timer runs.
enum MenuBarShows { timeAndProject, time, icon }

/// The settings people change in Settings, stored in SharedPreferences.
/// Each notification kind has its own switch; before they did, one switch
/// (`beats_notifications_enabled`) stood for all of them, and an install
/// that turned it off keeps them all off until each is turned on again.
class Prefs {
  static const notifyBrief = 'lifepete_notify_brief';
  static const notifySuggest = 'lifepete_notify_suggest';
  static const notifyDrift = 'lifepete_notify_drift';
  static const notifyGoalSlipping = 'lifepete_notify_goal_slipping';
  static const notifyGoalMet = 'lifepete_notify_goal_met';
  static const notifyBalance = 'lifepete_notify_balance';
  static const notifyLateTimer = 'lifepete_notify_late_timer';
  static const holdInFlow = 'lifepete_hold_in_flow';
  static const askOnIdle = 'lifepete_ask_on_idle';
  static const menuBar = 'lifepete_menu_bar';
  static const showInDock = 'lifepete_show_in_dock';
  static const _legacyAll = 'beats_notifications_enabled';

  final SharedPreferences _p;
  Prefs(this._p);

  static Future<Prefs> load() async => Prefs(await SharedPreferences.getInstance());

  bool _notify(String key) => _p.getBool(key) ?? _p.getBool(_legacyAll) ?? true;

  bool get briefOn => _notify(notifyBrief);
  bool get suggestOn => _notify(notifySuggest);
  bool get driftOn => _notify(notifyDrift);
  bool get holdingInFlow => _p.getBool(holdInFlow) ?? true;

  /// Whether a nudge of [kind] (the API's `kind`) may be raised: its switch
  /// is on. A kind this build has no switch for is never raised, since
  /// nothing here could turn it off.
  bool nudgeOn(String kind) {
    final key = nudgeSwitch(kind);
    return key != null && _notify(key);
  }

  /// Whether any nudge switch is on, so the poller can skip the read.
  bool get anyNudgeOn =>
      [notifyGoalSlipping, notifyGoalMet, notifyBalance, notifyLateTimer].any(_notify);

  /// The switch that answers for a nudge's [kind]: one per kind, but for the
  /// day job's balance, whose two kinds (well over, well owed) share one.
  /// Null for a kind this build does not know.
  static String? nudgeSwitch(String kind) => switch (kind) {
        'goal_slipping' => notifyGoalSlipping,
        'goal_met' => notifyGoalMet,
        'balance_high' || 'balance_owed' => notifyBalance,
        'late_timer' => notifyLateTimer,
        _ => null,
      };

  /// Off by default: asking about time away is something to opt into.
  bool get askingOnIdle => _p.getBool(askOnIdle) ?? false;
  bool get dockVisible => _p.getBool(showInDock) ?? true;

  MenuBarShows get menuBarShows =>
      MenuBarShows.values.where((m) => m.name == _p.getString(menuBar)).firstOrNull ??
      MenuBarShows.timeAndProject;

  Future<void> setBool(String key, bool value) => _p.setBool(key, value);
  Future<void> setMenuBarShows(MenuBarShows m) => _p.setString(menuBar, m.name);
}

/// Whether to hold back notifications that can wait: the last ten minutes'
/// flow windows (scores 0–1) average 0.7 or more, over at least five of
/// them so a single good minute doesn't count as being in flow. The API's
/// `in_flow` (api/src/beats/domain/flow.py) is the same rule, for assistants.
bool inFlow(List<double> lastTenMinutes) {
  if (lastTenMinutes.length < 5) return false;
  final avg = lastTenMinutes.reduce((a, b) => a + b) / lastTenMinutes.length;
  return avg >= 0.7;
}
