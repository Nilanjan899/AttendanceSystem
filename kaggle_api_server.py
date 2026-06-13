# KAGGLE NOTEBOOK INSTRUCTIONS:
# 1. Open a new Kaggle Notebook.
# 2. In the first cell, install dependencies:
#    !pip install deepface pyngrok flask opencv-python-headless
# 3. Paste this entire script into the second cell.
# 4. Replace "YOUR_NGROK_AUTH_TOKEN_HERE" with your actual ngrok auth token.
# 5. Run the cell. Copy the NGROK URL it prints out and paste it into your local `face_engine.py`.

import os
import cv2
import numpy as np
import base64
from flask import Flask, request, jsonify
from deepface import DeepFace
from pyngrok import ngrok, conf
import tensorflow as tf

# Force TensorFlow to use GPU and configure memory growth
gpus = tf.config.list_physical_devices('GPU')
if gpus:
    try:
        print(f"🔥 GPU Detected: {len(gpus)} GPU(s) available!")
        for gpu in gpus:
            tf.config.experimental.set_memory_growth(gpu, True)
            print(f"   - {gpu.name} initialized with memory growth.")
    except RuntimeError as e:
        print(f"GPU Error: {e}")
else:
    print("⚠️ WARNING: No GPU detected. DeepFace will run on CPU, which is much slower!")

# --- CONFIGURATION ---
NGROK_AUTH_TOKEN = "PERSONAL_AUTH_TOKEN"
MODEL_NAME = "Facenet"
DETECTOR = "opencv"
# ---------------------

conf.get_default().auth_token = NGROK_AUTH_TOKEN

app = Flask(__name__)

print("Pre-loading DeepFace model into GPU/Memory...")
try:
    DeepFace.build_model(MODEL_NAME)
    print("Model loaded successfully!")
except Exception as e:
    print(f"Model load warning: {e}")

@app.route('/api/get_embedding', methods=['POST'])
def get_embedding_api():
    try:
        data = request.json
        if not data or 'image_b64' not in data:
            return jsonify({"success": False, "error": "No image data provided"}), 400
            
        # Decode image
        img_data = base64.b64decode(data['image_b64'])
        nparr = np.frombuffer(img_data, np.uint8)
        frame_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if frame_bgr is None:
            return jsonify({"success": False, "error": "Could not decode image"}), 400
            
        # Get embedding
        result = DeepFace.represent(
            img_path      = frame_bgr,
            model_name    = MODEL_NAME,
            detector_backend = DETECTOR,
            enforce_detection = True,
        )
        
        embedding = np.array(result[0]["embedding"], dtype=np.float32)
        
        # L2 Normalization (as requested in your original code)
        norm = np.linalg.norm(embedding)
        if norm != 0:
            embedding = embedding / norm
            
        # Convert to list for JSON serialization
        embedding_list = [float(x) for x in embedding.tolist()]
            
        return jsonify({
            "success": True, 
            "embedding": embedding_list
        })
        
    except Exception as e:
        print(f"API Processing Error: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

if __name__ == '__main__':
    # Kill any existing ngrok tunnels
    ngrok.kill()
    
    # Open a ngrok tunnel to the HTTP server
    public_url = ngrok.connect(5000).public_url
    
    print("\n" + "=" * 60)
    print(f"🚀 NGROK URL: {public_url}")
    print("COPY THIS URL AND PASTE IT INTO YOUR LOCAL face_engine.py")
    print("=" * 60 + "\n")
    
    # Disable flask output to keep console clean
    import logging
    log = logging.getLogger('werkzeug')
    log.setLevel(logging.ERROR)
    
    app.run(host='0.0.0.0', port=5000)
