// Pete's box: a question longer than the server takes is not sent, and what
// was typed is not cut or cleared either. His section, coming back to the
// front: what changed elsewhere is on it, and nothing on it is lost.

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:beats_companion/screens/coach_screen.dart';
import 'package:beats_companion/services/coach_story.dart';
import 'package:beats_companion/services/sample_api.dart';
import 'package:beats_companion/state/timer_controller.dart';
import 'package:beats_companion/state/week_controller.dart';
import 'package:beats_companion/theme/sky.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/rendering.dart';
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

Map<String, dynamic> _said(String role, String content) => {'role': role, 'content': content};

/// Pete on a server whose answers change under the open section. Each read
/// answers with what is set here, waits for [gate], or fails when [down].
class _Server extends _Api {
  String? brief = '# The old brief';
  String? memory = '- One\n- Two';
  List<Map<String, dynamic>> chat = [_said('user', 'An old question'), _said('assistant', 'An old answer')];
  bool down = false;
  Completer<void>? gate;
  Object? sendFails;
  Completer<void>? writing;

  Future<T> _answer<T>(T now) async {
    final failing = down;
    await gate?.future;
    if (failing) throw const SocketException('No network');
    return now;
  }

  Map<String, dynamic> _letter(String body) =>
      {'date': '2026-10-14', 'created_at': DateTime(2026, 10, 14, 10, 14).toUtc().toIso8601String(), 'body': body};

  @override
  Future<Map<String, dynamic>?> getTodayBrief({required String? timezone}) =>
      _answer(brief == null ? null : _letter(brief!));

  @override
  Future<Map<String, dynamic>> generateBrief({required String? timezone}) async => _letter('# Written just now');

  @override
  Future<Map<String, dynamic>> getCoachMemory() => _answer({'content': memory});

  @override
  Future<List<Map<String, dynamic>>> getChatHistory({String? conversationId, int limit = 50}) =>
      _answer(conversationId == 'c' ? chat : const []);

  @override
  Stream<Map<String, dynamic>> streamChat(String message, {String? conversationId, required String? timezone}) async* {
    asked.add(message);
    if (sendFails != null) throw sendFails!;
    await writing?.future;
    yield {'type': 'text', 'text': 'A new answer'};
    yield {'type': 'done', 'conversation_id': 'c'};
  }
}

Future<void> _comeBack(WidgetTester tester) async {
  tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
  tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
  await tester.pumpAndSettle();
}

final _box = find.byType(TextField);

String _typed(WidgetTester tester) => tester.widget<TextField>(_box).controller!.text;

Future<_Api> _open(WidgetTester tester) => _openOn(tester, _Api());

