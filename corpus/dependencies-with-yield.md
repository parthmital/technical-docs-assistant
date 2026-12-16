# FastAPI dependencies with yield

## Acquire and release a resource

A dependency can create a resource and `yield` it to the path operation. Put release logic in a `finally` block so it runs when the operation finishes or raises. Declare the dependency using `Depends`. FastAPI manages the lifetime, including dependencies nested inside other dependencies.

```python
from collections.abc import Iterator
from typing import Annotated, TextIO

from fastapi import Depends, FastAPI

app = FastAPI()

def open_report() -> Iterator[TextIO]:
    with open("report.txt", encoding="utf-8") as report:
        yield report

@app.get("/report")
def get_report(report: Annotated[TextIO, Depends(open_report)]):
    return {"first_line": report.readline()}
```

## Request scope and streaming

For a dependency with `yield`, `Depends()` defaults to `scope="request"`. Its exit code runs after the response is sent. This lets a `StreamingResponse` continue to use a dependency resource while streaming. With `scope="function"`, its exit code runs after the path operation function returns and before the response is sent. Use function scope when the response no longer needs the resource.

## Exceptions and sub-dependencies

An exception raised downstream can be handled around the `yield`. Re-raise it if FastAPI should handle it. Catching and suppressing the exception can hide the original failure. FastAPI runs exit code for nested dependencies in the order required to keep their dependencies available during cleanup. A request-scoped dependency cannot depend on a function-scoped dependency because the latter would exit first.
