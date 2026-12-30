// When the app offers a new version, and when it holds its tongue. Google
// Play itself is scripted: only a phone it installed the app on can ask it.

import 'package:beats_companion/services/app_updates.dart';
import 'package:beats_companion/theme/sky.dart';
import 'package:beats_companion/ui/update_note.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  late int? onPlay;
  late DateTime now;
  late int asked;
  var offline = false;

  AppUpdates updates({Future<bool> Function()? install}) => AppUpdates(
        look: () async {
          asked++;
          if (offline) throw Exception('no network');
          return onPlay;
        },
        install: install,
        now: () => now,
      );

  setUp(() {
    SharedPreferences.setMockInitialValues({});
    onPlay = 9;
    now = DateTime(2026, 12, 30, 9);
    asked = 0;
    offline = false;
  });

  test('"Not now" holds for that version, across launches, and not for the next', () async {
    final first = updates();
    await first.check();
    expect(first.offered, 9);
    await first.dismiss();
    expect(first.offered, isNull);

    final relaunched = updates();
    await relaunched.check();
    expect(relaunched.offered, isNull);

    onPlay = 10;
    now = now.add(const Duration(hours: 7));
    await relaunched.check();
    expect(relaunched.offered, 10);
  });

  test('an answer stands for hours, a failed question for no time', () async {
    final u = updates();
    offline = true;
    await u.check();
    expect(u.offered, isNull);

    offline = false;
    await u.check();
    expect(u.offered, 9);
    await u.check();
    expect(asked, 2);
  });

  testWidgets('the note is there only with a version to offer, and says when Play could not', (tester) async {
    Future<void> show(AppUpdates u) => tester.pumpWidget(MaterialApp(
          theme: buildSkyTheme(SkyPalette.afternoon, Brightness.light),
          home: Scaffold(body: UpdateNote(key: ValueKey(u), updates: u)),
        ));

    onPlay = null;
    await show(updates());
    await tester.pumpAndSettle();
    expect(find.text('Update'), findsNothing);

    onPlay = 9;
    await show(updates(install: () async => throw Exception('refused')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Update'));
    await tester.pumpAndSettle();
    expect(find.text('Open Google Play'), findsOneWidget);
  });
}
