## 2.0.0

- Every route for developers of the API, with what each does and takes.
- Exceptions have `retryAfter` and `requestId`, and say what FHIR routes found wrong.
- `packaged.get`.
- Removed: the methods for admins and the surveillance methods, and `loginToken`. Use `request` for a
  route that has no method.

## 1.0.0

- First release. Same routes as the JavaScript SDK (API 1.83.0): 64 namespaces, hand-written typed helpers for foods, exchange, renal, formulas, packaged, rag and memory.
