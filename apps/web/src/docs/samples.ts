/** The same request in three languages. */
export const API = "https://api.chakudya.xyz";
export interface Ask { method: string; path: string; query?: string; body?: unknown; open?: boolean }
export type Sample = [language: string, code: string];

const shellQuoted = (text: string) => `'${text.replace(/'/g, "'\\''")}'`;
const python = (v: unknown, pad = ""): string => {
  if (v === null || v === undefined) return "None";
  if (typeof v === "boolean") return v ? "True" : "False";
  if (typeof v !== "object") return JSON.stringify(v);
  const deep = `${pad}    `;
  const inside = Array.isArray(v) ? v.map((x) => python(x, deep)) : Object.entries(v).map(([k, x]) => `${JSON.stringify(k)}: ${python(x, deep)}`);
  const [open, close] = Array.isArray(v) ? "[]" : "{}";
  return inside.length ? `${open}\n${inside.map((x) => deep + x).join(",\n")},\n${pad}${close}` : `${open}${close}`;
};

export function curl({ method, path, query, body, open }: Ask, base = `"${API}`, key = "YOUR_API_KEY"): string {
  return [`curl ${method === "GET" ? "" : `-X ${method} `}${base}${path}${query ? `?${query}` : ""}"`, !open && `-H "Authorization: Bearer ${key}"`, body !== undefined && '-H "Content-Type: application/json"', body !== undefined && `-d ${shellQuoted(JSON.stringify(body))}`].filter(Boolean).join(" \\\n  ");
}

export function samples(ask: Ask): Sample[] {
  const { method, path, query, body, open } = ask;
  const url = JSON.stringify(`${API}${path}${query ? `?${query}` : ""}`);
  const headers = [!open && '    Authorization: "Bearer YOUR_API_KEY",', body !== undefined && '    "Content-Type": "application/json",'].filter(Boolean).join("\n");
  const options = [method !== "GET" && `  method: "${method}",`, headers && `  headers: {\n${headers}\n  },`, body !== undefined && `  body: JSON.stringify(${JSON.stringify(body, null, 2).replace(/\n/g, "\n  ")}),`].filter(Boolean).join("\n");
  const given = [url, !open && 'headers={"Authorization": "Bearer YOUR_API_KEY"}', body !== undefined && `json=${python(body, "    ")}`, "timeout=30"].filter(Boolean).join(",\n    ");
  return [["curl", curl(ask)], ["JavaScript", `const res = await fetch(${url}${options && `, {\n${options}\n}`});\nconst data = await res.json();\nconsole.log(data);`], ["Python", `import requests\n\nres = requests.${method.toLowerCase()}(\n    ${given},\n)\nprint(res.json())`]];
}
