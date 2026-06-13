#  AI-Powered Smart Attendance System

A highly robust, multi-threaded facial recognition attendance system built with **Flask**, **OpenCV**, **DeepFace**, **MediaPipe**, and **PyTorch**. Designed to be highly scalable, it features real-time liveness detection, anti-spoofing measures, and the ability to offload heavy deep learning computations to remote GPU instances (like Kaggle) using Ngrok.

---

##  Key Features

*   **Multi-Role Access Control**: Distinct Teacher and Student dashboards with dedicated functionalities.
*   **Secure Teacher Gatekeeping**: System requires successful Teacher Face Verification before initiating any Student Enrollment or Attendance phases.
*   **Multi-Threaded Architecture**: AI processing is decoupled into a background thread (`ai_worker`), ensuring the live video feed (webcam or uploaded `.mp4`) remains perfectly fluid at 30+ FPS without freezing.
*   **Dual-Layer Anti-Spoofing**:
    1.  **Liveness (Blink) Detection**: Uses Google's MediaPipe Face Landmarker to enforce physical blink checks.
    2.  **Spoof Detection Model**: Uses a custom-trained PyTorch `EfficientNet_B1` model to identify printed photos or digital screens.
*   **Cloud GPU Offloading**: Seamlessly offload the computationally expensive `Facenet` embedding extraction to a free Kaggle GPU notebook via an automated Ngrok API tunnel.
*   **Smart Camera Pause**: Instantly pauses the camera (or video file) immediately after Teacher Verification to prevent accidental double-captures.
*   **Simulated Time Travel**: Built-in "Next Day" simulator that mathematically advances the system's internal clock to test consecutive attendance logic.
*   **Automated Absence Emails**: Automatically identifies absent students at the end of the day and sends warning emails via SMTP.
*   **Database Management**: Includes a 1-click "Factory Reset" to securely wipe SQLite databases for fresh deployments.

---

##  Architecture Overview

The system is designed with a **Producer-Consumer** multithreaded architecture. 
*   **The Main Thread (Producer)** handles the Flask HTTP server and reads continuous frames from the OpenCV `VideoCapture` object. It serves these frames directly to the browser UI, ensuring zero lag.
*   **The AI Worker Thread (Consumer)** grabs every 3rd or 4th frame, runs the intensive HaarCascade face detection, MediaPipe liveness checks, PyTorch spoof inference, and DeepFace embedding extraction. It then updates shared "cached" bounding boxes and text overlays, which the Main Thread instantly draws.

![System Architecture Overview]

---

##  Detailed Data Flow Diagram

The diagram below illustrates the complete data flow through the system — from when a user clicks "Start Attendance" to when a student is successfully logged in the database:

![Data Flow Diagram]

### Flow Summary

| Step | Component | Action |
|------|-----------|--------|
| 1 | **Browser → Flask** | User clicks "Start Attendance" or "Start Enrollment" |
| 2 | **Flask (Main Thread)** | Reads frames from Webcam/MP4 and streams to browser at 30+ FPS |
| 3 | **Flask → AI Worker** | Shares every 3rd–4th frame via shared memory (`current_frame`) |
| 4 | **AI Worker** | Runs HaarCascade face detection on the frame |
| 5 | **AI Worker → MediaPipe** | Checks for blink (liveness verification) |
| 6 | **AI Worker → PyTorch** | Runs EfficientNet B1 spoof classification (Real vs Spoof) |
| 7 | **AI Worker → Kaggle GPU** | Sends base64-encoded frame via HTTP POST to Ngrok tunnel |
| 8 | **Kaggle GPU** | Runs DeepFace FaceNet model, returns L2-normalized embedding |
| 9 | **AI Worker → SQLite** | Compares embedding against stored records using L2 distance |
| 10 | **AI Worker → Flask** | Updates cached overlays (bounding boxes, welcome text) for display |

---

##  Installation & Setup

### 1. Local Requirements
Ensure you have Python 3.10+ installed. Install the required dependencies:
```bash
pip install -r requirements.txt
```

Ensure your directory contains the following assets:
*   `best_effnet_b1.pth`: Your custom PyTorch spoof detection weights.
*   `face_landmarker.task`: MediaPipe face landmarker asset.

### 2. Kaggle GPU Setup (Optional but Recommended)
To prevent your local CPU from overheating during DeepFace embedding extraction:
1. Open a new Kaggle Notebook and enable the **GPU T4 x2** accelerator.
2. Install dependencies in the first cell: `!pip install deepface pyngrok flask opencv-python-headless`
3. Paste the contents of `kaggle_api_server.py` into a cell.
4. Replace `PERSONAL_AUTH_TOKEN` with your Ngrok token.
5. Run the cell. Copy the generated `*.ngrok-free.app` URL.
6. Open your local `face_engine.py` and paste the URL into the `KAGGLE_API_URL` variable.

### 3. Running the Application
```bash
python app.py
```
*   Access the web interface at: `http://127.0.0.1:5000`
*   **First Run**: Click `Enroll Teacher Face` to set up the system administrator.

---

##  Project Structure

*   **`app.py`**: The main Flask application, routing logic, and the `ai_worker` multi-threading engine.
*   **`face_engine.py`**: Contains all computer vision logic (MediaPipe blink detection, PyTorch Anti-Spoofing, and HTTP requests to Kaggle).
*   **`database.py`**: SQLite3 wrapper for handling teacher embeddings, student records, and attendance logs.
*   **`email_utils.py`**: SMTP utility for dispatching automated emails to absent students.
*   **`kaggle_api_server.py`**: The remote Flask API script designed to be run in a Kaggle Notebook for GPU acceleration.
*   **`/templates` & `/static`**: HTML, CSS, and JS files for the responsive web frontend.

---

##  Testing Time Travel

To test absence emails without waiting 24 hours:
1. Enroll a few students.
2. Mark only *one* student present.
3. Click the **Simulate Next Day** button. 
4. The system's internal clock will shift forward by +1 day, and all students who were not marked present for the "previous" day will instantly receive an absence email.
