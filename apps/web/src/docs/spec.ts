/** Reads an OpenAPI file into what the pages show. Used when the site is built, and by the admin pages. */

export interface Schema {
  $ref?: string; type?: string; format?: string; nullable?: boolean; description?: string; enum?: unknown[]; example?: unknown; default?: unknown; minimum?: number;
  properties?: Record<string, Schema>; required?: string[]; items?: Schema; allOf?: Schema[]; oneOf?: Schema[]; anyOf?: Schema[]; additionalProperties?: unknown;
}
interface Param { $ref?: string; name: string; in: string; required?: boolean; description?: string; schema?: Schema; example?: unknown }
interface Content { "application/json"?: { schema?: Schema; example?: unknown }; "multipart/form-data"?: { schema?: Schema } }
interface Response { $ref?: string; description?: string; content?: Content }
interface Operation {
  tags?: string[]; summary?: string; description?: string; deprecated?: boolean; security?: unknown[]; parameters?: Param[];
  requestBody?: { $ref?: string; content?: Content }; responses?: Record<string, Response>; "x-rate-limit"?: number;
}
export interface Spec { info: { version: string }; tags?: { name: string; description?: string }[]; paths: Record<string, Record<string, Operation>>; components?: { schemas?: Record<string, Schema> } }

export interface Field { name: string; type: string; says: string; required: boolean }
export interface Input extends Field { where: "path" | "query"; sample: string }
export interface Route {
  method: string; path: string; slug: string; tag: string; title: string; says: string; old: boolean; open: boolean; limit: number;
  inputs: Input[]; fields: Field[]; body: unknown; form: boolean; answers: { code: string; says: string; example: unknown }[];
}

const METHODS = ["get", "post", "put", "patch", "delete"];

export function follow<T extends { $ref?: string }>(spec: Spec, node: T | undefined): T | undefined {
  for (let i = 0; node?.$ref && i < 20; i++) node = node.$ref.slice(2).split("/").reduce<unknown>((at, key) => (at as Record<string, unknown> | undefined)?.[key], spec) as T | undefined;
  return node;
}

/** One schema with the parts of its allOf put together. */
export function whole(spec: Spec, node: Schema | undefined): Schema {
  const found = follow(spec, node) ?? {};
  return (found.allOf ?? []).reduce<Schema>((all, part) => {
    const p = whole(spec, part);
    return { ...p, ...all, properties: { ...p.properties, ...all.properties }, required: [...(all.required ?? []), ...(p.required ?? [])] };
  }, { ...found, allOf: undefined });
}

export function typeOf(spec: Spec, node: Schema | undefined): string {
  if (!node) return "any";
  const named = node.$ref?.split("/").pop();
  if (named) return named;
  if (node.allOf?.length === 1) return typeOf(spec, node.allOf[0]);
  const some = node.oneOf ?? node.anyOf;
  if (some) return some.map((s) => typeOf(spec, s)).join(" or ");
  if (node.enum) return node.enum.join(" | ");
  if (node.type === "array") return `list of ${typeOf(spec, node.items)}`;
  return `${node.type ?? "object"}${node.format ? ` (${node.format})` : ""}`;
}

/** A value of the right shape, from the examples in the file. Nothing in it is real. */
export function exampleOf(spec: Spec, node: Schema | undefined, depth = 0): unknown {
  const s = follow(spec, node);
  if (!s || depth > 6) return null;
  if (s.example !== undefined) return s.example;
  if (s.allOf) return exampleOf(spec, whole(spec, s), depth + 1);
  const some = s.oneOf ?? s.anyOf;
  if (some) return exampleOf(spec, some[0], depth + 1);
  if (s.default !== undefined) return s.default;
  if (s.enum) return s.enum[0];
  if (s.type === "object" || s.properties) return Object.fromEntries(Object.entries(s.properties ?? {}).map(([k, v]) => [k, exampleOf(spec, v, depth + 1)]));
  if (s.type === "array") return [exampleOf(spec, s.items, depth + 1)];
  if (s.type === "integer" || s.type === "number") return s.minimum ?? 0;
  if (s.type === "boolean") return false;
  return s.format === "date-time" ? "2027-01-01T08:00:00Z" : "string";
}

