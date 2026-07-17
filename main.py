from fastapi import FastAPI , UploadFile , File
from pydantic import BaseModel


class File(BaseModel):
    file_name: str
    description: str | None = None
    price: float
    tax: float | None = None

app = FastAPI()

@app.get("/")
async def test():
    return {
        "msg":"Hello World"
    }

@app.get("/clean")
async def index(file: UploadFile = File(...)):
    contents = await file.read()
    text_length = len(contents)
    
    return {
        "filename": file.filename,
        "content_type": file.content_type,
        "size_bytes": len(contents)
    }

