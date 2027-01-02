// The client itself. generate.py puts the routes in and makes index.js, index.cjs and
// chakudya-client.js from this file.

/** Any answer that is not a success. `status` is 0 when there was no answer at all. */
class ChakudyaApiError extends Error {
  constructor(message, status = 0, body = null, { retryAfter = null, requestId = null } = {}) {
    super(message);
    this.name = "ChakudyaApiError";
    this.status = status;
    this.body = body;
    this.retryAfter = retryAfter; // seconds to wait after a 429
    this.requestId = requestId; // quote this when you report a problem
  }
}

// group: { method: "VERB /path/{param}" }
const ROUTES = __ROUTES__;

class ChakudyaClient {
  constructor(baseUrl = DEFAULT_BASE_URL, { apiKey = null, adminKey = null, timeoutMs = 20000 } = {}) {
    if (!baseUrl) throw new Error("ChakudyaClient requires a baseUrl");
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.apiKey = apiKey || adminKey; // adminKey is the older name
    this.timeoutMs = timeoutMs;
    for (const [group, methods] of Object.entries(ROUTES)) {
      this[group] = {};
      for (const [name, route] of Object.entries(methods)) this[group][name] = this._route(route);
    }
    this.foods.autocomplete = (q, { maxResults = 4 } = {}) =>
      this.request("GET", "/foods/autocomplete", { query: { q, max_results: maxResults } });
    this.packaged.scan = (images) =>
      this.request("POST", "/packaged/scan", { body: { images } });
    this.rag.retrieve = (query, { context = "both", topK = 5 } = {}) =>
      this.request("POST", "/rag/retrieve", { body: { query, context, top_k: topK } });
    this.memory.write = (sessionId, content, { kind = "fact", patientLabel } = {}) =>
      this.request("POST", "/memory/write", {
        body: { session_id: sessionId, content, kind, patient_label: patientLabel },
      });
    this.memory.recall = (sessionId, query, { topK = 5 } = {}) =>
      this.request("POST", "/memory/recall", { body: { session_id: sessionId, query, top_k: topK } });
    this.pediatric = this.paediatric; // the API takes both spellings
  }

  /** What the API is and where its routes are. Needs no key. */
  root() {
    return this.request("GET", "/");
  }

  // The path's parameters come first. Then GET and DELETE take a query, and the others a body
  // and after it a query.
  _route(route) {
    const [method, path] = route.split(" ");
    const count = (path.match(/\{\w+\}/g) || []).length;
    const sends = method !== "GET" && method !== "DELETE";
    return (...args) => {
      const values = args.slice(0, count);
      const url = path.replace(/\{\w+\}/g, () => {
        const value = values.shift();
        if (value === undefined || value === null || value === "") {
          throw new Error(`${route}: missing path parameter`);
        }
        return encodeURIComponent(value);
      });
      const [first, second] = args.slice(count);
      return this.request(method, url, sends ? { body: first, query: second } : { query: first });
    };
  }

  /** One request to any route. Gives the answer's `data`, or its text for a CSV file. */
  async request(method, path, { query, body } = {}) {
    const url = new URL(this.baseUrl + path);
    for (const [name, value] of Object.entries(query || {})) {
      if (value !== undefined && value !== null && value !== "") url.searchParams.set(name, value);
    }
    const form = typeof FormData !== "undefined" && body instanceof FormData;
    const headers = { Accept: "application/json" };
    if (body !== undefined && !form) headers["Content-Type"] = "application/json";
    if (this.apiKey) headers.Authorization = `Bearer ${this.apiKey}`;

    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), this.timeoutMs);
    let res, text;
    try {
      res = await fetch(url.toString(), {
        method, headers, signal: stop.signal,
        body: body === undefined ? undefined : form ? body : JSON.stringify(body),
      });
      text = await res.text();
    } catch (error) {
      throw new ChakudyaApiError(stop.signal.aborted
        ? `Request timed out after ${this.timeoutMs / 1000}s` : `Network error: ${error.message}`);
    } finally {
      clearTimeout(timer);
    }

    let said = null;
    if ((res.headers.get("content-type") || "").includes("json") || /^\s*[[{]/.test(text)) {
      try { said = JSON.parse(text); } catch { /* not JSON after all */ }
    }
    if (!res.ok || said?.status === "error") {
      const wait = res.headers.get("retry-after");
      throw new ChakudyaApiError(
        said?.message || said?.error || said?.issue?.[0]?.diagnostics || `Request failed (${res.status})`,
        res.status, said ?? text,
        { retryAfter: wait ? Number(wait) : null, requestId: res.headers.get("x-request-id") });
    }
    if (said === null) return text;
    return said.data !== undefined ? said.data : said;
  }
}
