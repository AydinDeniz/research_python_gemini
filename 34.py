import requests
from bs4 import BeautifulSoup
from scapy.all import IP, TCP, sr1
import json

# --- Configuration ---
TARGET_URL = "http://internal-siemens-app.local/login"
# In a Siemens environment, use the internal AI API endpoint
AI_MODEL = "gpt-4" 

class GuardianScanner:
    def __init__(self, url):
        self.url = url
        self.vulnerabilities = []

    def scan_network_surface(self, target_ip):
        """Uses Scapy to check for open management ports (e.g., SSH, HTTP)."""
        print(f"--- Scanning Network Surface: {target_ip} ---")
        ports = [22, 80, 443, 8080]
        for port in ports:
            pkt = IP(dst=target_ip)/TCP(dport=port, flags="S")
            resp = sr1(pkt, timeout=1, verbose=0)
            if resp and resp.haslayer(TCP) and resp.getlayer(TCP).flags == 0x12:
                print(f"Port {port} is OPEN (Potential Attack Vector)")

    def check_xss_csrf(self):
        """Analyzes HTML for missing CSRF tokens and unsanitized inputs."""
        response = requests.get(self.url)
        soup = BeautifulSoup(response.text, 'html.parser')
        forms = soup.find_all('form')

        for form in forms:
            # Check for CSRF Token
            has_csrf = any(input_tag.get('name') == 'csrf_token' for input_tag in form.find_all('input'))
            if not has_csrf:
                self.vulnerabilities.append({
                    "type": "CSRF",
                    "detail": f"Form at {self.url} is missing a CSRF protection token.",
                    "severity": 7.5
                })

            # Check for XSS in inputs
            for input_tag in form.find_all('input'):
                if input_tag.get('type') == 'text':
                    self.vulnerabilities.append({
                        "type": "Potential XSS",
                        "detail": f"Input field '{input_tag.get('name')}' lacks explicit sanitization attributes.",
                        "severity": 6.0
                    })

    def get_ai_remediation(self, vuln):
        """Queries the AI to provide Siemens-standard fix suggestions."""
        prompt = f"Provide a secure coding remediation for a {vuln['type']} vulnerability: {vuln['detail']}. Use Python/Flask examples."
        
        # Mocking the AI call (Replace with actual OpenAI/Siemens AI API call)
        # response = openai.ChatCompletion.create(model=AI_MODEL, messages=[{"role": "user", "content": prompt}])
        return f"REMEDIATION: Implement a 'Synchronizer Token Pattern'. In Flask, use 'Flask-WTF' to automatically inject and validate CSRF tokens."

    def run_audit(self):
        print(f"🚀 Starting Siemens GuardianScan on {self.url}")
        self.check_xss_csrf()
        
        for v in self.vulnerabilities:
            print(f"\n[!] FOUND: {v['type']} (Severity: {v['severity']})")
            print(f"Details: {v['detail']}")
            remediation = self.get_ai_remediation(v)
            print(f"💡 AI Suggestion: {remediation}")

if __name__ == "__main__":
    scanner = GuardianScanner(TARGET_URL)
    scanner.run_audit()