# FastAPI response models

## Declare the output contract

Use a return type annotation or the `response_model` argument on a route decorator to describe its response body. FastAPI uses the model for documentation, serialisation, validation, and filtering. When both are present, `response_model` takes precedence. Data that fails response validation is a server error.

## Filter sensitive fields from output

Use a separate public model to expose only approved fields. The implementation can return a larger dictionary and FastAPI filters it down to the public fields. This is useful when input includes a password but the response should include only a username.

```python
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()

class UserInput(BaseModel):
    username: str
    password: str

class UserPublic(BaseModel):
    username: str

@app.post("/users", response_model=UserPublic)
def create_user(user: UserInput) -> UserInput:
    return user
```

## Omit default values when appropriate

`response_model_exclude_unset=True` omits fields that were never explicitly set on the returned model. Fields explicitly set to their default value can still appear. Use separate models when different endpoints expose different shapes, so the model used for OpenAPI matches the intended contract.
