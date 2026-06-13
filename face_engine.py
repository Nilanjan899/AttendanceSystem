import cv2
import numpy as np
import torch
import torch.nn as nn
from torchvision import models, transforms
from deepface import DeepFace
import mediapipe as mp
import math
from PIL import Image
import requests
import base64

KAGGLE_API_URL = "https://marcene-featherless-viscidly.ngrok-free.dev"  # MUST BE UPDATED BY USER

MODEL_NAME = "Facenet"
DETECTOR = "opencv"

import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

base_options = python.BaseOptions(model_asset_path='face_landmarker.task')
options = vision.FaceLandmarkerOptions(
    base_options=base_options,
    output_face_blendshapes=True,
    output_facial_transformation_matrixes=True,
    num_faces=1
)
detector = vision.FaceLandmarker.create_from_options(options)

# EAR indices
LEFT_EYE = [33, 160, 158, 133, 153, 144]
RIGHT_EYE = [362, 385, 387, 263, 373, 380]

def eye_aspect_ratio(landmarks, eye_indices):
    def dist(p1, p2):
        return math.hypot(p1.x - p2.x, p1.y - p2.y)
    
    A = dist(landmarks[eye_indices[1]], landmarks[eye_indices[5]])
    B = dist(landmarks[eye_indices[2]], landmarks[eye_indices[4]])
    C = dist(landmarks[eye_indices[0]], landmarks[eye_indices[3]])
    
    if C == 0: return 0
    return (A + B) / (2.0 * C)

def check_blink(frame_rgb):
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
    results = detector.detect(mp_image)
    if results.face_landmarks:
        for face_landmarks in results.face_landmarks:
            left_ear = eye_aspect_ratio(face_landmarks, LEFT_EYE)
            right_ear = eye_aspect_ratio(face_landmarks, RIGHT_EYE)
            ear = (left_ear + right_ear) / 2.0
            return ear < 0.20 # threshold for blink
    return False

# Load PyTorch Model
def build_effnet_b1_last_4_blocks():
    model = models.efficientnet_b1(weights=models.EfficientNet_B1_Weights.DEFAULT)
    for param in model.parameters():
        param.requires_grad = False
    for layer in model.features[-4:]:
        for param in layer.parameters():
            param.requires_grad = True
    in_features = model.classifier[1].in_features
    model.classifier = nn.Sequential(
        nn.Dropout(p=0.2, inplace=True),
        nn.Linear(in_features, 2)
    )
    return model

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
spoof_model = build_effnet_b1_last_4_blocks()
checkpoint_path = r"C:\Users\snila\Downloads\Attendance System First draft\best_effnet_b1.pth"
try:
    checkpoint = torch.load(checkpoint_path, map_location=device)
    if any(k.startswith("module.") for k in checkpoint.keys()):
        new_state_dict = {k.replace("module.", ""): v for k, v in checkpoint.items()}
        spoof_model.load_state_dict(new_state_dict)
    else:
        spoof_model.load_state_dict(checkpoint)
    spoof_model = spoof_model.to(device)
    spoof_model.eval()
    SPOOF_MODEL_LOADED = True
except Exception as e:
    print(f"Warning: Could not load PyTorch model: {e}")
    SPOOF_MODEL_LOADED = False

transform = transforms.Compose([
    transforms.Resize((240, 240)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
])

def check_spoof(frame_bgr, face_box):
    if not SPOOF_MODEL_LOADED:
        return True # Fallback if model not present
    x, y, w, h = face_box
    face_roi = frame_bgr[max(0, y):y+h, max(0, x):x+w]
    if face_roi.size == 0:
        return False
    
    img = Image.fromarray(cv2.cvtColor(face_roi, cv2.COLOR_BGR2RGB))
    img_t = transform(img).unsqueeze(0).to(device)
    
    with torch.no_grad():
        out = spoof_model(img_t)
        _, preds = torch.max(out, 1)
        pred_class = preds.item()
        
        is_real = (pred_class == 0)
        print(f"[Spoof Detection] Model Prediction: {pred_class} -> {'Real' if is_real else 'Spoof'}")
        return is_real

def get_embedding(frame_bgr: np.ndarray) -> np.ndarray | None:
    try:
        # Encode image to jpg and then base64
        _, buffer = cv2.imencode('.jpg', frame_bgr)
        img_b64 = base64.b64encode(buffer).decode('utf-8')
        
        response = requests.post(
            f"{KAGGLE_API_URL}/api/get_embedding",
            json={"image_b64": img_b64},
            timeout=15 # Wait up to 15 seconds for Kaggle API
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get("success"):
                embedding = np.array(data["embedding"], dtype=np.float32)
                print("[Embedding] Successfully generated face embedding via Kaggle API.")
                return embedding
            else:
                print(f"[Embedding API Error]: {data.get('error')}")
                return None
        else:
            print(f"[Embedding API Error]: HTTP {response.status_code}")
            return None
            
    except Exception as e:
        print(f"Error extracting embedding via API: {e}")
        return None

def l2_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))

face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

def detect_faces(frame_bgr):
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.1, 5)
    return faces
