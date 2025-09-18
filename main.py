from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, Float, CheckConstraint
from sqlalchemy.orm import sessionmaker, declarative_base, relationship, Session
import pandas as pd
import io
from typing import List, Optional

DB_FILE = ("student.db")
DATABASE_URL = f"sqlite:///{DB_FILE}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# Models
class Student(Base):
    __tablename__ = "students"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    class_name = Column(String, nullable=True)

    marks = relationship("Marks", back_populates="student", cascade="all, delete-orphan")

class Marks(Base):
    __tablename__ = "marks"
    id = Column(Integer, primary_key=True, index=True)
    subject = Column(String, nullable=False)
    score = Column(Integer, nullable=False)
    __table_args__ = (
        CheckConstraint('score >= 0 AND score <= 100', name='check_marks_range'),
    )
    student_id = Column(Integer, ForeignKey("students.id"))

    student = relationship("Student", back_populates="marks")

Base.metadata.create_all(bind=engine)

# Schemas
class MarkCreate(BaseModel):
    subject: str
    score: float

class MarkOut(MarkCreate):
    id: int
    student_id: int

    class Config:
        from_attributes  = True

class StudentCreate(BaseModel):
    name: str
    class_name: Optional[str] = None

class StudentOut(StudentCreate):
    id: int
    marks: List[MarkOut] = []

    class Config:
        from_attributes = True


app = FastAPI(title="student_marks_analytics")

def get_db(): # dependency used in endpoints
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Students
@app.post("/students/", response_model=StudentOut, status_code=status.HTTP_201_CREATED)
def create_student(student_in: StudentCreate, db: Session = Depends(get_db)):
    student = Student(name=student_in.name, class_name=student_in.class_name)
    db.add(student)
    db.commit()
    db.refresh(student)
    return student

@app.get("/students/", response_model=List[StudentOut])
def list_students(db: Session = Depends(get_db)):
    students = db.query(Student).all()
    return students

@app.get("/students/{id}", response_model=StudentOut)
def get_student(id: int, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return student

@app.delete("/students/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(id: int, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    db.delete(student)
    db.commit()
    return None

# Marks
@app.post("/students/{id}/marks", response_model=MarkOut, status_code=status.HTTP_201_CREATED)
def add_mark(id: int, mark_in: MarkCreate, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    mark = Marks(subject=mark_in.subject, score=mark_in.score, student=student)
    db.add(mark)
    db.commit()
    db.refresh(mark)
    return mark

@app.put("/marks/{id}", response_model=MarkOut)
def update_mark(id: int, mark_in: MarkCreate, db: Session = Depends(get_db)):
    mark = db.query(Marks).filter(Marks.id == id).first()
    if not mark:
        raise HTTPException(status_code=404, detail="Mark not found")
    mark.subject = mark_in.subject
    mark.score = mark_in.score
    db.commit()
    db.refresh(mark)
    return mark

@app.delete("/marks/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_mark(id: int, subject:str, db: Session = Depends(get_db)):
    mark = db.query(Marks).filter(Marks.id == id).first()
    if not mark:
        raise HTTPException(status_code=404, detail="Mark not found")
    db.delete(mark)
    db.commit()
    return None

def build_report_dataframe(db: Session) -> pd.DataFrame:
    students = db.query(Student).all()
    rows = []
    for s in students:
        marks = s.marks
        scores = [m.score for m in marks]
        subjects = ", ".join([m.subject for m in marks])
        rows.append({
        "student_id": s.id,
        "Student": s.name,
        "Class": s.class_name,
        "Subjects": subjects,
        "Average": round(sum(scores)/len(scores), 2) if scores else None,
        "Highest": max(scores) if scores else None,
        "Lowest": min(scores) if scores else None,
        "Count": len(scores)
        })
    df = pd.DataFrame(rows)
    return df


@app.get("/analytics/average/{student_id}")
def student_average(student_id: int, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    scores = [m.score for m in student.marks]
    avg = round(sum(scores)/len(scores), 2) if scores else None
    return {"student_id": student_id, "average": avg}

@app.get("/analytics/class-average/{class_name}")
def class_average(class_name: str, db: Session = Depends(get_db)):
    students = db.query(Student).filter(Student.class_name == class_name).all()
    if not students:
        raise HTTPException(status_code=404, detail="Class not found or no students")
    all_scores = [m.score for s in students for m in s.marks]
    avg = round(sum(all_scores)/len(all_scores), 2) if all_scores else None
    return {"class": class_name, "average": avg}

@app.get("/analytics/topper")
def topper(db: Session = Depends(get_db)):
    students = db.query(Student).all()
    if not students:
        raise HTTPException(status_code=404, detail="No students found")
    topper_student = None
    highest_avg = -1
    for s in students:
        scores = [m.score for m in s.marks]
        if scores:
            avg = sum(scores)/len(scores)
            if avg > highest_avg:
                highest_avg = avg
                topper_student = s
    if not topper_student:
        raise HTTPException(status_code=404, detail="No marks found")
    return {"student_id": topper_student.id, "name": topper_student.name, "average": round(highest_avg, 2)}

@app.get("/analytics/subject-topper/{subject}")
def subject_topper(subject: str, db: Session = Depends(get_db)):
    marks = db.query(Marks).filter(Marks.subject == subject).all()
    if not marks:
        raise HTTPException(status_code=404, detail="No marks for this subject")
    best = max(marks, key=lambda m: m.score)
    return {"subject": subject, "student_id": best.student.id, "name": best.student.name, "score": best.score}

@app.get("/analytics/pass-rate")
def pass_rate(db: Session = Depends(get_db)):
    students = db.query(Student).all()
    if not students:
        raise HTTPException(status_code=404, detail="No students found")
    passed = 0
    total = len(students)
    for s in students:
        scores = [m.score for m in s.marks]
        if scores and all(score >= 35 for score in scores):
            passed += 1
    rate = round((passed / total) * 100, 2)
    return {"total_students": total, "passed": passed, "pass_rate_percent": rate}

def calculate_grade(avg: float) -> str:
    if avg >= 90:
        return "A"
    elif avg >= 75:
        return "B"
    elif avg >= 50:
        return "C"
    else:
        return "D"

@app.get("/reports/student/{id}")
def generate_student_report(id: int, db: Session = Depends(get_db)):

    student = db.query(Student).filter(Student.id == id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    marks = db.query(Marks).filter(Marks.student_id == id).all()
    if not marks:
        raise HTTPException(status_code=404, detail="No marks found for this student")

    data = []
    for m in marks:
        data.append({
        "Subject": m.subject,
        "Score": m.score
        })

    df = pd.DataFrame(data)

    scores = [m.score for m in marks]
    avg = df["Score"].mean()
    grade = calculate_grade(avg)
    exam_status = "Pass" if all(score >= 35 for score in scores) else "Fail"


    df.loc[len(df.index)] = {
    "Subject": "Average",
    "Score": avg
    }
    df.loc[len(df.index)] = {
    "Subject": "Grade",
    "Score": grade
    }
    df.loc[len(df.index)] = {
    "Subject": "Status",
    "Score": exam_status
    }

    details = pd.DataFrame([{
    "Student ID": student.id,
    "Name": student.name,
    "Class": student.class_name
    }])

    final_df = pd.concat([details, df], axis=1)

    stream = io.StringIO()
    final_df.to_csv(stream, index=False)
    response = StreamingResponse(
        iter([stream.getvalue()]),
        media_type="text/csv"
    )
    response.headers["Content-Disposition"] = f"attachment; filename=student_{id}_report.csv"
    return response
