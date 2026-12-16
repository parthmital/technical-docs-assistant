# FastAPI file uploads

## Choose between bytes and UploadFile

Install `python-multipart` to parse multipart file uploads. Declare a `bytes` parameter with `File()` to receive the full file contents as bytes. FastAPI reads the whole file into memory for this form, so it suits small uploads. Declare an `UploadFile` parameter for larger uploads, metadata, or a file-like object.

`UploadFile` is backed by a spooled temporary file. It stays in memory up to a threshold and rolls over to disk above the threshold. The object exposes `filename`, `content_type`, and `file`. Treat the supplied filename and content type as client metadata. Check the actual content before trusting it.

## Read an upload

Use `await upload.read(size)` for a bounded read in an async route. Use `await upload.seek(0)` to read again from the beginning. Pass `upload.file` to a synchronous API that accepts a file-like object. Close the upload with `await upload.close()` when you finish using it yourself.

```python
from fastapi import FastAPI, UploadFile

app = FastAPI()

@app.post("/files")
async def inspect_upload(file: UploadFile):
    prefix = await file.read(16)
    await file.seek(0)
    return {"name": file.filename, "prefix_bytes": len(prefix)}
```

## Combine file fields with other data

File uploads use `multipart/form-data`. Add adjacent text fields with `Form()` in the same request. A multipart body cannot simultaneously carry an `application/json` request body. Send JSON as a string form field and parse it explicitly, or separate the operations.

## Receive multiple files

Declare `files: list[UploadFile]` and submit each file as a form part with the field name `files`. Add an application-level limit for the number and size of files when accepting uploads from callers.
