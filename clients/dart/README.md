# chakudya_sdk

Dart and Flutter client for the Chakudya Nutrition Registry (CNR), the open food and clinical nutrition
API of Malawi.

## Install

Download `https://chakudya.xyz/clients/chakudya_sdk-dart-2.0.0.tar.gz`, unpack it beside your app, and
add it to `pubspec.yaml`:

```yaml
dependencies:
  chakudya_sdk:
    path: ../chakudya_sdk
```

## Use

```dart
import 'package:chakudya_sdk/chakudya_sdk.dart';

final cnr = ChakudyaClient(apiKey: const String.fromEnvironment('CHAKUDYA_KEY'));

final maize = await cnr.foods.search(query: {'q': 'maize'});
final growth = await cnr.growth.assess(query: {'sex': 'girls', 'age_months': 12, 'weight_kg': 9});
final nsima = await cnr.foods.get(9);
```

- The path's parameters come first: `cnr.foods.get(9)`.
- GET and DELETE take `query:`. POST, PUT and PATCH take `body:`, and `query:` too.
- You get the answer's `data` (a `Map` or a `List`), or text for a CSV file.
- For a route that has no method: `cnr.request('GET', '/foods', query: {'limit': 5})`.

## Errors

Anything that is not a success throws `ChakudyaApiException`, with `statusCode` (0 when there was no
answer at all), `message`, `body`, `retryAfter` (seconds, after a 429) and `requestId` (quote it when you
report a problem).

## Keys

An app can be unpacked, so a key inside it is public. For an app that you publish, keep the key on a
server of your own and let the app ask that.
