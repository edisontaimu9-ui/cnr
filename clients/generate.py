"""Writes the JavaScript, Python and Dart clients from the API's own description.

    python3 clients/generate.py           # after a route for developers is added or changed
    python3 clients/generate.py --check   # says what is out of date, and changes nothing

It reads apps/web/public/openapi.json, which holds no route for admins, and names.json, which says
what each route is called. A new route gets a name by itself. A name never changes after that, because
somebody's program uses it. Only the files listed in `made()` are written; the rest is by hand.
"""

import argparse
import base64
import gzip
import hashlib
import io
import json
import keyword
import re
import tarfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = HERE.parent / "apps" / "web" / "public" / "openapi.json"
DOWNLOADS = "../apps/web/public/clients"  # from here; the docs offer these
VERBS = {"get": "list", "post": "create", "put": "replace", "patch": "update", "delete": "remove"}
NOTE = "Made by clients/generate.py. Do not edit it by hand."
# Dart's own words, and what every object already has
DART_WORDS = {"assert", "break", "case", "catch", "class", "const", "continue", "default", "do", "else", "enum", "extends", "false", "final", "finally", "for", "if", "in", "is", "new", "null", "rethrow", "return", "super", "switch", "this", "throw", "true", "try", "var", "void", "while", "with", "toString", "hashCode", "runtimeType", "noSuchMethod"}


# ── the routes ──────────────────────────────────────────────────────────────

def camel(*words):
    first, *rest = [w for word in words for w in re.split(r"[-_]", word.replace("$", "")) if w]
    return first[0].lower() + first[1:] + "".join(w[0].upper() + w[1:] for w in rest)


def snake(name):
    made = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()
    return made + "_" if keyword.iskeyword(made) else made


def dart(name):
    made = camel(name)
    return made + "_" if made in DART_WORDS else made


def suggested(method, path, taken):
    """A name for a route that has none: /carb-counting/foods is carbCounting.foods."""
    group, *rest = [part for part in path.split("/") if part]
    said = [part for part in rest if not part.startswith("{")]
    plain = camel(*said) if said else ("get" if rest and method == "get" else VERBS[method])
    for name in (plain, camel(method, *said, *(["by", *re.findall(r"\{(\w+)\}", path)] if rest else []))):
        if f"{camel(group)}.{name}" not in taken:
            return f"{camel(group)}.{name}"
    raise SystemExit(f"Give {method.upper()} {path} a name in names.json")


def resolved(spec, part):
    while "$ref" in part:
        found = spec
        for name in part["$ref"].removeprefix("#/").split("/"):
            found = found[name]
        part = found
    return part


def read():
    """(every name, {group: [route]}) from the API's description."""
    spec, names = json.loads(SPEC.read_text("utf-8")), json.loads((HERE / "names.json").read_text())
    routes, kept = {}, {}
    for path, methods in spec["paths"].items():
        for method, about in methods.items():
            key = f"{method.upper()} {path}"
            kept[key] = names.get(key) or suggested(method, path, {*names.values(), *kept.values()})
            if kept[key] == "root":
                continue
            group, name = kept[key].split(".")
            asked = [resolved(spec, p) for p in about.get("parameters", [])]
            routes.setdefault(group, []).append({
                "name": name, "method": method.upper(), "path": path, "route": key,
                "says": " ".join(about.get("summary", "").split()).replace("*/", "* /"),
                "inside": re.findall(r"\{(\w+)\}", path), "sends": method not in ("get", "delete"),
                "query": [(p["name"], p.get("schema", {}).get("type", "string"), p.get("required", False))
                          for p in asked if p["in"] == "query"]})
    gone = sorted(set(names) - set(kept))
    if gone:
        raise SystemExit(f"These routes are not in openapi.json any more: {', '.join(gone)}. Take them "
                         "out of names.json, and raise the clients' version.")
    return (dict(sorted(kept.items(), key=lambda item: item[1])),
            {group: sorted(routes[group], key=lambda r: r["name"]) for group in sorted(routes)})


