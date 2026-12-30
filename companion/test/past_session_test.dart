import 'package:beats_companion/services/past_session.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final now = DateTime(2026, 10, 14, 15, 0);
  DateTime at(int h, [int m = 0]) => DateTime(2026, 10, 14, h, m);

  group('pastSessionProblem', () {
    test('a past hour with nothing else on it is fine', () {
      expect(pastSessionProblem(at(9), at(10, 30), now), isNull);
    });

    test('a session that ends in the future is a timer, not a log', () {
      expect(pastSessionProblem(at(14), at(15, 30), now), contains('future'));
    });

    test('more than 16 hours is refused', () {
      expect(pastSessionProblem(DateTime(2026, 10, 13, 7), at(0), now), contains('16 hours'));
    });

    test('touching another session is fine; overlapping it is not', () {
      final spans = [DaySpan(at(9, 41), at(11, 5), 'Northwind')];
      expect(pastSessionProblem(at(8), at(9, 41), now, existing: spans), isNull);
      expect(pastSessionProblem(at(11, 5), at(12), now, existing: spans), isNull);
      expect(pastSessionProblem(at(11), at(12), now, existing: spans), 'That overlaps 9:41–11:05 on Northwind.');
    });

    test('the running session counts up to now', () {
      final running = [DaySpan(at(13), null, 'Studio Kite')];
      expect(pastSessionProblem(at(14), at(14, 30), now, existing: running), 'That overlaps 13:00–now on Studio Kite.');
      expect(pastSessionProblem(at(12), at(13), now, existing: running), isNull);
    });
  });

  group('sessionTimes', () {
    test('an end before the start runs past midnight', () {
      final (start, end) = sessionTimes(DateTime(2026, 10, 13), (23, 30), (0, 45));
      expect(start, DateTime(2026, 10, 13, 23, 30));
      expect(end, DateTime(2026, 10, 14, 0, 45));
    });

    test('an ordinary range stays on its day', () {
      final (start, end) = sessionTimes(DateTime(2026, 10, 14), (9, 0), (10, 30));
      expect(end.difference(start), const Duration(minutes: 90));
    });
  });

  group('stopTimeAt', () {
    test('a time since the start is that time today', () {
      expect(stopTimeAt(at(9), 12, 30, now), at(12, 30));
    });

    test('a start in UTC is read in local time', () {
      expect(stopTimeAt(at(9).toUtc(), 12, 30, now), at(12, 30));
    });

    test('before the start, at it, or still to come is no time to stop', () {
      expect(stopTimeAt(at(9), 8, 59, now), isNull);
      expect(stopTimeAt(at(9), 9, 0, now), isNull);
      expect(stopTimeAt(at(9), 15, 1, now), isNull);
      expect(stopTimeAt(at(9), 15, 0, now), now);
    });

    test('a timer left on overnight stops on the evening or the morning picked', () {
      final evening = DateTime(2026, 10, 13, 20);
      expect(stopTimeAt(evening, 22, 15, now), DateTime(2026, 10, 13, 22, 15));
      expect(stopTimeAt(evening, 0, 30, now), at(0, 30));
    });

    test('a timer left on for days stops on the day it started', () {
      expect(stopTimeAt(DateTime(2026, 10, 11, 14), 17, 30, now), DateTime(2026, 10, 11, 17, 30));
    });
  });
}
