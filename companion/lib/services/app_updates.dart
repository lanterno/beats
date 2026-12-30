import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:in_app_update/in_app_update.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Whether Google Play has a newer version of the app than the one running,
/// and the way to install it. Play answers for the track this phone is on,
/// so a tester hears of a test build and nobody else does.
///
/// Android only, and only for an app Play installed: every other build is
/// never told of one.
class AppUpdates extends ChangeNotifier {
  static final instance = AppUpdates();

  /// The version code "Not now" was said to.
  static const _dismissedKey = 'lifepete_update_dismissed';

  /// How long an answer stands. The app is opened many times a day, and a
  /// release happens every few days at most.
  static const _standsFor = Duration(hours: 6);

  final Future<int?> Function() _look;
  final Future<bool> Function() _install;
  final DateTime Function() _now;

  AppUpdates({Future<int?> Function()? look, Future<bool> Function()? install, DateTime Function()? now})
      : _look = look ?? _askPlay,
        _install = install ?? _updateThroughPlay,
        _now = now ?? DateTime.now;

  /// The newer version's code, null when there is none to offer.
  int? get offered => _offered;
  int? _offered;
  DateTime? _asked;

  /// Asks again, unless the last answer still stands. A phone without Play,
  /// or without a network, has nothing to say: it is asked again next time.
  Future<void> check() async {
    final asked = _asked, now = _now();
    if (asked != null && now.difference(asked) < _standsFor) return;
    _asked = now;
    int? found;
    try {
      found = await _look();
      if (found != null) {
        final prefs = await SharedPreferences.getInstance();
        if (prefs.getInt(_dismissedKey) == found) found = null;
      }
    } catch (_) {
      _asked = null;
      return;
    }
    _offer(found);
  }

  /// "Not now": this version is not offered again, the next one is.
  Future<void> dismiss() async {
    final code = _offered;
    if (code == null) return;
    _offer(null);
    await (await SharedPreferences.getInstance()).setInt(_dismissedKey, code);
  }

  /// Hands over to Play, which asks, installs and opens the app again. False
  /// when Play couldn't; true also when the person changed their mind there.
  Future<bool> install() async {
    try {
      return await _install();
    } catch (_) {
      return false;
    }
  }

  void _offer(int? code) {
    if (_offered == code) return;
    _offered = code;
    notifyListeners();
  }
}

Future<int?> _askPlay() async {
  if (!Platform.isAndroid) return null;
  final info = await InAppUpdate.checkForUpdate();
  final waiting = switch (info.updateAvailability) {
    UpdateAvailability.updateAvailable => info.immediateUpdateAllowed,
    // One begun earlier and cut short, by a closed app or a lost network.
    UpdateAvailability.developerTriggeredUpdateInProgress => true,
    _ => false,
  };
  return waiting ? info.availableVersionCode : null;
}

Future<bool> _updateThroughPlay() async {
  // An answer from Play starts one update; a second try needs a new one.
  await InAppUpdate.checkForUpdate();
  return await InAppUpdate.performImmediateUpdate() != AppUpdateResult.inAppUpdateFailed;
}