Future<T> _openOn<T extends _Api>(WidgetTester tester, T api, {Size size = const Size(1600, 1200)}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  // Asked for before a question is sent; unanswered, the test would wait for the platform.
  tester.binding.defaultBinaryMessenger
      .setMockMethodCallHandler(const MethodChannel('flutter_timezone'), (_) async => null);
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

  group('coming back to the front', () {
    setUp(() => SharedPreferences.setMockInitialValues({'lifepete_coach_conversation': 'c'}));

    testWidgets('shows what was changed elsewhere, and keeps what is typed', (tester) async {
      final api = await _openOn(tester, _Server());
      expect(find.text('The old brief'), findsOneWidget);
      expect(find.text('An old answer'), findsOneWidget);
      await tester.enterText(_box, 'Half a quest');

      api
        ..brief = '# The new brief'
        ..memory = '- One'
        ..chat = [_said('user', 'A question on the web'), _said('assistant', 'Its answer')];
      await _comeBack(tester);
      expect(find.text('The new brief'), findsOneWidget);
      expect(find.text('Its answer'), findsOneWidget);
      expect(find.text('Remembers 1 thing'), findsOneWidget);
      expect(find.textContaining('old'), findsNothing);
      expect(_typed(tester), 'Half a quest');

      // Everything deleted on the web, and a day without a brief.
      api
        ..brief = null
        ..memory = null
        ..chat = [];
      await _comeBack(tester);
      expect(find.text('No brief yet today'), findsOneWidget);
      expect(find.text('Its answer'), findsNothing);
      expect(find.textContaining("Hi, I'm"), findsOneWidget);
      expect(find.textContaining('Remembers'), findsNothing);
    });

    testWidgets('an open memory shows the new one', (tester) async {
      final api = await _openOn(tester, _Server());
      await tester.tap(find.text('Remembers 2 things'));
      await tester.pumpAndSettle();
      expect(find.text('- One\n- Two'), findsOneWidget);

      api.memory = '- Three';
      await _comeBack(tester);
      expect(find.text('- Three'), findsOneWidget);
      expect(find.text('- One\n- Two'), findsNothing);

      api.memory = null;
      await _comeBack(tester);
      expect(find.textContaining("hasn't built any memory yet"), findsOneWidget);
    });

    testWidgets('a network that fails takes nothing away', (tester) async {
      final api = await _openOn(tester, _Server());
      api.down = true;
      await _comeBack(tester);
      expect(find.text('The old brief'), findsOneWidget);
      expect(find.text('An old answer'), findsOneWidget);
      expect(find.text('Remembers 2 things'), findsOneWidget);
    });

    testWidgets('a question sent before the conversation is in stays, with its answer', (tester) async {
      final api = await _openOn(tester, _Server());
      final gate = api.gate = Completer();
      await _comeBack(tester);
      await tester.enterText(_box, 'A new question');
      await tester.tap(find.byTooltip('Send'));
      await tester.pumpAndSettle();
      expect(find.text('A new answer'), findsOneWidget);
      gate.complete();
      await tester.pumpAndSettle();
      expect(find.text('A new question'), findsOneWidget);
      expect(find.text('A new answer'), findsOneWidget);
    });

    testWidgets('a conversation read while a reply is being written takes no question away', (tester) async {
      final api = await _openOn(tester, _Server());
      final writing = api.writing = Completer();
      await tester.enterText(_box, 'A new question');
      await tester.tap(find.byTooltip('Send'));
      await tester.pump();
      await _comeBack(tester);
      expect(find.text('A new question'), findsOneWidget);
      writing.complete();
      await tester.pumpAndSettle();
      expect(find.text('A new question'), findsOneWidget);
      expect(find.text('A new answer'), findsOneWidget);
    });

    testWidgets('a question that failed stays until the server has it', (tester) async {
      final api = await _openOn(tester, _Server());
      api.sendFails = const SocketException('No network');
      await tester.enterText(_box, 'A new question');
      await tester.tap(find.byTooltip('Send'));
      await tester.pumpAndSettle();
      await _comeBack(tester);
      expect(find.text('A new question'), findsOneWidget);
      expect(find.textContaining("Couldn't reach"), findsOneWidget);

      api.chat = [...api.chat, _said('user', 'A new question'), _said('assistant', 'Answered after all')];
      await _comeBack(tester);
      expect(find.text('A new question'), findsOneWidget);
      expect(find.text('Answered after all'), findsOneWidget);
      expect(find.textContaining("Couldn't reach"), findsNothing);
    });

    testWidgets('a brief written before the read is in stays', (tester) async {
      final api = await _openOn(tester, _Server()..brief = null);
      final gate = api.gate = Completer();
      await _comeBack(tester);
      await tester.tap(find.text("Write today's brief"));
      await tester.pumpAndSettle();
      gate.complete();
      await tester.pumpAndSettle();
      expect(find.text('Written just now'), findsOneWidget);
    });

    testWidgets('the conversation stays where it was scrolled to', (tester) async {
      final api = await _openOn(
        tester,
        _Server()..chat = [for (var i = 0; i < 40; i++) _said(i.isEven ? 'user' : 'assistant', 'Message $i')],
      );
      final chat = find.ancestor(of: find.text('Message 39'), matching: find.byType(Scrollable)).first;
      final position = tester.state<ScrollableState>(chat).position;
      await tester.drag(chat, const Offset(0, 600));
      await tester.pumpAndSettle();
      final at = position.pixels;
      expect(at, lessThan(position.maxScrollExtent));

      api.chat = [...api.chat, _said('user', 'Message 40')];
      await _comeBack(tester);
      expect(position.pixels, at);
    });
  });

  testWidgets('the date beside the brief fits a narrow phone, cut only where the text is large', (tester) async {
    // The app's own faces: the test font is far wider.
    final manifest = jsonDecode(await rootBundle.loadString('FontManifest.json')) as List;
    for (final family in manifest.cast<Map<String, dynamic>>()) {
      final loader = FontLoader(family['family'] as String);
      for (final font in (family['fonts'] as List).cast<Map<String, dynamic>>()) {
        loader.addFont(rootBundle.load(font['asset'] as String));
      }
      await tester.runAsync(loader.load);
    }
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    for (final scale in [1.0, 1.3, 1.5]) {
      tester.platformDispatcher.textScaleFactorTestValue = scale;
      await _openOn(tester, _Server(), size: const Size(360, 2400));
      expect(tester.takeException(), isNull, reason: 'at $scale');
      final date = tester.renderObject<RenderParagraph>(find.text('Wednesday · 10:14'));
      final whole = date.getMaxIntrinsicWidth(double.infinity) <= date.size.width;
      expect(whole, scale == 1.0, reason: 'at $scale');
    }
  });
}
