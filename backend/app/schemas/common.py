from pydantic import BaseModel, ConfigDict


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class VersionedUpdate(BaseModel):
    version: int


class Message(BaseModel):
    message: str
