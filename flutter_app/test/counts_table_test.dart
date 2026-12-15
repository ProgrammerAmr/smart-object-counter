import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:smart_counter_web/counts_table.dart';
import 'package:smart_counter_web/models.dart';

Future<void> show(WidgetTester tester, Counts counts) => tester.pumpWidget(
  MaterialApp(
    home: Scaffold(body: CountsTable(counts: counts)),
  ),
);

void main() {
  testWidgets('shows directions, total and one row per class', (tester) async {
    await show(
      tester,
      const Counts(
        byDirection: {'A->B': 1, 'B->A': 25},
        byClass: {
          'car': {'A->B': 1, 'B->A': 24},
          'truck': {'A->B': 0, 'B->A': 1},
        },
        total: 26,
      ),
    );

    expect(find.text('25'), findsNWidgets(2)); // B->A metric + car total
    expect(find.text('26'), findsOneWidget); // total metric
    expect(find.text('car'), findsOneWidget);
    expect(find.text('truck'), findsOneWidget);
    expect(find.text('24'), findsOneWidget); // car B->A
    expect(find.text('No vehicle crossed the line.'), findsNothing);
  });

  testWidgets('no class row when nothing crossed', (tester) async {
    await show(
      tester,
      const Counts(byDirection: {'A->B': 0, 'B->A': 0}, byClass: {}, total: 0),
    );
    expect(find.text('No vehicle crossed the line.'), findsOneWidget);
    expect(find.byType(DataTable), findsNothing);
  });
}
