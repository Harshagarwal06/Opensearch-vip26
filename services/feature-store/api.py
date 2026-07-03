
from fastapi import APIRouter
from pydantic import BaseModel
from handlers import save_feature, get_feature

router = APIRouter()

class Feature(BaseModel):
    key: str
    value: dict

@router.post("/feature")
async def write_feature(f: Feature):
    await save_feature(f.key, f.value)
    return {"status": "stored"}

@router.get("/feature/{key}")
async def read_feature(key: str):
    return {"value": await get_feature(key)}
