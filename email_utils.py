import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

SENDER_EMAIL = "nilanjans444@gmail.com"
SENDER_PASSWORD = "helloBrother@123"

def send_absence_email(receiver_email, student_name, date):
    if not receiver_email:
        return False
    
    subject = f"Attendance Alert: Missed Class on {date}"
    body = f"""Hello {student_name},

We noticed that your attendance was not recorded for {date}. 
Please ensure you attend regularly. If this is a mistake, contact your teacher.

Regards,
Attendance System
"""
    msg = MIMEMultipart()
    msg['From'] = SENDER_EMAIL
    msg['To'] = receiver_email
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))
    
    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        text = msg.as_string()
        server.sendmail(SENDER_EMAIL, receiver_email, text)
        server.quit()
        return True
    except Exception as e:
        print(f"Failed to send email to {receiver_email}: {e}")
        return False