export function fieldsOf(spec: Spec, node: Schema | undefined): Field[] {
  const s = whole(spec, node);
  return Object.entries(s.properties ?? {}).map(([name, f]) => {
    const found = follow(spec, f) ?? {};
    const more = [found.default !== undefined && `Default: ${JSON.stringify(found.default)}.`, found.example !== undefined && typeof found.example !== "object" && `For example ${JSON.stringify(found.example)}.`].filter(Boolean).join(" ");
    return { name, type: typeOf(spec, f), says: [found.description, more].filter(Boolean).join(" "), required: s.required?.includes(name) ?? false };
  });
}

const SAMPLES: Record<string, string> = { q: "nsima", query: "nsima", search: "nsima", food_name: "chicken", foods: "nsima,rice,potatoes", barcode: "6009880123456", category: "Staples", id: "1", food_id: "214", session_id: "demo-session", user_id: "demo-user", severity: "moderate", nutrient: "iron_mg", age: "30", serving: "1 cup", cursor: "", date: "2027-01-01" };

/** What "Try it" starts with. An input that may be left out stays empty, unless the file has an example for it. */
function sampleOf(spec: Spec, p: Param): string {
  const s = follow(spec, p.schema) ?? {};
  const given = p.example ?? s.example;
  if (given !== undefined) return String(given);
  if (!p.required && !["q", "query", "search"].includes(p.name)) return "";
  if (SAMPLES[p.name]) return SAMPLES[p.name]!;
  return String(s.default ?? s.enum?.[0] ?? (s.type === "integer" || s.type === "number" ? 1 : s.type === "boolean" ? true : ""));
}

export const slugOf = (method: string, path: string) => (method + path).toLowerCase().replace(/[{}]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

function routeOf(spec: Spec, method: string, path: string, op: Operation): Route {
  const content = follow(spec, op.requestBody)?.content;
  const json = content?.["application/json"];
  const shape = json?.schema ?? content?.["multipart/form-data"]?.schema;
  const inputs = (op.parameters ?? []).flatMap((given) => {
    const p = follow(spec, given);
    return p?.in === "path" || p?.in === "query" ? [{ name: p.name, where: p.in as "path" | "query", required: p.required ?? false, type: typeOf(spec, p.schema), sample: sampleOf(spec, p), says: [p.description, p.schema?.default !== undefined && `Default: ${String(p.schema.default)}.`].filter(Boolean).join(" ") }] : [];
  });
  return {
    method: method.toUpperCase(), path, slug: slugOf(method, path), tag: op.tags?.[0] ?? "Other", title: op.summary ?? path, says: op.description?.trim() ?? "", old: op.deprecated ?? false,
    open: op.security?.length === 0, limit: op["x-rate-limit"] ?? 0, inputs, fields: fieldsOf(spec, shape), form: Boolean(content?.["multipart/form-data"]),
    body: json ? json.example ?? exampleOf(spec, json.schema) : undefined,
    answers: Object.entries(op.responses ?? {}).map(([code, given]) => {
      const r = follow(spec, given);
      const c = r?.content?.["application/json"];
      const example = c ? c.example ?? exampleOf(spec, c.schema) : undefined;
      if (example && typeof example === "object" && "request_id" in example && !code.startsWith("5")) delete (example as Record<string, unknown>).request_id;
      return { code, says: r?.description ?? "", example };
    }),
  };
}

/** What one key may send in a minute, or one address where no key is needed. An ordinary key has three times the base. */
export const perMinute = (r: Route) => (r.open ? r.limit : r.limit * 3);

/** Every route, in the order of the file's tags. */
export function routesOf(spec: Spec): Route[] {
  const order = new Map((spec.tags ?? []).map((t, i) => [t.name, i]));
  const place = (r: Route) => order.get(r.tag) ?? 999;
  return Object.entries(spec.paths).flatMap(([path, ops]) => METHODS.filter((m) => ops[m]).map((m) => routeOf(spec, m, path, ops[m]!)))
    .sort((a, b) => place(a) - place(b) || a.tag.localeCompare(b.tag) || a.path.localeCompare(b.path) || METHODS.indexOf(a.method.toLowerCase()) - METHODS.indexOf(b.method.toLowerCase()));
}
