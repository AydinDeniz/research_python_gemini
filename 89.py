import pandas as pd
from typing import List
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import Column, Integer, String, Float, select

# --- Database Configuration ---
DATABASE_URL = "postgresql+asyncpg://user:password@localhost/dbname"

engine = create_async_engine(DATABASE_URL, echo=True)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
Base = declarative_base()

# --- SQLAlchemy Model ---
class ProductRecord(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String, unique=True, index=True)
    name = Column(String)
    price = Column(Float)
    quantity = Column(Integer)

# --- Pydantic Validation Schema ---
class ProductSchema(BaseModel):
    sku: str = Field(..., min_length=3)
    name: str = Field(..., min_length=1)
    price: float = Field(..., gt=0)
    quantity: int = Field(..., ge=0)

    class Config:
        from_attributes = True

# --- FastAPI App Initialization ---
app = FastAPI(title="Excel Data Ingestion Service")

# Dependency to get DB session
async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        # Create tables if they don't exist
        await conn.run_sync(Base.metadata.create_all)

@app.post("/upload-excel/")
async def upload_excel(
    file: UploadFile = File(...), 
    db: AsyncSession = Depends(get_db)
):
    """
    Uploads an Excel file, validates rows against ProductSchema, 
    and saves valid records to PostgreSQL.
    """
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Invalid file extension.")

    try:
        # Read Excel into Pandas DataFrame
        df = pd.read_excel(file.file)
        # Convert NaN to None for Pydantic compatibility
        df = df.where(pd.notnull(df), None)
        
        valid_records = []
        errors = []

        for index, row in df.iterrows():
            try:
                # Validate row data
                product_data = ProductSchema(**row.to_dict())
                
                # Create SQLAlchemy object
                db_item = ProductRecord(
                    sku=product_data.sku,
                    name=product_data.name,
                    price=product_data.price,
                    quantity=product_data.quantity
                )
                valid_records.append(db_item)
            except ValidationError as e:
                errors.append({"row": index + 2, "error": e.errors()})

        # Asynchronous Database Insertion
        if valid_records:
            db.add_all(valid_records)
            await db.commit()

        return {
            "filename": file.filename,
            "records_processed": len(valid_records),
            "errors_count": len(errors),
            "errors_detail": errors if errors else "None"
        }

    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)