# ── JavaScript ──────────────────────────────────────────────────────────────

def javascript(groups):
    table = {group: {r["name"]: r["route"] for r in routes} for group, routes in groups.items()}
    core = (HERE / "javascript" / "core.js").read_text("utf-8")
    core = core[core.index("\n\n") + 2:].replace("__ROUTES__", json.dumps(table, indent=2))
    start = 'const DEFAULT_BASE_URL = "https://api.chakudya.xyz";\n\n'
    own = ("\n// One with no key, for the routes that need none\n"
           "const chakudya = new ChakudyaClient();\n\n")
    names = "ChakudyaClient, ChakudyaApiError, chakudya, DEFAULT_BASE_URL"
    return {
        "javascript/index.js": f"// {NOTE}\n\n{start}{core}{own}export {{ {names} }};\n"
                               "export default chakudya;\n",
        "javascript/index.cjs": f"// {NOTE}\n\n{start}{core}{own}module.exports = {{ {names} }};\n"
                                "module.exports.default = chakudya;\n",
        "javascript/chakudya-client.js": (
            f"// {NOTE}\n// For a <script> tag: it gives window.ChakudyaClient.\n"
            f"(function (root) {{\n{start}{core}\n"
            "root.ChakudyaClient = ChakudyaClient;\nroot.ChakudyaApiError = ChakudyaApiError;\n"
            '})(typeof window === "undefined" ? globalThis : window);\n'),
        "javascript/index.d.ts": types(groups)}


TYPED = {  # the five written by hand in core.js
    "foods.autocomplete": "(q: string, options?: { maxResults?: number })",
    "packaged.scan": "(images: string[])",
    "rag.retrieve": '(query: string, options?: { context?: "both" | "clinical" | "general"; '
                    "topK?: number })",
    "memory.write": "(sessionId: string, content: string, options?: { kind?: string; "
                    "patientLabel?: string })",
    "memory.recall": "(sessionId: string, query: string, options?: { topK?: number })"}


def types(groups):
    kinds = {"integer": "number", "number": "number", "boolean": "boolean"}
    out = [f"// {NOTE}", """
export type Value = string | number | boolean | null | undefined;
export type Query = Record<string, Value | Value[]>;
export type Body = Record<string, any> | any[] | FormData;

export declare const DEFAULT_BASE_URL: string;

export interface ChakudyaClientOptions {
  /** Every route except GET / and GET /health needs one. */
  apiKey?: string | null;
  /** The older name of apiKey. */
  adminKey?: string | null;
  /** 20000 if left out. */
  timeoutMs?: number;
}

/** Any answer that is not a success. */
export declare class ChakudyaApiError extends Error {
  /** 0 when there was no answer at all. */
  status: number;
  body: any;
  /** Seconds to wait after a 429. */
  retryAfter: number | null;
  /** Quote this when you report a problem. */
  requestId: string | null;
}
"""]
    for group, routes in groups.items():
        out.append(f"export interface {group[0].upper()}{group[1:]} {{")
        for r in routes:
            out.append(f"  /** {r['says']} `{r['route']}` */")
            own = TYPED.get(f"{group}.{r['name']}")
            if not own:
                known = "; ".join(f'"{n}"{"" if need else "?"}: {kinds.get(kind, "string")}' if "-" in n
                                  else f"{n}{'' if need else '?'}: {kinds.get(kind, 'string')}"
                                  for n, kind, need in r["query"])
                need = any(need for *_, need in r["query"]) and not r["sends"]
                query = f"query{'' if need else '?'}: " + (f"{{ {known} }} & Query" if known else "Query")
                own = ", ".join([*(f"{p}: string | number" for p in r["inside"]),
                                 *(["body?: Body"] if r["sends"] else []), query])
                own = f"({own})"
            out.append(f"  {r['name']}{own}: Promise<any>;")
        out.append("}\n")
    out.append("export declare class ChakudyaClient {\n"
               "  constructor(baseUrl?: string, options?: ChakudyaClientOptions);\n"
               "  baseUrl: string;\n  apiKey: string | null;\n  timeoutMs: number;")
    out += [f"  {g}: {g[0].upper()}{g[1:]};" for g in groups]
    out.append("  /** The same as paediatric. */\n  pediatric: Paediatric;\n"
               "  /** What the API is and where its routes are. Needs no key. */\n"
               "  root(): Promise<any>;\n"
               "  /** One request to any route. */\n"
               "  request(method: string, path: string, options?: { query?: Query; body?: Body }): "
               "Promise<any>;\n}\n\nexport declare const chakudya: ChakudyaClient;\n"
               "export default chakudya;\n")
    return "\n".join(out)


