import os
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from openai import OpenAI
from dotenv import load_dotenv

# Load environment variables (e.g., OPENAI_API_KEY)
load_dotenv()

app = FastAPI(
    title="AI Product Description Service",
    description="A microservice to generate tailored product copy using AI.",
    version="1.0.0"
)

# Initialize OpenAI Client
# Ensure you have OPENAI_API_KEY in your environment variables
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

class ProductRequest(BaseModel):
    product_name: str = Field(..., example="Eco-Friendly Water Bottle")
    key_features: List[str] = Field(..., example=["BPA-free", "Keeps cold for 24h", "Recycled ocean plastic"])
    tone: str = Field(default="professional", example="witty", description="The mood of the text (e.g., professional, witty, luxury, urgent)")
    style: str = Field(default="narrative", example="bullet points", description="The format (e.g., narrative, technical, punchy, bullet points)")
    target_audience: Optional[str] = Field(default="general consumers", example="outdoor enthusiasts")
    max_words: int = Field(default=100, ge=10, le=500)

class DescriptionResponse(BaseModel):
    product_name: str
    generated_description: str
    word_count: int

@app.post("/generate-description", response_model=DescriptionResponse)
async def generate_description(request: ProductRequest):
    """
    Generates a product description based on features, tone, and style.
    """
    
    # Constructing the Prompt
    features_str = ", ".join(request.key_features)
    
    prompt = (
        f"Write a product description for '{request.product_name}'.\n"
        f"Target Audience: {request.target_audience}\n"
        f"Tone: {request.tone}\n"
        f"Style: {request.style}\n"
        f"Key Features to include: {features_str}\n"
        f"Constraint: The description must be approximately {request.max_words} words long."
    )

    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo", # Or gpt-4
            messages=[
                {"role": "system", "content": "You are a professional copywriter specializing in e-commerce."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=request.max_words * 2, # Buffer for tokens
            temperature=0.7
        )
        
        content = response.choices[0].message.content.strip()
        
        return DescriptionResponse(
            product_name=request.product_name,
            generated_description=content,
            word_count=len(content.split())
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI Generation failed: {str(e)}")

@app.get("/health")
async def health_check():
    return {"status": "online", "model": "gpt-3.5-turbo"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)