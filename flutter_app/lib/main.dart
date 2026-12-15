/// Entry point of the Flutter Web app (M9).
///
/// Run (the API must be running on port 8000, see the root README):
///   cd flutter_app && flutter run -d chrome --web-port 8080
/// Port 8080 is not a choice: the API's CORS rule only allows that origin.
library;

import 'package:material_ui/material_ui.dart';

import 'api_client.dart';
import 'counter_screen.dart';

void main() {
  runApp(const CounterApp());
}

class CounterApp extends StatelessWidget {
  const CounterApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Smart Object Counter',
      theme: ThemeData(colorSchemeSeed: Colors.indigo),
      home: CounterScreen(api: ApiClient()),
    );
  }
}