# ── Python ──────────────────────────────────────────────────────────────────

PYTHON_OWN = {
    "foods.autocomplete": ("q, max_results=4",
                           ('return self._send("GET", "/foods/autocomplete", None, None, '
                           '{"q": q, "max_results": max_results})')),
    "packaged.scan": ("images", 'return self._send("POST", "/packaged/scan", {"images": images})'),
    "rag.retrieve": ('query, context="both", top_k=5',
                     ('return self._send("POST", "/rag/retrieve", {\n'
                     '            "query": query, "context": context, "top_k": top_k})')),
    "memory.write": ('session_id, content, kind="fact", patient_label=None',
                     ('body = {"session_id": session_id, "content": content, "kind": kind}\n'
                     "        if patient_label is not None:\n"
                     '            body["patient_label"] = patient_label\n'
                     '        return self._send("POST", "/memory/write", body)')),
    "memory.recall": ("session_id, query, top_k=5",
                      ('return self._send("POST", "/memory/recall", {\n'
                      '            "session_id": session_id, "query": query, "top_k": top_k})'))}


def python(groups):
    out = [f'"""The groups of routes. {NOTE}"""\n\nimport urllib.parse\n', '''
def _in_path(value):
    if value is None or value == "":
        raise ValueError("missing path parameter")
    return urllib.parse.quote(str(value), safe="")


class Group:
    def __init__(self, client):
        self._client = client

    def _send(self, method, path, body=None, params=None, query=None):
        return self._client.request(method, path, {**(params or {}), **(query or {})}, body)''']
    for group, routes in groups.items():
        out.append(f"\n\nclass {group[0].upper()}{group[1:]}(Group):")
        for r in routes:
            inside = [p + "_" if keyword.iskeyword(p) else p for p in r["inside"]]
            own = PYTHON_OWN.get(f"{group}.{r['name']}")
            if own:
                takes, does = own
            else:
                takes = ", ".join([*inside, *(["body=None"] if r["sends"] else []), "params=None",
                                   "**query"])
                path = r["path"]
                for known, name in zip(r["inside"], inside, strict=True):
                    path = path.replace(f"{{{known}}}", f"{{_in_path({name})}}")
                does = (f'return self._send("{r["method"]}", {"f" if inside else ""}"{path}", '
                        f"{'body' if r['sends'] else 'None'}, params, query)")
            asks = ", ".join(n + (" (needed)" if need else "") for n, _, need in r["query"])
            about = f'{r["says"]}\n\n        {r["route"]}' + (
                f"\n        Query: {asks}" if asks and not own else "")
            about = about.replace("\\", "\\\\").replace('"""', "'''")
            out.append(f'    def {snake(r["name"])}(self, {takes}):\n'
                       f'        """{about}\n        """\n        {does}\n')
        out[-1] = out[-1].rstrip("\n")
    out.append("\n\nGROUPS = {")
    out += [f'    "{snake(g)}": {g[0].upper()}{g[1:]},' for g in groups]
    return {"python/chakudya/routes.py": "\n".join(out) + "\n}\n"}


# ── Dart ────────────────────────────────────────────────────────────────────

