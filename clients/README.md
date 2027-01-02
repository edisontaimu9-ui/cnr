# Clients

The registry's API for JavaScript, Python and Dart.

| Folder | Package | What is written by hand |
|---|---|---|
| `javascript` | `chakudya-sdk` | `core.js`, `package.json`, the tests |
| `python` | `chakudya-sdk` (`import chakudya`) | `client.py`, the tests |
| `dart` | `chakudya_sdk` | `lib/src/client.dart`, the tests |

The methods come from `apps/web/public/openapi.json`, which holds only routes for developers. After you
change it, or anything here, run:

```
python3 clients/generate.py
```

`names.json` says what each route is called. A new route gets a name by itself; change it there before you
push, because after that somebody's program uses it. The script also packs the files that the docs offer,
in `apps/web/public/clients`. `apps/api/tests/test_clients.py` fails when something is out of date.

To release a change, raise the version in `javascript/package.json`, `python/pyproject.toml`,
`python/chakudya/client.py` and `dart/pubspec.yaml`, in the READMEs and in the docs
(`apps/web/src/docs/guides.tsx`), and remove the older files from `apps/web/public/clients`.
