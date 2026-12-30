// "Stopped earlier?" against a scripted API: the picked time is the one that
// reaches it, and a timer that changed while the question was open is left
// alone. Which moment a clock time means is past_session_test's business.

import 'package:beats_companion/screens/timer_actions.dart';
import 'package:beats_companion/services/api_client.dart';
import 'package:beats_companion/state/timer_controller.dart';
import 'package:beats_companion/theme/sky.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _Api extends ApiClient {
  _Api() : super(baseUrl: 'http://test');

  final stops = <DateTime>[];
  final projects = [
    {'id': 'p1', 'name': 'Northwind', 'color': '#4F8FD6', 'kind': 'day_job'},
    {'id': 'p2', 'name': 'Studio Kite', 'color': '#E07A5F', 'kind': 'freelance'},
  ];
  late Map<String, dynamic> status = {
    'isBeating': true,
    'project': projects.first,
    'since': DateTime.now().toUtc().subtract(const Duration(hours: 2)).toIso8601String(),
  };

  @override
  Future<Map<String, dynamic>> getTimerStatus() async => status;

  @override
  Future<List<Map<String, dynamic>>> getProjects() async => projects;

  @override
  Future<Map<String, dynamic>> stopTimer({String? stopTime, ExpectedBeat? expected, String? clientId}) async {
    stops.add(DateTime.parse(stopTime!));
    final beat = {'id': 'b1', 'project_id': 'p1', 'start': status['since'], 'end': stopTime};
    status = {'isBeating': false};
    return beat;
  }
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  Future<void> run(WidgetTester tester, Future<void> Function(_Api, TimerController) body) async {
    tester.view.physicalSize = const Size(1170, 2532);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final api = _Api();
    final timer = TimerController(api);
    try {
      await timer.refresh();
      await tester.pumpWidget(MaterialApp(
        theme: buildSkyTheme(SkyPalette.afternoon, Brightness.light),
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context).copyWith(alwaysUse24HourFormat: true),
          child: child!,
        ),
        home: Scaffold(
          body: Builder(
            builder: (context) => TextButton(
              onPressed: () => TimerActions.stopEarlier(context, timer),
              child: const Text('ask'),
            ),
          ),
        ),
      ));
      await tester.tap(find.text('ask'));
      await tester.pumpAndSettle();
      await body(api, timer);
    } finally {
      timer.dispose();
    }
  }

  Future<void> pick(WidgetTester tester, DateTime t) async {
    await tester.tap(find.byIcon(Icons.keyboard_outlined));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).first, '${t.hour}');
    await tester.enterText(find.byType(TextField).last, '${t.minute}');
    await tester.tap(find.text('Stop'));
    await tester.pumpAndSettle();
  }

  testWidgets('stops at the time picked', (tester) async {
    await run(tester, (api, timer) async {
      final t = DateTime.now().subtract(const Duration(minutes: 45));
      await pick(tester, t);
      expect(api.stops.single.toLocal(), DateTime(t.year, t.month, t.day, t.hour, t.minute));
      expect(timer.running, isFalse);
      expect(find.textContaining('logged to Northwind'), findsOneWidget);
    });
  });

  testWidgets('a time before the start stops nothing', (tester) async {
    await run(tester, (api, timer) async {
      await pick(tester, DateTime.now().subtract(const Duration(hours: 3)));
      expect(api.stops, isEmpty);
      expect(timer.running, isTrue);
      expect(find.textContaining('Pick a time between'), findsOneWidget);
    });
  });

  testWidgets('a timer switched elsewhere meanwhile is left running', (tester) async {
    await run(tester, (api, timer) async {
      api.status = {
        ...api.status,
        'project': api.projects.last,
      };
      await timer.refresh();
      await pick(tester, DateTime.now().subtract(const Duration(minutes: 45)));
      expect(api.stops, isEmpty);
      expect(timer.current?.id, 'p2');
    });
  });
}
