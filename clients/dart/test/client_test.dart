import 'dart:convert';

import 'package:chakudya_sdk/chakudya_sdk.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:test/test.dart';

ChakudyaClient make(http.Response Function(http.Request) handler) => ChakudyaClient(
      apiKey: 'cnr_test',
      httpClient: MockClient((req) async => handler(req)),
    );

http.Response jsonRes(Object body, [int status = 200]) =>
    http.Response(jsonEncode(body), status, headers: {'content-type': 'application/json'});

void main() {
  test('GET sends the bearer key and query, and unwraps data', () async {
    late http.Request seen;
    final c = make((req) {
      seen = req;
      return jsonRes({'status': 'success', 'data': [1, 2]});
    });
    final r = await c.foods.search(query: {'q': 'maize', 'empty': ''});
    expect(r, [1, 2]);
    expect(seen.method, 'GET');
    expect(seen.url.path, '/foods/search');
    expect(seen.url.queryParameters, {'q': 'maize'});
    expect(seen.headers['Authorization'], 'Bearer cnr_test');
  });

  test('POST sends a JSON body', () async {
    late http.Request seen;
    final c = make((req) {
      seen = req;
      return jsonRes({'status': 'success', 'data': {'ok': true}});
    });
    final r = await c.activityEnergy.calculate(body: {'sex': 'female', 'age_months': 12, 'weight_kg': 9});
    expect(r, {'ok': true});
    expect(seen.method, 'POST');
    expect(seen.url.path, '/activity-energy/calculate');
    expect(jsonDecode(seen.body)['age_months'], 12);
    expect(seen.headers['Content-Type'], 'application/json');
  });

  test('path parameters are encoded', () async {
    late http.Request seen;
    final c = make((req) {
      seen = req;
      return jsonRes({'status': 'success', 'data': {}});
    });
    await c.foods.get('a b/c');
    expect(seen.url.toString(), contains('/foods/a%20b%2Fc'));
  });

  test('an error has the status, the wait and the request id', () async {
    final c = make((_) => http.Response(
          jsonEncode({'status': 'error', 'message': 'Slow down'}),
          429,
          headers: {'content-type': 'application/json', 'retry-after': '7', 'x-request-id': 'r1'},
        ));
    await expectLater(
      c.foods.list(),
      throwsA(isA<ChakudyaApiException>()
          .having((e) => e.statusCode, 'statusCode', 429)
          .having((e) => e.message, 'message', 'Slow down')
          .having((e) => e.retryAfter, 'retryAfter', 7)
          .having((e) => e.requestId, 'requestId', 'r1')),
    );
  });

  test('a FHIR error says what is wrong', () async {
    final c = make((_) => jsonRes({
          'resourceType': 'OperationOutcome',
          'issue': [
            {'diagnostics': 'Missing sex'}
          ]
        }, 422));
    await expectLater(
      c.request('POST', r'/fhir/Condition/$diagnose', body: {'x': 1}),
      throwsA(isA<ChakudyaApiException>().having((e) => e.message, 'message', 'Missing sex')),
    );
  });

  test('non-JSON replies come back as text', () async {
    final c = make((_) => http.Response('a,b\n1,2', 200, headers: {'content-type': 'text/csv'}));
    expect(await c.export.reference(), 'a,b\n1,2');
  });

  test('pediatric is an alias of paediatric', () {
    final c = make((_) => jsonRes({}));
    expect(identical(c.pediatric, c.paediatric), isTrue);
  });
}
