from sqlalchemy import Column, Integer, String, Float
from pydantic import BaseModel
from .database import Base

class PositionDB(Base):
    __tablename__ = "positions"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, index=True, nullable=False)
    quantity = Column(Float, nullable=False)
    cost = Column(Float, nullable=False)

# Pydantic Schemas
class PositionCreate(BaseModel):
    symbol: str
    quantity: float
    cost: float

class PositionResponse(BaseModel):
    id: int
    symbol: str
    quantity: float
    cost: float

    class Config:
        from_attributes = True