DART_OWN = {
    "foods.lookup": "([Map<String, dynamic>? query]) =>\n"
                    "      _client.get('/foods/lookup', query: query);",
    "foods.autocomplete": "(String q, {int maxResults = 4}) =>\n"
                          "      _client.get('/foods/autocomplete', query: {'q': q, 'max_results': "
                          "maxResults});",
    "packaged.submit": "(Map<String, dynamic> body) =>\n"
                       "      _client.post('/packaged/submit', body: body);",
    "packaged.scan": "(List<String> images) =>\n"
                     "      _client.post('/packaged/scan', body: {'images': images});",
    "rag.retrieve": "(String query, {String context = 'both', int topK = 5}) =>\n"
                    "      _client.post('/rag/retrieve', body: {'query': query, 'context': context, "
                    "'top_k': topK});",
    "memory.write": "(String sessionId, String content,\n"
                    "          {String kind = 'fact', String? patientLabel}) =>\n"
                    "      _client.post('/memory/write', body: {\n"
                    "        'session_id': sessionId,\n        'content': content,\n"
                    "        'kind': kind,\n"
                    "        if (patientLabel != null) 'patient_label': patientLabel,\n      });",
    "memory.recall": "(String sessionId, String query, {int topK = 5}) =>\n"
                     "      _client.post('/memory/recall',\n"
                     "          body: {'session_id': sessionId, 'query': query, 'top_k': topK});"}


def dart_files(groups):
    out = [(f"// {NOTE}\n\nimport 'client.dart';\n\n"
           "String _inPath(Object value) => Uri.encodeComponent('$value');\n")]
    for group, routes in groups.items():
        kind = f"{group[0].upper()}{group[1:]}Api"
        out.append(f"/// The `{group}` routes.\nclass {kind} {{\n  {kind}(this._client);\n"
                   "  final ChakudyaClient _client;\n")
        for r in routes:
            own = DART_OWN.get(f"{group}.{r['name']}")
            if not own:
                inside, path = {p: dart(p) for p in r["inside"]}, r["path"].replace("$", r"\$")
                for known, name in inside.items():
                    path = path.replace(f"{{{known}}}", f"${{_inPath({name})}}")
                takes = "".join(f"Object {name}, " for name in inside.values())
                body = "Map<String, dynamic>? body, " if r["sends"] else ""
                own = (f"({takes}{{{body}Map<String, dynamic>? query}}) =>\n"
                       f"      _client.request('{r['method']}', '{path}', "
                       f"{'body: body, ' if r['sends'] else ''}query: query);")
            asks = ", ".join(f"`{n}`" + (" (needed)" if need else "") for n, _, need in r["query"])
            about = [r["says"], "", f"`{r['route']}`"] + (["", f"Query: {asks}"] if asks else [])
            out += [f"  /// {line}".rstrip() for line in about]
            out.append(f"  Future<dynamic> {dart(r['name'])}{own}\n")
        out.append("}\n")
    out.append("/// The groups, mixed into [ChakudyaClient].\nmixin ChakudyaGroups {\n"
               "  ChakudyaClient get _self => this as ChakudyaClient;\n")
    out += [f"  late final {g[0].upper()}{g[1:]}Api {dart(g)} = {g[0].upper()}{g[1:]}Api(_self);"
            for g in groups]
    out.append("\n  /// The API takes both spellings.\n  PaediatricApi get pediatric => paediatric;\n}\n")
    return {"dart/lib/src/generated.dart": "\n".join(out)}


# ── the packages that the docs offer ────────────────────────────────────────

def version():
    """The same in every client."""
    found = {json.loads((HERE / "javascript/package.json").read_text())["version"],
             re.search(r'^version = "(.+)"', (HERE / "python/pyproject.toml").read_text(), re.MULTILINE)[1],
             re.search(r'__version__ = "(.+)"', (HERE / "python/chakudya/client.py").read_text())[1],
             re.search(r"^version: (.+)", (HERE / "dart/pubspec.yaml").read_text(), re.MULTILINE)[1]}
    if len(found) > 1:
        raise SystemExit(f"The clients have different versions: {', '.join(sorted(found))}")
    return found.pop()


