# chakudya-sdk

Python client for the Chakudya Nutrition Registry (CNR), the open food and clinical nutrition API of
Malawi. No dependencies. For Python 3.8 or later.

## Install

```
pip install https://chakudya.xyz/clients/chakudya_sdk-2.0.0-py3-none-any.whl
```

## Use

```python
from chakudya import ChakudyaApiError, ChakudyaClient

cnr = ChakudyaClient(api_key="YOUR_API_KEY")

cnr.foods.search(q="maize")
cnr.growth.assess(sex="girls", age_months=12, weight_kg=9)
cnr.foods.get(9)
cnr.activity_energy.calculate({"weight_kg": 68, "activities": [
    {"activity": "Run", "type": "6 mph, 10 min/mile", "minutes": 30}]})
```

- The path's parameters come first: `cnr.foods.get(9)`.
- GET and DELETE take the query as named arguments. POST, PUT and PATCH take the body first.
- You get the answer's `data`, or text for a CSV file.
- For a route that has no method: `cnr.get("/foods", limit=5)`, or `cnr.request(...)`.

`help(cnr.foods)` lists the methods, with what each does and takes.

## Errors

Anything that is not a success raises `ChakudyaApiError`, with `status` (0 when there was no answer at
all), `message`, `body`, `retry_after` (seconds, after a 429) and `request_id` (quote it when you report
a problem).

## Changes in 2.0.0

- Every route for developers, each a method with its own help.
- Errors have `retry_after` and `request_id`.
- Added `packaged.get`.
- Removed: the methods for admins and the surveillance methods, and `login_token`. `request` still
  reaches any route that your key may use.
