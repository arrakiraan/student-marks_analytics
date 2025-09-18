from fastapi import FastAPI
from pydantic import BaseModel
from typing import List
from fastapi.responses import FileResponse
import matplotlib.pyplot as plt
import numpy as np

app = FastAPI()

# 🎯 Schema for each student's marks
class StudentMarks(BaseModel):
    name: str
    gender:str
    Maths: int
    Science: int
    English: int
    History: int
    Computer: int

# ✅ Static JSON dataset
static_students: List[StudentMarks] = [
    StudentMarks(name="Kiran", gender="Male",Maths=85, Science=90, English=78, History=88, Computer=92),
    StudentMarks(name="Ravi", gender="Male", Maths=75, Science=80, English=70, History=68, Computer=85),
    StudentMarks(name="Anita", gender="Female", Maths=95, Science=88, English=82, History=91, Computer=96),
    StudentMarks(name="sowju", gender="Female", Maths=60, Science=55, English=65, History=58, Computer=62),
]

@app.get("/students", response_model=List[StudentMarks])
def get_students():
    """Return static student marks as JSON"""
    return static_students

@app.get("/graph/averages")
def subject_average_graph():
    """Generate a bar chart of average marks per subject"""
    subjects = ["Maths", "Science", "English", "History", "Computer"]

    # Compute averages
    averages = []
    for subject in subjects:
        avg = np.mean([getattr(student, subject) for student in static_students])
        averages.append(avg)

    # Plot bar chart
    plt.figure(figsize=(10,6))
    avg_by_gender = static_students.groupby('gender')[subjects].mean()
    avg_by_gender.T.plot(kind='bar', figsize=(10,6))
    plt.title('Average Subject Marks by Gender')
    plt.ylabel('Average Marks')
    plt.xticks(rotation=0)
    plt.legend(title='Gender')
    plt.tight_layout()
    plt.savefig('avg_marks_by_gender.png')
    plt.show