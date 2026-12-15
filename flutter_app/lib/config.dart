/// The ONE place for the API address (docs/02, ADR-0015).
///
/// Default: the FastAPI app on this laptop (`uvicorn api.main:app --port 8000`).
/// Another address without editing code:
///   flutter run -d chrome --web-port 8080 --dart-define=API_BASE_URL=http://localhost:9000
/// (The API's CORS rule only allows pages served from http://localhost:8080.)
const String apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://localhost:8000',
);
