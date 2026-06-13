let currentRole = 'student';
let currentUser = null;
let stateInterval = null;
let chartInstance = null;

// DOM Elements
const loginScreen = document.getElementById('login-screen');
const teacherDash = document.getElementById('teacher-dashboard');
const studentDash = document.getElementById('student-dashboard');
const btnStudentLogin = document.getElementById('btn-student-login');
const btnTeacherLogin = document.getElementById('btn-teacher-login');
const enrollModal = document.getElementById('enrollment-modal');

// --- Login Logic ---
btnStudentLogin.addEventListener('click', () => {
    currentRole = 'student';
    btnStudentLogin.classList.add('active');
    btnTeacherLogin.classList.remove('active');
});

btnTeacherLogin.addEventListener('click', () => {
    currentRole = 'teacher';
    btnTeacherLogin.classList.add('active');
    btnStudentLogin.classList.remove('active');
});

document.getElementById('btn-login').addEventListener('click', async () => {
    const user = document.getElementById('username').value;
    const pass = document.getElementById('password').value;
    const err = document.getElementById('login-error');
    
    if(!user || !pass) {
        err.innerText = "Please fill all fields";
        return;
    }
    
    try {
        const res = await fetch('/api/login', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({role: currentRole, username: user, password: pass})
        });
        const data = await res.json();
        
        if(data.success) {
            err.innerText = "";
            loginScreen.classList.remove('active');
            loginScreen.classList.add('hidden');
            
            if(currentRole === 'teacher') {
                teacherDash.classList.remove('hidden');
                teacherDash.classList.add('active');
                initTeacherDash();
            } else {
                studentDash.classList.remove('hidden');
                studentDash.classList.add('active');
                initStudentDash(data.student);
            }
        } else {
            err.innerText = data.message;
        }
    } catch(e) {
        err.innerText = "Connection error";
    }
});

document.getElementById('btn-factory-reset').addEventListener('click', async () => {
    if(confirm("WARNING: This will permanently delete ALL students, attendance records, and teacher embeddings from the database. Are you sure?")) {
        try {
            await fetch('/api/reset', { method: 'POST' });
            alert("System has been successfully reset to a clean slate.");
            location.reload();
        } catch(e) {
            alert("Failed to reset system.");
        }
    }
});

function logout() {
    currentUser = null;
    if(stateInterval) clearInterval(stateInterval);
    
    teacherDash.classList.add('hidden');
    teacherDash.classList.remove('active');
    studentDash.classList.add('hidden');
    studentDash.classList.remove('active');
    
    loginScreen.classList.remove('hidden');
    loginScreen.classList.add('active');
}

// --- Teacher Dashboard ---
function initTeacherDash() {
    document.getElementById('video-stream').src = '/video_feed';
    fetchAttendance();
    stateInterval = setInterval(updateState, 1000);
}

async function updateState() {
    try {
        const res = await fetch('/api/get_state');
        const data = await res.json();
        document.getElementById('state-display').innerText = `Current State: ${data.state}`;
        
        const btnResume = document.getElementById('btn-resume-camera');
        if(data.state && data.state.startsWith('PAUSED_')) {
            btnResume.style.display = 'inline-block';
        } else {
            btnResume.style.display = 'none';
        }
        
        fetchAttendance(); // refresh table frequently
    } catch(e) {}
}

