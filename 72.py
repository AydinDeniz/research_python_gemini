import csv
import smtplib
import ssl
import time
import random
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# --- Configuration ---
SMTP_SERVER = "smtp.gmail.com" # Replace with your server (e.g., Siemens internal relay)
SMTP_PORT = 465
SENDER_EMAIL = "your-email@example.com"
SENDER_PASSWORD = "your-app-password" # Use App Passwords, never your main password!

class SiemensMailer:
    def __init__(self):
        self.context = ssl.create_default_context()
        self.stats = {"success": 0, "failed": 0, "retries": 0}

    def send_custom_email(self, receiver_name, receiver_email, project_name):
        # Create the root message and set the headers
        message = MIMEMultipart()
        message["From"] = SENDER_EMAIL
        message["To"] = receiver_email
        message["Subject"] = f"Update: {project_name} Progress"

        body = f"""
        Hello {receiver_name},

        This is an automated update regarding the {project_name} project. 
        Our latest milestones have been reached successfully.

        Best regards,
        Siemens Project Automation Bot
        """
        message.attach(MIMEText(body, "plain"))

        # Retry Logic with Exponential Backoff
        max_retries = 3
        for n in range(max_retries):
            try:
                with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, context=self.context) as server:
                    server.login(SENDER_EMAIL, SENDER_PASSWORD)
                    server.sendmail(SENDER_EMAIL, receiver_email, message.as_string())
                
                print(f"✅ Email sent to {receiver_email}")
                self.stats["success"] += 1
                return True
            
            except Exception as e:
                wait_time = (2 ** n) + random.uniform(0, 1)
                print(f"⚠️ Attempt {n+1} failed for {receiver_email}: {e}. Retrying in {wait_time:.2f}s...")
                self.stats["retries"] += 1
                time.sleep(wait_time)
        
        print(f"❌ Permanent failure for {receiver_email}")
        self.stats["failed"] += 1
        return False

# --- Execution ---
mailer = SiemensMailer()

print("🚀 Starting Siemens Automated Mailer...")

with open("contacts.csv", mode="r") as file:
    reader = csv.DictReader(file)
    for row in reader:
        mailer.send_custom_email(row['name'], row['email'], row['project'])
        # Rate limiting: wait 1 second between recipients to avoid spam filters
        time.sleep(1)

# --- Final Report ---
total = mailer.stats["success"] + mailer.stats["failed"]
success_rate = (mailer.stats["success"] / total) * 100 if total > 0 else 0

print("\n" + "="*30)
print("📊 FINAL DELIVERY REPORT")
print(f"Total Processed: {total}")
print(f"Successes: {mailer.stats['success']}")
print(f"Failures: {mailer.stats['failed']}")
print(f"Retries Performed: {mailer.stats['retries']}")
print(f"Success Rate: {success_rate:.2f}%")
print("="*30)