import 'package:shared_preferences/shared_preferences.dart';

/// That the timer was paused on this device: which project, and when.
///
/// A pause is a stop. The server knows nothing of it, and the gap until the
/// timer goes on is the break. Kept in SharedPreferences because a phone may
/// close the app over lunch.
class PausedTimer {
  final String projectId;
  final DateTime at;
  const PausedTimer(this.projectId, this.at);

  static const _projectKey = 'beats_paused_project';
  static const _atKey = 'beats_paused_at';

  /// The pause still to go on from at [now]: one from an earlier day has
  /// become a plain stop.
  bool standsOn(DateTime now) {
    final a = at.toLocal();
    final b = now.toLocal();
    return a.year == b.year && a.month == b.month && a.day == b.day;
  }

  static Future<PausedTimer?> load() async {
    final prefs = await SharedPreferences.getInstance();
    final project = prefs.getString(_projectKey);
    final at = DateTime.tryParse(prefs.getString(_atKey) ?? '');
    return project == null || at == null ? null : PausedTimer(project, at);
  }

  /// Keeps [paused], or with null forgets the one kept.
  static Future<void> keep(PausedTimer? paused) async {
    final prefs = await SharedPreferences.getInstance();
    if (paused == null) {
      await prefs.remove(_projectKey);
      await prefs.remove(_atKey);
    } else {
      await prefs.setString(_projectKey, paused.projectId);
      await prefs.setString(_atKey, paused.at.toUtc().toIso8601String());
    }
  }
}
