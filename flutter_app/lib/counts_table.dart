/// Final counts of a completed job (same content as the Streamlit results).
///
/// A StatelessWidget: it has no data of its own that changes. It only shows
/// the [counts] it is given; when the parent passes new counts, Flutter builds
/// a new CountsTable.
library;

import 'package:material_ui/material_ui.dart';

import 'models.dart';

class CountsTable extends StatelessWidget {
  const CountsTable({super.key, required this.counts});

  final Counts counts;

  @override
  Widget build(BuildContext context) {
    final big = Theme.of(context).textTheme.headlineMedium;
    Widget metric(String label, int value) => Expanded(
      child: Column(
        children: [
          Text(label),
          Text('$value', style: big),
        ],
      ),
    );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            metric('A->B', counts.aToB),
            metric('B->A', counts.bToA),
            metric('Total', counts.total),
          ],
        ),
        const SizedBox(height: 12),
        if (counts.byClass.isEmpty)
          const Text('No vehicle crossed the line.')
        else ...[
          const Text(
            'Per class (class = the track\'s majority class, ADR-0010)',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          DataTable(
            columns: const [
              DataColumn(label: Text('class')),
              DataColumn(label: Text('A->B'), numeric: true),
              DataColumn(label: Text('B->A'), numeric: true),
              DataColumn(label: Text('total'), numeric: true),
            ],
            rows: [
              for (final MapEntry(key: name, value: dirs)
                  in counts.byClass.entries)
                DataRow(
                  cells: [
                    DataCell(Text(name)),
                    DataCell(Text('${dirs['A->B'] ?? 0}')),
                    DataCell(Text('${dirs['B->A'] ?? 0}')),
                    DataCell(
                      Text('${(dirs['A->B'] ?? 0) + (dirs['B->A'] ?? 0)}'),
                    ),
                  ],
                ),
            ],
          ),
        ],
      ],
    );
  }
}
