# Pydantic contracts shared by HTTP routes and API documentation.
from pydantic import BaseModel, Field
from typing import Literal

class ProjectCreate(BaseModel):
    name: str = Field(min_length=1)
    site: str = Field(min_length=1)
    description: str = ""

class Project(BaseModel):
    id: str
    name: str
    site: str
    description: str
    createdAt: str
    hasDesignUpload: bool
    hasAsBuiltUpload: bool

class UploadReceipt(BaseModel):
    projectId: str
    kind: Literal["design", "as-built"]
    filename: str
    sizeBytes: int
    stored: Literal[False]
    note: str
