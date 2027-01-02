# chakudya-sdk

JavaScript client for the Chakudya Nutrition Registry (CNR), the open food and clinical nutrition API of
Malawi. No dependencies. For browsers and Node 18 or later, with TypeScript types.

## Install

```
npm install https://chakudya.xyz/clients/chakudya-sdk-2.0.0.tgz
```

Or without a build step, where it gives `window.ChakudyaClient`:

```html
<script src="https://chakudya.xyz/clients/chakudya-client.js"></script>
```

## Use

```js
import { ChakudyaClient } from "chakudya-sdk"; // or: const { ChakudyaClient } = require("chakudya-sdk")

const cnr = new ChakudyaClient("https://api.chakudya.xyz", { apiKey: "YOUR_API_KEY" });

const maize = await cnr.foods.search({ q: "maize" });
const growth = await cnr.growth.assess({ sex: "girls", age_months: 12, weight_kg: 9 });
const energy = await cnr.activityEnergy.calculate({
  weight_kg: 68, activities: [{ activity: "Run", type: "6 mph, 10 min/mile", minutes: 30 }] });
const nsima = await cnr.foods.get(9);
```

- The path's parameters come first: `cnr.foods.get(9)`.
- GET and DELETE take the query. POST, PUT and PATCH take the body, and after it a query.
- You get the answer's `data`, or text for a CSV file.
- For a route that has no method: `cnr.request("GET", "/foods", { query: { limit: 5 } })`.

Your editor shows each method, what it does and what it takes.

## Errors

Anything that is not a success throws `ChakudyaApiError`, with `status` (0 when there was no answer at
all), `message`, `body`, `retryAfter` (seconds, after a 429) and `requestId` (quote it when you report a
problem).

## Keys

Anyone can read a key that is inside a web page. Keep yours on a server of your own.

## Changes in 2.0.0

- Every route for developers, with types for what each takes.
- Errors have `retryAfter` and `requestId`. A time-out or network failure is a `ChakudyaApiError` too.
- Added `packaged.get`.
- Removed: the methods for admins and the surveillance methods, and `loginToken`. `request` still
  reaches any route that your key may use.
