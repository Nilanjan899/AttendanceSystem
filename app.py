import os
import cv2
import time
import datetime
import numpy as np
import threading
from flask import Flask, render_template, Response, request, jsonify, redirect, url_for
import database as db
import face_engine as fe
from email_utils import send_absence_email

app = Flask(__name__)
app.secret_key = 'supersecretkey'

simulated_days_offset = 0

def get_current_date():
    global simulated_days_offset
    return (datetime.datetime.now() + datetime.timedelta(days=simulated_days_offset)).strftime("%Y-%m-%d")

# Globals for state
system_state = 'IDLE'  # IDLE, VERIFY_TEACHER_FOR_ATTENDANCE, VERIFY_TEACHER_FOR_ENROLLMENT, ATTENDANCE, ENROLLMENT
video_source = 0
use_spoof_detection = True
current_student_enrolling = None
enrollment_embeddings = []
CAPTURE_FRAMES = 10
TEACHER_THRESHOLD = 0.81
STUDENT_THRESHOLD = 0.81

# Liveness state
blink_detected = False
real_consecutive_frames = 0
fail_consecutive_frames = 0
cooldown_until = 0

cap = None
lock = threading.Lock()

def get_video_capture():
    global cap, video_source
    if cap is None or not cap.isOpened():
        cap = cv2.VideoCapture(video_source)
    return cap

def release_video():
    global cap
    if cap is not None:
        cap.release()
        cap = None

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    role = data.get('role')
    username = data.get('username')
    password = data.get('password')
    
    if role == 'teacher':
        if username == 'admin' and password == 'admin':
            return jsonify({"success": True})
        return jsonify({"success": False, "message": "Invalid credentials"})
    else:
        student = db.get_student_details(username)
        if student:
            # We can use birthday as password for simplicity or just allow login
            if password == student['birthday']:
                return jsonify({"success": True, "student": student})
        return jsonify({"success": False, "message": "Invalid credentials"})

@app.route('/api/reset', methods=['POST'])
def reset_system():
    global system_state
    db.reset_db()
    with lock:
        system_state = 'IDLE'
    return jsonify({"success": True})

@app.route('/api/set_source', methods=['POST'])
def set_source():
    global video_source
    data = request.json
    src = data.get('source')
    if src == 'webcam':
        video_source = 0
    else:
        video_source = src # path to mp4
    release_video()
    return jsonify({"success": True})

@app.route('/api/upload_video', methods=['POST'])
def upload_video():
    global video_source
    if 'file' not in request.files:
        return jsonify({"success": False, "message": "No file part"})
    file = request.files['file']
    if file.filename == '':
        return jsonify({"success": False, "message": "No selected file"})
    
    os.makedirs('uploads', exist_ok=True)
    filepath = os.path.join('uploads', 'uploaded_video.mp4')
    file.save(filepath)
    
    video_source = filepath
    release_video()
    return jsonify({"success": True})

@app.route('/api/toggle_spoof', methods=['POST'])
def toggle_spoof():
    global use_spoof_detection
    data = request.json
    use_spoof_detection = data.get('use_spoof_detection', True)
    return jsonify({"success": True})

@app.route('/api/start_mode', methods=['POST'])
def start_mode():
    global system_state, current_student_enrolling, enrollment_embeddings
    global blink_detected, real_consecutive_frames, fail_consecutive_frames
    
    data = request.json
    mode = data.get('mode')
    
    with lock:
        if mode == 'teacher_enroll':
            system_state = 'TEACHER_ENROLLMENT'
            enrollment_embeddings = []
        elif mode == 'attendance':
            system_state = 'VERIFY_TEACHER_FOR_ATTENDANCE'
            blink_detected = False
            real_consecutive_frames = 0
            fail_consecutive_frames = 0
        elif mode == 'enrollment':
            system_state = 'VERIFY_TEACHER_FOR_ENROLLMENT'
            current_student_enrolling = {
                'student_id': data.get('student_id'),
                'name': data.get('name'),
                'phone': data.get('phone'),
                'email': data.get('email'),
                'birthday': data.get('birthday')
            }
            enrollment_embeddings = []
        elif mode == 'stop':
            system_state = 'VERIFY_TEACHER_FOR_STOP'
            
    return jsonify({"success": True})

@app.route('/api/resume', methods=['POST'])
def resume_system():
    global system_state
    with lock:
        if system_state == 'PAUSED_ATTENDANCE':
            system_state = 'ATTENDANCE'
        elif system_state == 'PAUSED_ENROLLMENT':
            system_state = 'ENROLLMENT'
    return jsonify({"success": True})

@app.route('/api/get_state', methods=['GET'])
def get_state():
    return jsonify({"state": system_state})

@app.route('/api/get_attendance', methods=['GET'])
def get_attendance():
    return jsonify({"data": db.get_attendance_data()})

