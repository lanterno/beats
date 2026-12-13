// What the poller reads off `/api/coach/nudges` before raising anything,
// and which Settings switch each kind answers to.

import 'package:beats_companion/services/notification_poller.dart';
import 'package:beats_companion/state/prefs.dart';
import 'package:beats_companion/ui/pete.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  group('parseNudge', () {
    const whole = {
      'key': 'goal_met:p1:2026-W50',
      'kind': 'goal_met',
      'mood': 'joy',
      'title': 'Kite: week\'s goal met',
      'body': '20h on Kite this week.',
      'project_id': 'p1',
    };

    test('reads a whole nudge, its words as they come', () {
      final nudge = parseNudge(Map.of(whole))!;
      expect(nudge.key, 'goal_met:p1:2026-W50');
      expect(nudge.kind, 'goal_met');
      expect(nudge.title, 'Kite: week\'s goal met');
      expect(nudge.body, '20h on Kite this week.');
      expect(nudge.mood, PeteMood.joy);
    });

    test('needs no mood or project, and without a mood Pete is at rest', () {
      final late = Map<String, dynamic>.of(whole)
        ..remove('mood')
        ..['project_id'] = null;
      expect(parseNudge(late)?.mood, PeteMood.happy);
    });

    test('a mood this build does not draw is Pete at rest', () {
      for (final mood in ['proud', '', 42]) {
        final odd = Map<String, dynamic>.of(whole)..['mood'] = mood;
        expect(parseNudge(odd)?.mood, PeteMood.happy, reason: 'mood = $mood');
      }
    });

    for (final field in ['key', 'kind', 'title', 'body']) {
      test('skips a nudge whose $field is missing, blank or not text', () {
        for (final value in [null, '', '  ', 42]) {
          final broken = Map<String, dynamic>.of(whole)..[field] = value;
          expect(parseNudge(broken), isNull, reason: '$field = $value');
        }
        expect(parseNudge(Map<String, dynamic>.of(whole)..remove(field)), isNull);
      });
    }
  });

  group('nudge switches', () {
    test('the two balance kinds answer to one switch', () {
      expect(Prefs.nudgeSwitch('balance_high'), Prefs.nudgeSwitch('balance_owed'));
      expect(Prefs.nudgeSwitch('balance_high'), isNot(Prefs.nudgeSwitch('goal_met')));
    });

    test('turning a switch off holds back its kinds and no other', () async {
      SharedPreferences.setMockInitialValues({Prefs.notifyBalance: false});
      final p = await Prefs.load();
      expect(p.nudgeOn('balance_high'), isFalse);
      expect(p.nudgeOn('balance_owed'), isFalse);
      expect(p.nudgeOn('goal_slipping'), isTrue);
      expect(p.anyNudgeOn, isTrue);
    });

    test('a kind this build has no switch for is never raised', () async {
      SharedPreferences.setMockInitialValues({});
      final p = await Prefs.load();
      expect(Prefs.nudgeSwitch('brief_ready'), isNull);
      expect(p.nudgeOn('brief_ready'), isFalse);
    });

    test('the old all-notifications switch, turned off, keeps the nudges off', () async {
      SharedPreferences.setMockInitialValues({'beats_notifications_enabled': false});
      final p = await Prefs.load();
      expect(p.anyNudgeOn, isFalse);
    });
  });
}
