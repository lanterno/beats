// The Flow screen counts where attention went from the readings it has
// loaded for the chart.

import 'package:beats_companion/screens/flow_screen.dart';
import 'package:beats_companion/services/sample_api.dart';
import 'package:beats_companion/theme/sky.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _Api extends SampleApi {
  final List<String?> categories;
  _Api(this.categories);

  /// One reading a minute from the start of the day asked for.
  @override
  Future<List<Map<String, dynamic>>> getFlowWindows(String start, String end) async => [
        for (final (i, category) in categories.indexed)
          {
            'window_start': DateTime.parse(start).add(Duration(minutes: i)).toIso8601String(),
            'flow_score': 0.6,
            'dominant_category': ?category,
          },
      ];
}

Future<void> _open(WidgetTester tester, List<String?> categories) async {
  tester.view.physicalSize = const Size(1200, 1600);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(
    theme: buildSkyTheme(SkyPalette.afternoon, Brightness.light),
    home: Scaffold(body: FlowScreen(client: _Api(categories))),
  ));
  await tester.pumpAndSettle();
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('where attention went is counted from the day\'s readings', (tester) async {
    await _open(tester, ['coding', 'coding', 'coding', 'browser', 'drift']);
    expect(find.text('Where your attention went'), findsOneWidget);
    for (final said in ['Coding', '75%', 'Browser', '25%']) {
      expect(find.text(said), findsOneWidget);
    }
  });

  testWidgets('readings that name no kind of app leave the panel out', (tester) async {
    await _open(tester, [null, '']);
    expect(find.text('Through the day'), findsOneWidget);
    expect(find.text('Where your attention went'), findsNothing);
  });
}