@app.route('/api/next_day', methods=['POST'])
def next_day():
    global simulated_days_offset
    # Send emails to absent students for today
    students = db.get_all_students_embeddings()
    attendances = db.get_attendance_data()
    today = get_current_date()
    
    present_ids = [a['student_id'] for a in attendances if a['date'] == today and a['status'] == 'Present']
    
    for sid, sdata in students.items():
        if sid not in present_ids:
            details = db.get_student_details(sid)
            if details and details['email']:
                send_absence_email(details['email'], details['name'], today)
                
    simulated_days_offset += 1
    new_date = get_current_date()
    return jsonify({"success": True, "message": f"Time advanced by 1 day! System date is now {new_date}."})

last_logged = {}

current_frame = None
cached_faces = []
cached_texts = []
processing_lock = threading.Lock()

def ai_worker():
    global current_frame, cached_faces, cached_texts
    global system_state, enrollment_embeddings
    global blink_detected, real_consecutive_frames, fail_consecutive_frames, cooldown_until, last_logged
    
    frame_count = 0
    while True:
        time.sleep(0.01)
        
        with processing_lock:
            if current_frame is None:
                continue
            frame = current_frame.copy()
            state_locked = system_state
            
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        frame_count += 1
        
        new_cached_faces = []
        new_cached_texts = []
        
        if state_locked == 'IDLE':
            new_cached_faces = []
            
        elif state_locked == 'TEACHER_ENROLLMENT':
            if frame_count % 4 == 0:
                faces = fe.detect_faces(frame)
                new_cached_faces = faces
                if len(faces) > 0:
                    (x, y, w, h) = faces[0]
                    face_crop = frame[max(0, y):y+h, max(0, x):x+w]
                    if face_crop.size > 0:
                        emb = fe.get_embedding(frame)
                        if emb is not None:
                            enrollment_embeddings.append(emb)
                            if len(enrollment_embeddings) >= CAPTURE_FRAMES:
                                mean_emb = np.mean(enrollment_embeddings, axis=0)
                                db.save_teacher_embedding(mean_emb)
                                with lock:
                                    system_state = 'IDLE'
            else:
                new_cached_faces = cached_faces
                
        elif state_locked in ['VERIFY_TEACHER_FOR_ATTENDANCE', 'VERIFY_TEACHER_FOR_ENROLLMENT', 'VERIFY_TEACHER_FOR_STOP']:
            teacher_emb = db.get_teacher_embedding()
            if teacher_emb is None:
                with lock:
                    system_state = 'IDLE'
            else:
                if frame_count % 4 == 0:
                    faces = fe.detect_faces(frame)
                    new_cached_faces = faces
                    if len(faces) > 0:
                        (x, y, w, h) = faces[0]
                        face_crop = frame[max(0, y):y+h, max(0, x):x+w]
                        if face_crop.size > 0:
                            emb = fe.get_embedding(frame)
                            if emb is not None:
                                dist = fe.l2_distance(emb, teacher_emb)
                                if dist <= TEACHER_THRESHOLD:
                                    print(f"[Teacher Verification] Recognized Teacher! Distance: {dist}")
                                    with lock:
                                        if state_locked == 'VERIFY_TEACHER_FOR_ATTENDANCE':
                                            system_state = 'PAUSED_ATTENDANCE'
                                        elif state_locked == 'VERIFY_TEACHER_FOR_ENROLLMENT':
                                            system_state = 'PAUSED_ENROLLMENT'
                                        elif state_locked == 'VERIFY_TEACHER_FOR_STOP':
                                            system_state = 'IDLE'
                                else:
                                    print(f"[Teacher Verification] Face Not Recognized As Teacher. Distance: {dist}")
                else:
                    new_cached_faces = cached_faces
                    
        elif state_locked == 'ENROLLMENT':
            if frame_count % 4 == 0:
                faces = fe.detect_faces(frame)
                new_cached_faces = faces
                if len(faces) > 0:
                    (x, y, w, h) = faces[0]
                    face_crop = frame[max(0, y):y+h, max(0, x):x+w]
                    if face_crop.size > 0:
                        emb = fe.get_embedding(frame)
                        if emb is not None:
                            enrollment_embeddings.append(emb)
                            if len(enrollment_embeddings) >= CAPTURE_FRAMES:
                                mean_emb = np.mean(enrollment_embeddings, axis=0)
                                db.add_student(
                                    current_student_enrolling['student_id'],
                                    current_student_enrolling['name'],
                                    current_student_enrolling['phone'],
                                    current_student_enrolling['email'],
                                    current_student_enrolling['birthday'],
                                    mean_emb
                                )
                                with lock:
                                    system_state = 'IDLE'
            else:
                new_cached_faces = cached_faces
                
        elif state_locked == 'ATTENDANCE':
            now = time.time()
            if now < cooldown_until:
                new_cached_texts.append((f"Try Again Later ({int(cooldown_until - now)}s)", (10, 30), (0, 0, 255)))
                new_cached_faces = []
            else:
                if frame_count % 3 == 0:
                    faces = fe.detect_faces(frame)
                    new_cached_faces = faces
                    
                    if not blink_detected:
                        if fe.check_blink(rgb_frame):
                            blink_detected = True
                        new_cached_texts.append(("Please Blink", (10, 30), (0, 165, 255)))
                    else:
                        new_cached_texts.append(("Blink Detected", (10, 30), (0, 255, 0)))
                        
                        if len(faces) > 0:
                            (x, y, w, h) = faces[0]
                            face_crop = frame[max(0, y):y+h, max(0, x):x+w]
                            if face_crop.size > 0:
                                if use_spoof_detection:
                                    is_real = fe.check_spoof(frame, (x, y, w, h))
                                    if is_real:
                                        real_consecutive_frames += 1
                                        fail_consecutive_frames = 0
                                    else:
                                        fail_consecutive_frames += 1
                                        real_consecutive_frames = 0
                                        
                                    if fail_consecutive_frames >= 3:
                                        cooldown_until = time.time() + 30
                                        blink_detected = False
                                        real_consecutive_frames = 0
                                        fail_consecutive_frames = 0
                                else:
                                    real_consecutive_frames = 15
                                    
                                if real_consecutive_frames >= 5:
                                    emb = fe.get_embedding(frame)
                                    if emb is not None:
                                        students_db = db.get_all_students_embeddings()
                                        best_dist = 999
                                        best_id = None
                                        best_name = None
                                        for sid, sdata in students_db.items():
                                            dist = fe.l2_distance(emb, sdata['embedding'])
                                            if dist < best_dist:
                                                best_dist = dist
                                                best_id = sid
                                                best_name = sdata['name']
                                                
                                        if best_dist <= STUDENT_THRESHOLD:
                                            today = get_current_date()
                                            key = f"{best_id}_{today}"
                                            if key not in last_logged:
                                                db.log_attendance(best_id, today)
                                                last_logged[key] = time.time()
                                                new_cached_texts.append((f"Welcome {best_name}!", (10, 70), (0, 255, 0)))
                                            else:
                                                new_cached_texts.append((f"Already registered: {best_name}", (10, 70), (255, 255, 0)))
                                                
                                            if real_consecutive_frames >= 12:
                                                blink_detected = False
                                                real_consecutive_frames = 0
                                        else:
                                            new_cached_texts.append(("Unrecognized Student", (10, 70), (0, 0, 255)))
                else:
                    new_cached_faces = cached_faces
                    new_cached_texts = cached_texts
                    
        with processing_lock:
            cached_faces = new_cached_faces
            cached_texts = new_cached_texts

