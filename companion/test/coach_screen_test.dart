// Pete's box: a question longer than the server takes is not sent, and what
// was typed is not cut or cleared either.

import 'package:beats_companion/screens/coach_screen.dart';
import 'package:beats_companion/services/coach_story.dart';
import 'package:beats_companion/services/sample_api.dart';
import 'package:beats_companion/state/timer_controller.dart';
import 'package:beats_companion/state/week_controller.dart';
import 'package:beats_companion/theme/sky.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _Api extends SampleApi {
  final asked = <String>[];

  @override
  Stream<Map<String, dynamic>> streamChat(String message, {String? conversationId, required String? timezone}) async* {
    asked.add(message);
    yield {'type': 'done', 'conversation_id': 'c'};
  }
}

final _box = find.byType(TextField);

String _typed(WidgetTester tester) => tester.widget<TextField>(_box).controller!.text;

Future<_Api> _open(WidgetTester tester) async {
  tester.view.physicalSize = const Size(1600, 1200);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  // Asked for before a question is sent; unanswered, the test would wait for the platform.
  tester.binding.defaultBinaryMessenger
      .setMockMethodCallHandler(const MethodChannel('flutter_timezone'), (_) async => null);
  final api = _Api();
  final timer = TimerController(api);
  addTearDown(timer.dispose);
  await tester.pumpWidget(MaterialApp(
    theme: buildSkyTheme(SkyPalette.afternoon, Brightness.light),
    home: Scaffold(body: CoachScreen(client: api, timer: timer, week: WeekController(api, timer))),
  ));
  await tester.pumpAndSettle();
  return api;
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('a question too long stays in the box, which says by how much', (tester) async {
    final api = await _open(tester);
    final long = 'a' * (maxQuestionLength + 1234);
    await tester.enterText(_box, long);
    await tester.pumpAndSettle();
    final said = questionTooLong(long)!;
    expect(said, endsWith('This is 1,234 too many.'));
    expect(find.text(said), findsOneWidget);
    expect(tester.takeAnnouncements().map((a) => a.message), [said]);
    await tester.enterText(_box, '${long}a');
    expect(tester.takeAnnouncements(), isEmpty);
    await tester.enterText(_box, long);
    await tester.tap(find.byTooltip('Send'));
    await tester.sendKeyEvent(LogicalKeyboardKey.enter);
    await tester.pumpAndSettle();
    expect(_typed(tester) == long, isTrue);
    expect(api.asked, isEmpty);

    // A suggestion is asked without it.
    await tester.tap(find.text("How's my week going?"));
    await tester.pumpAndSettle();
    expect(_typed(tester) == long, isTrue);
    expect(api.asked, ["How's my week going?"]);

    final longest = '🙂' * maxQuestionLength;
    await tester.enterText(_box, longest);
    await tester.pumpAndSettle();
    expect(find.textContaining('too many'), findsNothing);
    await tester.sendKeyEvent(LogicalKeyboardKey.enter);
    await tester.pumpAndSettle();
    expect(_typed(tester), isEmpty);
    expect(api.asked.last == longest, isTrue);
  });

  testWidgets('he says that he is an AI and can be wrong, once there is a conversation too', (tester) async {
    await _open(tester);
    await tester.tap(find.text("How's my week going?"));
    await tester.pumpAndSettle();
    expect(find.textContaining("Hi, I'm"), findsNothing);
    expect(find.textContaining('is an AI and can be wrong'), findsOneWidget);
  });

  testWidgets('the Enter that takes a word from an input method sends nothing', (tester) async {
    final api = await _open(tester);
    Future<void> enterAfter(TextEditingValue typed) async {
      await tester.showKeyboard(_box);
      tester.testTextInput.updateEditingValue(typed);
      await tester.pump();
      await tester.sendKeyEvent(LogicalKeyboardKey.enter);
      await tester.pumpAndSettle();
    }

    await enterAfter(const TextEditingValue(text: '先週のじかん', composing: TextRange(start: 3, end: 6)));
    expect(api.asked, isEmpty);
    // A word begun and deleted again: the Mac leaves it open, and empty.
    await enterAfter(const TextEditingValue(text: '先週の時間', composing: TextRange(start: 5, end: 5)));
    expect(api.asked, ['先週の時間']);
  });
}
