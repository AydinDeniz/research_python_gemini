import pandas as pd
import numpy as np
import json
import io
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI(title="Siemens Statistical Analysis Tool")

@app.get("/")
def read_root():
    return {"message": "Welcome to the Siemens Data Analysis Portal. Please upload a CSV to /analyze."}

@app.post("/analyze")
async def analyze_csv(file: UploadFile = File(...)):
    # 1. Validate file extension
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Invalid file extension. Please upload a .csv file.")

    # 2. Read the file into a Pandas DataFrame
    contents = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error parsing CSV: {str(e)}")

    # 3. Perform Statistical Analysis
    # We select only numeric columns for statistics
    numeric_df = df.select_dtypes(include=[np.number])
    
    if numeric_df.empty:
        return {"message": "No numeric columns found to analyze."}

    # Generate summary statistics using pandas.describe() and add custom metrics
    summary = numeric_df.describe().to_dict()
    
    # Adding extra insights: Skewness and Kurtosis
    for col in numeric_df.columns:
        summary[col]['skewness'] = float(numeric_df[col].skew())
        summary[col]['kurtosis'] = float(numeric_df[col].kurtosis())
        summary[col]['missing_values'] = int(numeric_df[col].isnull().sum())

    return {
        "filename": file.filename,
        "row_count": len(df),
        "column_count": len(df.columns),
        "statistics": summary
    }

@app.post("/analyze/download")
async def analyze_and_download(file: UploadFile = File(...)):
    # Re-use the logic to get stats
    analysis_result = await analyze_csv(file)
    
    # Convert dict to JSON string
    json_str = json.dumps(analysis_result, indent=4)
    
    # Return as a downloadable file
    return StreamingResponse(
        io.BytesIO(json_str.encode()),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=stats_{file.filename}.json"}
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)