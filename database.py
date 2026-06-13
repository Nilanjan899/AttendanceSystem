import sqlite3
import datetime
import json
import numpy as np
import os

DB_PATH = 'attendance.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Users table (Teacher login)
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT,
            username TEXT UNIQUE,
            password TEXT,
            embedding TEXT
        )
    ''')
    
    # Students table
    c.execute('''
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT UNIQUE,
            name TEXT,
            phone TEXT,
            email TEXT,
            birthday TEXT,
            embedding TEXT
        )
    ''')
    
    # Attendance table
    c.execute('''
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT,
            date TEXT,
            status TEXT,
            FOREIGN KEY(student_id) REFERENCES students(student_id)
        )
    ''')
    
    # Check if admin exists
    c.execute("SELECT * FROM users WHERE username='admin'")
    if not c.fetchone():
        c.execute("INSERT INTO users (role, username, password, embedding) VALUES ('teacher', 'admin', 'admin', '')")
    
    conn.commit()
    conn.close()

def save_teacher_embedding(embedding):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    emb_str = json.dumps(embedding.tolist()) if embedding is not None else ""
    c.execute("UPDATE users SET embedding=? WHERE username='admin'", (emb_str,))
    conn.commit()
    conn.close()

def get_teacher_embedding():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT embedding FROM users WHERE username='admin'")
    res = c.fetchone()
    conn.close()
    if res and res[0]:
        try:
            return np.array(json.loads(res[0]), dtype=np.float32)
        except:
            return None
    return None

def add_student(student_id, name, phone, email, birthday, embedding):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    emb_str = json.dumps(embedding.tolist()) if embedding is not None else ""
    try:
        c.execute('''
            INSERT INTO students (student_id, name, phone, email, birthday, embedding)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (student_id, name, phone, email, birthday, emb_str))
        conn.commit()
        success = True
    except sqlite3.IntegrityError:
        # Update existing
        c.execute('''
            UPDATE students SET name=?, phone=?, email=?, birthday=?, embedding=? WHERE student_id=?
        ''', (name, phone, email, birthday, emb_str, student_id))
        conn.commit()
        success = True
    conn.close()
    return success

def get_all_students_embeddings():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT student_id, name, embedding FROM students")
    rows = c.fetchall()
    conn.close()
    
    db = {}
    for r in rows:
        if r[2]:
            db[r[0]] = {
                'name': r[1],
                'embedding': np.array(json.loads(r[2]), dtype=np.float32)
            }
    return db

def log_attendance(student_id, date=None):
    if date is None:
        date = datetime.datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Check if already logged for the day
    c.execute("SELECT * FROM attendance WHERE student_id=? AND date=?", (student_id, date))
    if not c.fetchone():
        c.execute("INSERT INTO attendance (student_id, date, status) VALUES (?, ?, 'Present')", (student_id, date))
        conn.commit()
        conn.close()
        return True # newly logged
    conn.close()
    return False # already logged

def get_attendance_data():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        SELECT s.student_id, s.name, a.date, a.status 
        FROM students s 
        LEFT JOIN attendance a ON s.student_id = a.student_id
        ORDER BY a.date DESC
    ''')
    rows = c.fetchall()
    conn.close()
    return [{"student_id": r[0], "name": r[1], "date": r[2], "status": r[3]} for r in rows]

def get_student_details(student_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT name, phone, email, birthday FROM students WHERE student_id=?", (student_id,))
    res = c.fetchone()
    conn.close()
    if res:
        return {"name": res[0], "phone": res[1], "email": res[2], "birthday": res[3]}
    return None

def reset_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM attendance")
    c.execute("DELETE FROM students")
    c.execute("DELETE FROM users")
    c.execute("INSERT INTO users (role, username, password, embedding) VALUES ('teacher', 'admin', 'admin', '')")
    conn.commit()
    conn.close()

if __name__ == '__main__':
    init_db()