def packed(folder, names, text, root):
    """A .tar.gz of these files. npm and Dart both read it."""
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", mtime=0) as zipped, \
            tarfile.open(fileobj=zipped, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in names:
            data, entry = text(f"{folder}/{name}").encode(), tarfile.TarInfo(f"{root}{name}")
            entry.size, entry.mode = len(data), 0o644
            tar.addfile(entry, io.BytesIO(data))
    return out.getvalue()


def wheel(text, number):
    info = f"chakudya_sdk-{number}.dist-info"
    about = text("python/pyproject.toml")
    files = {f"chakudya/{n}": text(f"python/chakudya/{n}")
             for n in ("__init__.py", "client.py", "errors.py", "routes.py")}
    files |= {
        f"{info}/METADATA": (
            f"Metadata-Version: 2.1\nName: chakudya-sdk\nVersion: {number}\n"
            f"Summary: {re.search(r'^description = .(.+).$', about, re.MULTILINE)[1]}\nAuthor: Edison Taimu\n"
            "License: MIT\nRequires-Python: >=3.8\nDescription-Content-Type: text/markdown\n\n"
            + text("python/README.md")),
        f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: clients/generate.py\n"
                         "Root-Is-Purelib: true\nTag: py3-none-any\n",
        f"{info}/licenses/LICENSE": text("python/LICENSE")}
    record = []
    for name, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data.encode()).digest()).decode().rstrip("=")
        record.append(f"{name},sha256={digest},{len(data.encode())}")
    files[f"{info}/RECORD"] = "\n".join([*record, f"{info}/RECORD,,"]) + "\n"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zipped:
        for name, data in files.items():
            zipped.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def made():
    """{path from here: what should be in it}"""
    names, groups = read()
    files = {"names.json": json.dumps(names, indent=1) + "\n",
             **javascript(groups), **python(groups), **dart_files(groups)}

    def text(name):
        return files[name] if name in files else (HERE / name).read_text("utf-8")

    number = version()
    return files | {
        f"{DOWNLOADS}/chakudya-client.js": files["javascript/chakudya-client.js"],
        f"{DOWNLOADS}/chakudya-sdk-{number}.tgz": packed(
            "javascript", ["package.json", "README.md", "LICENSE", "index.js", "index.cjs", "index.d.ts",
                           "chakudya-client.js"], text, "package/"),
        f"{DOWNLOADS}/chakudya_sdk-{number}-py3-none-any.whl": wheel(text, number),
        f"{DOWNLOADS}/chakudya_sdk-dart-{number}.tar.gz": packed(
            "dart", ["pubspec.yaml", "README.md", "CHANGELOG.md", "LICENSE", "lib/chakudya_sdk.dart",
                     "lib/src/client.dart", "lib/src/generated.dart", "example/main.dart"], text,
            "chakudya_sdk/")}


def inside(data):
    """What a package holds: its bytes can differ from one computer to another."""
    if isinstance(data, str):
        return data
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as zipped:
            return {n: zipped.read(n) for n in zipped.namelist()}
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        return {m.name: tar.extractfile(m).read() for m in tar}


def outdated():
    """{path: what should be in it} for each file that is missing or old."""
    wrong = {}
    for name, data in made().items():
        path = HERE / name
        there = None
        if path.exists():
            there = path.read_text("utf-8") if isinstance(data, str) else path.read_bytes()
        if there is None or inside(there) != inside(data):
            wrong[name] = data
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="only say what is out of date")
    check, wrong = parser.parse_args().check, outdated()
    for name, data in wrong.items():
        print("out of date:" if check else "wrote", name)
        if not check:
            path = HERE / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data.encode() if isinstance(data, str) else data)
    if check and wrong:
        raise SystemExit("Run: python3 clients/generate.py")


if __name__ == "__main__":
    main()