def generate_frames():
    global current_frame, cached_faces, cached_texts, cap, system_state, video_source
    
    while True:
        state_locked = system_state
        
        if state_locked in ['PAUSED_ATTENDANCE', 'PAUSED_ENROLLMENT']:
            # If webcam, read and discard frame to keep buffer clean
            if video_source == 0:
                c = get_video_capture()
                c.read()
                
            display = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(display, "TEACHER VERIFIED", (100, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 0), 2)
            cv2.putText(display, "Camera Paused.", (100, 250), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 165, 255), 2)
            cv2.putText(display, "Click 'Resume Camera' to begin.", (100, 300), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 1)
            
            ret, buffer = cv2.imencode('.jpg', display)
            frame_bytes = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
            time.sleep(0.1)
            continue

        c = get_video_capture()
        success, frame = c.read()
        if not success:
            if video_source != 0:
                c.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue
            time.sleep(0.1)
            continue
            
        with processing_lock:
            current_frame = frame.copy()
            faces_to_draw = list(cached_faces)
            texts_to_draw = list(cached_texts)
            
        display = frame.copy()
        
        if state_locked == 'IDLE':
            cv2.putText(display, "IDLE MODE", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
        elif state_locked in ['VERIFY_TEACHER_FOR_ATTENDANCE', 'VERIFY_TEACHER_FOR_ENROLLMENT', 'VERIFY_TEACHER_FOR_STOP']:
            cv2.putText(display, "VERIFYING TEACHER...", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 165, 255), 2)
        elif state_locked == 'TEACHER_ENROLLMENT':
            cv2.putText(display, f"Capturing Teacher: {len(enrollment_embeddings)}/{CAPTURE_FRAMES}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        elif state_locked == 'ENROLLMENT':
            cv2.putText(display, f"Enrolling Student: {len(enrollment_embeddings)}/{CAPTURE_FRAMES}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
            
        for (text, pos, color) in texts_to_draw:
            cv2.putText(display, text, pos, cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)
            
        for (x, y, w, h) in faces_to_draw:
            cv2.rectangle(display, (x, y), (x+w, y+h), (0, 255, 0) if state_locked != 'ATTENDANCE' else (255, 255, 255), 2)
            
        ret, buffer = cv2.imencode('.jpg', display)
        frame_bytes = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/')
def index():
    return render_template('index.html')

if __name__ == '__main__':
    db.init_db()
    threading.Thread(target=ai_worker, daemon=True).start()
    app.run(host='0.0.0.0', port=5000, debug=False)
