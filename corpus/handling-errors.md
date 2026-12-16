# FastAPI error handling

## Raise an HTTP error

Raise `HTTPException` from a path operation or a dependency to stop request handling and return an HTTP error. The `status_code` controls the HTTP status. The `detail` value can be a JSON-compatible string, list or dictionary. Optional `headers` are added to the response.

```python
from fastapi import FastAPI, HTTPException

app = FastAPI()
items = {"guide": {"title": "Setup guide"}}

@app.get("/items/{item_id}")
def get_item(item_id: str):
    if item_id not in items:
        raise HTTPException(status_code=404, detail="Item not found.")
    return items[item_id]
```

## Format errors globally

Register `@app.exception_handler(SomeException)` to translate a particular exception type into a response. The handler receives the request and the exception instance. It can return a `JSONResponse` with a consistent shape and a chosen status code. Register against Starlette's `HTTPException` class when the handler should cover errors raised by Starlette as well as FastAPI.

## Handle request validation separately

An invalid input payload raises `RequestValidationError`. By default, FastAPI responds with HTTP 422 and validation details under `detail`. Override its exception handler to change that response format. Keep client input errors separate from response validation failures, which indicate a server-side contract problem.