async function fetchAttendance() {
    const res = await fetch('/api/get_attendance');
    const data = await res.json();
    const tbody = document.querySelector('#attendance-table tbody');
    tbody.innerHTML = '';
    data.data.forEach(row => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td>${row.student_id}</td>
            <td>${row.name}</td>
            <td>${row.date || 'N/A'}</td>
            <td>${row.status || 'Absent'}</td>
        `;
        tbody.appendChild(tr);
    });
}

document.getElementById('video-source-type').addEventListener('change', (e) => {
    if(e.target.value === 'mp4') {
        document.getElementById('video-upload').style.display = 'block';
    } else {
        document.getElementById('video-upload').style.display = 'none';
    }
});

document.getElementById('btn-set-source').addEventListener('click', async () => {
    const type = document.getElementById('video-source-type').value;
    if(type === 'webcam') {
        await fetch('/api/set_source', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({source: 'webcam'})
        });
        alert('Switched to Live Webcam');
    } else {
        const fileInput = document.getElementById('video-upload');
        if(fileInput.files.length === 0) {
            alert('Please select an MP4 file to upload');
            return;
        }
        
        const btn = document.getElementById('btn-set-source');
        const oldText = btn.innerText;
        btn.innerText = 'Uploading...';
        btn.disabled = true;
        
        const formData = new FormData();
        formData.append('file', fileInput.files[0]);
        
        try {
            const res = await fetch('/api/upload_video', {
                method: 'POST',
                body: formData
            });
            const data = await res.json();
            if(data.success) {
                alert('Uploaded and switched to MP4 video');
            } else {
                alert('Upload failed: ' + data.message);
            }
        } catch(e) {
            alert('Error uploading file');
        } finally {
            btn.innerText = oldText;
            btn.disabled = false;
        }
    }
});

document.getElementById('toggle-spoof').addEventListener('change', async (e) => {
    await fetch('/api/toggle_spoof', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({use_spoof_detection: e.target.checked})
    });
});

document.getElementById('btn-start-attendance').addEventListener('click', async () => {
    await fetch('/api/start_mode', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mode: 'attendance'})
    });
});

document.getElementById('btn-stop-mode').addEventListener('click', async () => {
    await fetch('/api/start_mode', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mode: 'stop'})
    });
});

document.getElementById('btn-resume-camera').addEventListener('click', async () => {
    await fetch('/api/resume', { method: 'POST' });
});

document.getElementById('btn-start-enroll').addEventListener('click', () => {
    enrollModal.classList.remove('hidden');
});

document.getElementById('btn-enroll-teacher').addEventListener('click', async () => {
    await fetch('/api/start_mode', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mode: 'teacher_enroll'})
    });
});

function closeModal() {
    enrollModal.classList.add('hidden');
}

document.getElementById('btn-submit-enroll').addEventListener('click', async () => {
    const student_id = document.getElementById('enroll-id').value;
    const name = document.getElementById('enroll-name').value;
    const phone = document.getElementById('enroll-phone').value;
    const email = document.getElementById('enroll-email').value;
    const birthday = document.getElementById('enroll-birthday').value;
    
    if(!student_id || !name) return alert('ID and Name required');
    
    await fetch('/api/start_mode', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            mode: 'enrollment',
            student_id, name, phone, email, birthday
        })
    });
    
    closeModal();
});

document.getElementById('btn-next-day').addEventListener('click', async () => {
    const res = await fetch('/api/next_day', { method: 'POST' });
    const data = await res.json();
    alert(data.message);
});

document.getElementById('btn-export-csv').addEventListener('click', async () => {
    const res = await fetch('/api/get_attendance');
    const data = await res.json();
    let csvContent = "data:text/csv;charset=utf-8,ID,Name,Date,Status\n";
    data.data.forEach(row => {
        csvContent += `${row.student_id},${row.name},${row.date},${row.status}\n`;
    });
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", "attendance.csv");
    document.body.appendChild(link);
    link.click();
});

// --- Student Dashboard ---
function initStudentDash(student) {
    document.getElementById('student-name').innerText = student.name;
    document.getElementById('student-id-display').innerText = `Phone: ${student.phone}`;
    document.getElementById('student-avatar').innerText = student.name.charAt(0).toUpperCase();
    
    // Fake data for visualization as we don't have extensive history
    const attendancePercent = Math.floor(Math.random() * 20) + 80; // 80-100%
    document.getElementById('attendance-percent').innerText = `${attendancePercent}%`;
    const circle = document.getElementById('attendance-percent-circle');
    circle.style.background = `conic-gradient(var(--success) ${attendancePercent}%, rgba(255,255,255,0.1) 0)`;
    
    renderChart();
}

function renderChart() {
    const ctx = document.getElementById('attendanceChart').getContext('2d');
    if(chartInstance) chartInstance.destroy();
    
    chartInstance = new Chart(ctx, {
        type: 'line',
        data: {
            labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'],
            datasets: [{
                label: 'Weekly Attendance',
                data: [1, 1, 0, 1, 1], // 1 = present, 0 = absent (fake data for demo)
                borderColor: '#00d2ff',
                backgroundColor: 'rgba(0, 210, 255, 0.2)',
                borderWidth: 2,
                fill: true,
                tension: 0.4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: { beginAtZero: true, max: 1, ticks: { stepSize: 1 } }
            },
            plugins: {
                legend: { labels: { color: '#fff' } }
            }
        }
    });
}
