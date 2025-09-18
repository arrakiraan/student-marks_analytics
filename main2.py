from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from typing import List
from pydantic import BaseModel
import io
import pandas as pd

from main import get_db
from main import Student, Marks

app = FastAPI()

class StudentOut(BaseModel):
    id: int
    name: str
    class_name: str

    class Config:
        from_attributes = True

@app.get("/students/", response_model=List[StudentOut])
def get_students(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(10, gt=0, le=100, description="Max number of records to return"),
    db: Session = Depends(get_db),
):
    students = db.query(Student).offset(skip).limit(limit).all()
    return students

@app.post("/upload-marks/")
async def upload_marks(file: UploadFile = File(...), db: Session = Depends(get_db)):

    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are allowed")

    content = await file.read()
    df = pd.read_csv(io.StringIO(content.decode("utf-8")))

    expected_cols = {"student_id", "subject", "score"}
    if not expected_cols.issubset(df.columns):
        raise HTTPException(
            status_code=400,
            detail=f"CSV must contain columns: {expected_cols}"
        )

    for _, row in df.iterrows():
        student = db.query(Student).filter(Student.id == row["student_id"]).first()
        if not student:
            raise HTTPException(status_code=404, detail=f"Student {row['student_id']} not found")

        mark = Marks(
            student_id=row["student_id"],
            subject=row["subject"],
            score=row["score"]
        )
        db.add(mark)

    db.commit()
    return {"message": f"Inserted {len(df)} marks successfully"}

