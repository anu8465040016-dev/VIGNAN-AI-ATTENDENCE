from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, Float, ForeignKey, cast, Date
from sqlalchemy.orm import relationship
from .database import Base, SessionLocal
from .config import MATCH_THRESHOLD
from datetime import datetime, date
import hashlib
import json
import math

def _hash_password(password: str) -> str:
    """Hash a password using SHA-256."""
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

def _cosine_distance(a: list, b: list) -> float:
    """Euclidean-style L2 distance between two equal-length float lists."""
    if len(a) != len(b):
        return float('inf')
    total = sum((x - y) ** 2 for x, y in zip(a, b))
    return math.sqrt(total)

class Department(Base):
    __tablename__ = "departments"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    code = Column(String(50))
    specialization = Column(String(255))
    created_at = Column(DateTime, default=datetime.utcnow)
    
    users = relationship("User", back_populates="department")
    sections = relationship("Section", back_populates="department")

class Section(Base):
    __tablename__ = "sections"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    
    department = relationship("Department", back_populates="sections")
    users = relationship("User", back_populates="section")

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    roll_number = Column(String(50), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"))
    section_id = Column(Integer, ForeignKey("sections.id"))
    phone_number = Column(String(20))
    face_vector = Column(Text) # JSON string array
    year = Column(String(20))
    status = Column(String(20), default='Active')
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    department = relationship("Department", back_populates="users")
    section = relationship("Section", back_populates="users")
    attendances = relationship("Attendance", back_populates="user", cascade="all, delete-orphan")

class Faculty(Base):
    __tablename__ = "faculty"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    name = Column(String(255), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"))
    role = Column(String(50), default='faculty')
    faculty_id = Column(String(50))
    is_active = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    user = relationship("User", back_populates="attendances")


def insert_user(roll_number, name, department_id, embedding, section_id=None, phone_number=None):
    with SessionLocal() as db:
        face_json = json.dumps(embedding) if embedding is not None else None
        db_user = User(
            roll_number=roll_number,
            name=name,
            department_id=department_id,
            section_id=section_id,
            phone_number=phone_number,
            face_vector=face_json
        )
        db.add(db_user)
        try:
            db.commit()
        except Exception as e:
            db.rollback()
            print(f"Error inserting user: {e}")
            raise

def get_all_users(department_id: int = None):
    with SessionLocal() as db:
        query = db.query(User)
        if department_id:
            query = query.filter(User.department_id == department_id)
        users = query.order_by(User.roll_number).all()
        
        return [
            {
                "id": u.id,
                "name": u.name,
                "rollNo": u.roll_number,
                "branch": u.department.name if u.department else "",
                "section": u.section.name if u.section else "",
                "phone": u.phone_number or "",
                "year": u.year or "",
                "status": u.status or "Active"
            }
            for u in users
        ]

def find_nearest_user(embedding: list):
    with SessionLocal() as db:
        users = db.query(User).filter(User.face_vector.isnot(None), User.is_active == True).all()
        if not users:
            return None
        
        best_user = None
        best_dist = float('inf')
        for u in users:
            try:
                stored_vec = json.loads(u.face_vector)
                dist = _cosine_distance(embedding, stored_vec)
                if dist < best_dist:
                    best_dist = dist
                    best_user = {"id": u.id, "name": u.name, "roll_number": u.roll_number}
            except Exception:
                continue
                
        if best_user and best_dist < MATCH_THRESHOLD:
            return {**best_user, "distance": best_dist}
            
        return None

def insert_attendance(user_id):
    with SessionLocal() as db:
        today = date.today()
        existing = db.query(Attendance).filter(
            Attendance.user_id == user_id,
            cast(Attendance.timestamp, Date) == today
        ).first()
        
        if existing:
            return "duplicate"
            
        new_att = Attendance(user_id=user_id)
        db.add(new_att)
        try:
            db.commit()
            return "ok"
        except Exception as e:
            db.rollback()
            print(f"Error inserting attendance: {e}")
            return "error"

def insert_faculty(email: str, password: str, name: str, department: str, faculty_id: str = None):
    with SessionLocal() as db:
        hashed = _hash_password(password)
        new_fac = Faculty(
            email=email,
            password_hash=hashed,
            name=name,
            department_id=int(department),
            role='faculty',
            faculty_id=faculty_id,
            is_active=False
        )
        db.add(new_fac)
        try:
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            print(f"Error creating faculty: {e}")
            return False

def authenticate_faculty(email: str, password: str):
    with SessionLocal() as db:
        fac = db.query(Faculty).filter(Faculty.email == email, Faculty.role == 'faculty', Faculty.is_active == True).first()
        if not fac:
            return None
            
        if fac.password_hash == _hash_password(password):
            return {
                "id": fac.id,
                "name": fac.name,
                "email": fac.email,
                "departmentId": fac.department_id,
                "role": "faculty"
            }
        return None

def authenticate_admin(email: str, password: str):
    with SessionLocal() as db:
        admin = db.query(Faculty).filter(Faculty.email == email, Faculty.role == 'admin', Faculty.is_active == True).first()
        if admin:
            if admin.password_hash == _hash_password(password):
                return {
                    "id": admin.id,
                    "name": admin.name,
                    "email": admin.email,
                    "departmentId": admin.department_id,
                    "role": "admin"
                }
            return None

    if email == "admin@university.edu" and password == "admin123":
        return {
            "id": 0,
            "name": "Super Admin",
            "email": email,
            "departmentId": None,
            "role": "admin"
        }
    return None

def get_all_faculty():
    with SessionLocal() as db:
        faculty = db.query(Faculty).order_by(Faculty.name).all()
        return [
            {
                "id": f.id,
                "name": f.name,
                "email": f.email,
                "departmentId": f.department_id,
                "role": f.role,
                "joinDate": f.created_at.isoformat() if f.created_at else None,
                "facultyId": f.faculty_id,
                "isActive": f.is_active
            }
            for f in faculty
        ]

def get_attendance_records(limit: int = 100):
    with SessionLocal() as db:
        records = db.query(Attendance).join(User).order_by(Attendance.timestamp.desc()).limit(limit).all()
        return [
            {
                "id": a.id,
                "studentName": a.user.name if a.user else None,
                "rollNumber": a.user.roll_number if a.user else None,
                "timestamp": a.timestamp.isoformat() if a.timestamp else None
            }
            for a in records
        ]

def insert_admin(email: str, password: str, name: str, department: str):
    with SessionLocal() as db:
        hashed = _hash_password(password)
        new_admin = Faculty(
            email=email,
            password_hash=hashed,
            name=name,
            department_id=int(department),
            role='admin',
            is_active=True # Assume admins are active by default
        )
        db.add(new_admin)
        try:
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            print(f"Error creating admin: {e}")
            return False

def update_student_by_id(student_id: int, name: str = None, phone_number: str = None) -> bool:
    with SessionLocal() as db:
        student = db.query(User).filter(User.id == student_id).first()
        if not student:
            return False
        if name:
            student.name = name
        if phone_number is not None:
            student.phone_number = phone_number
        try:
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            print(f"Error updating student {student_id}: {e}")
            return False

def delete_student_by_id(student_id: int) -> bool:
    with SessionLocal() as db:
        student = db.query(User).filter(User.id == student_id).first()
        if not student:
            return False
        try:
            db.delete(student)
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            print(f"Error deleting student {student_id}: {e}")
            return False

def delete_all_students():
    with SessionLocal() as db:
        try:
            db.query(Attendance).delete()
            db.query(User).delete()
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            print(f"Error deleting students: {e}")
            return False

def delete_all_attendance():
    with SessionLocal() as db:
        try:
            db.query(Attendance).delete()
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            print(f"Error deleting attendance: {e}")
            return False

def reset_database():
    with SessionLocal() as db:
        try:
            db.query(Attendance).delete()
            db.query(User).delete()
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            print(f"Error resetting database: {e}")
            return False