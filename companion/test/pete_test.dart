import 'package:beats_companion/ui/pete.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

/// Every mood in both crops is an asset the bundle holds and flutter_svg can
/// parse. A mood the generator stopped writing, a renamed file or a broken
/// one would otherwise show as an empty square, with nothing failing. (A
/// filter would not fail here: flutter_svg drops it without a word, which is
/// why scripts/gen_pete.py draws the outline as shapes.)
void main() {
  for (final crop in PeteCrop.values) {
    for (final mood in PeteMood.values) {
      final asset = Pete.asset(mood, crop);

      testWidgets('$asset loads and draws', (tester) async {
        // The decode runs off the test's fake clock, so give it real time.
        final picture = await tester.runAsync(() => vg.loadPicture(SvgAssetLoader(asset), null));
        expect(picture!.size.isEmpty, isFalse);
        picture.picture.dispose();

        await tester.pumpWidget(MaterialApp(home: Center(child: Pete(mood: mood, crop: crop, size: 48))));
        await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
        await tester.pump();

        expect(tester.takeException(), isNull);
        expect(tester.getSize(find.byType(Pete)), const Size.square(48));
      });
    }
  }

  testWidgets('Pete is silent to a screen reader unless given a label', (tester) async {
    final semantics = tester.ensureSemantics();
    await tester.pumpWidget(const MaterialApp(
      home: Column(children: [
        Pete(),
        Pete(mood: PeteMood.thinking, semanticLabel: 'Pete is thinking'),
      ]),
    ));
    expect(find.bySemanticsLabel('Pete is thinking'), findsOneWidget);
    expect(find.bySemanticsLabel(RegExp('Pete')), findsOneWidget);
    semantics.dispose();
  });
}
