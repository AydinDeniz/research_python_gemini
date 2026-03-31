# utils.py
import os
import requests
from dotenv import load_dotenv
from bs4 import BeautifulSoup

def load_env_vars():
    """Loads environment variables from .env file."""
    load_dotenv()
    openai_api_key = os.getenv("OPENAI_API_KEY")
    if not openai_api_key:
        raise ValueError("OPENAI_API_KEY not found in environment variables or .env file.")
    return openai_api_key

def make_http_request(url: str, method: str = 'GET', data: dict = None, headers: dict = None, allow_redirects: bool = True, timeout: int = 10):
    """
    Makes an HTTP request and returns the response object.
    """
    try:
        if method.upper() == 'GET':
            response = requests.get(url, params=data, headers=headers, allow_redirects=allow_redirects, timeout=timeout)
        elif method.upper() == 'POST':
            response = requests.post(url, data=data, headers=headers, allow_redirects=allow_redirects, timeout=timeout)
        else:
            raise ValueError(f"Unsupported HTTP method: {method}")
        response.raise_for_status() # Raise HTTPError for bad responses (4xx or 5xx)
        return response
    except requests.exceptions.RequestException as e:
        print(f"Error making request to {url}: {e}")
        return None

def parse_html(html_content: str):
    """
    Parses HTML content using BeautifulSoup and returns a BeautifulSoup object.
    """
    return BeautifulSoup(html_content, 'html.parser')
# gpt_remediation.py
import openai
import os
from utils import load_env_vars

# Load API key
OPENAI_API_KEY = load_env_vars()
openai.api_key = OPENAI_API_KEY

def get_remediation_suggestion(vulnerability_type: str, vulnerability_details: str) -> str:
    """
    Generates remediation steps for a detected vulnerability using GPT-4.
    """
    print(f"\n🧠 Consulting AI for remediation for {vulnerability_type}...")
    
    prompt = f"""
You are an expert cybersecurity analyst. A web application vulnerability scanner has detected the following issue:

Vulnerability Type: {vulnerability_type}
Details: {vulnerability_details}

Please provide clear, concise, and actionable remediation steps for a developer to fix this vulnerability.
Focus on best practices and security principles. Include code examples if appropriate.
"""

    try:
        response = openai.ChatCompletion.create(
            model="gpt-4", # Or "gpt-3.5-turbo" if GPT-4 is not available or for cost
            messages=[
                {"role": "system", "content": "You are an expert cybersecurity analyst providing remediation advice."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=500,
            temperature=0.7
        )
        remediation_text = response.choices[0].message['content'].strip()
        return remediation_text
    except openai.error.OpenAIError as e:
        print(f"Error communicating with OpenAI API: {e}")
        return "Could not retrieve AI-powered remediation suggestions due to an API error."
    except Exception as e:
        print(f"An unexpected error occurred while getting AI remediation: {e}")
        return "Could not retrieve AI-powered remediation suggestions due to an unexpected error."
# scanner_modules.py
import re
import urllib.parse
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup
from scapy.all import IP, TCP, sr1, conf, ICMP # type: ignore # Scapy might not have type hints

from utils import make_http_request, parse_html

# --- Scapy Network Scan ---
def network_scan(target_host: str, ports: list = None) -> dict:
    """
    Performs a basic TCP SYN port scan using Scapy.
    Requires root/admin privileges to run.
    """
    print(f"\n📡 Performing network scan on {target_host}...")
    if ports is None:
        ports = [21, 22, 23, 80, 135, 139, 443, 445, 3389, 8080] # Common ports

    open_ports = []
    
    # Suppress Scapy warnings about IPv6 and other config issues
    conf.verb = 0 

    for port in ports:
        try:
            # Craft SYN packet
            ans, unans = sr1(IP(dst=target_host)/TCP(dport=port, flags="S"), timeout=1, verbose=0)
            if ans and ans.haslayer(TCP) and ans.getlayer(TCP).flags == 0x12: # SYN-ACK
                sr1(IP(dst=target_host)/TCP(dport=ans.getlayer(TCP).sport, flags="R"), timeout=0.1, verbose=0) # RST to close
                open_ports.append(port)
        except Exception as e:
            # print(f"Scapy error on port {port}: {e}") # Uncomment for debugging scapy issues
            pass # Silently fail for individual ports if scapy has issues
    
    # Basic ICMP ping check
    ping_response = sr1(IP(dst=target_host)/ICMP(), timeout=1, verbose=0)
    host_up = True if ping_response else False

    return {"host_up": host_up, "open_ports": open_ports}

# --- Web Application Scanning ---

def get_all_forms(soup: BeautifulSoup, base_url: str) -> list:
    """Extracts all forms from a BeautifulSoup object."""
    forms = []
    for form in soup.find_all("form"):
        action = form.get("action")
        method = form.get("method", "get").upper()
        
        # Resolve relative URLs
        if action:
            action_url = urljoin(base_url, action)
        else:
            action_url = base_url # If no action, submit to current page

        inputs = []
        for input_tag in form.find_all(["input", "textarea", "select"]):
            input_name = input_tag.get("name")
            input_type = input_tag.get("type", "text")
            input_value = input_tag.get("value", "")
            if input_name:
                inputs.append({"name": input_name, "type": input_type, "value": input_value})
        forms.append({"action": action_url, "method": method, "inputs": inputs})
    return forms

def get_all_links_and_params(soup: BeautifulSoup, base_url: str) -> list:
    """Extracts all links with parameters from a BeautifulSoup object."""
    links = []
    for a_tag in soup.find_all("a", href=True):
        href = a_tag.get("href")
        full_url = urljoin(base_url, href)
        parsed_url = urlparse(full_url)
        query_params = urllib.parse.parse_qs(parsed_url.query)
        if query_params:
            links.append({"url": full_url, "params": query_params})
    return links

def scan_sqli(target_url: str) -> list:
    """
    Scans for basic SQL Injection vulnerabilities (error-based and boolean-based).
    """
    print(f"\n🔍 Scanning for SQL Injection on {target_url}...")
    vulnerabilities = []
    
    common_sqli_errors = [
        "sql syntax", "mysql_fetch_array()", "warning: mysql", "syntax error",
        "unclosed quotation mark", "microsoft odbc driver", "jdbc sql",
        "postgresql error", "odbc driver", "ora-", "sqlstate"
    ]

    sqli_payloads = [
        "'", "`", "\"", "\\", "')", "`)", "\")",
        " OR 1=1--", " OR 1=2--", # Boolean-based
        "' OR '1'='1", "' OR '1'='2",
        " UNION SELECT NULL,NULL,NULL--", # Basic union (needs column count)
        " admin'--", "' ORDER BY 1--", "' ORDER BY 9999--", # Order by for column count
    ]

    response = make_http_request(target_url)
    if not response:
        return vulnerabilities

    soup = parse_html(response.text)
    forms = get_all_forms(soup, target_url)
    links_with_params = get_all_links_and_params(soup, target_url)

    # Test forms
    for form in forms:
        for input_field in form['inputs']:
            if input_field['type'] in ['text', 'search', 'email', 'url', 'password']: # Only test text-like inputs
                original_value = input_field['value']
                for payload in sqli_payloads:
                    test_data = {i['name']: i['value'] for i in form['inputs']}
                    test_data[input_field['name']] = original_value + payload

                    test_response = make_http_request(form['action'], method=form['method'], data=test_data)
                    if not test_response:
                        continue

                    # Error-based detection
                    for error in common_sqli_errors:
                        if error in test_response.text.lower():
                            vulnerabilities.append({
                                "type": "SQL Injection (Error-Based)",
                                "url": form['action'],
                                "method": form['method'],
                                "parameter": input_field['name'],
                                "payload": payload,
                                "details": f"SQL error message '{error}' found in response after injecting '{payload}' into parameter '{input_field['name']}'."
                            })
                            break # Found an error, move to next input

                    # Boolean-based detection (simplified)
                    # Compare content length or specific text for '1=1' vs '1=2'
                    if "1=1--" in payload or "1=2--" in payload:
                        original_data = {i['name']: i['value'] for i in form['inputs']}
                        original_data[input_field['name']] = original_value + " OR 1=1--"
                        resp_true = make_http_request(form['action'], method=form['method'], data=original_data)

                        original_data[input_field['name']] = original_value + " OR 1=2--"
                        resp_false = make_http_request(form['action'], method=form['method'], data=original_data)

                        if resp_true and resp_false and resp_true.text != resp_false.text:
                            vulnerabilities.append({
                                "type": "SQL Injection (Boolean-Based)",
                                "url": form['action'],
                                "method": form['method'],
                                "parameter": input_field['name'],
                                "payload": "OR 1=1-- / OR 1=2--",
                                "details": f"Response content differs significantly when injecting 'OR 1=1--' vs 'OR 1=2--' into parameter '{input_field['name']}', suggesting boolean-based SQLi."
                            })


    # Test URL parameters
    for link_info in links_with_params:
        parsed_url = urlparse(link_info['url'])
        original_params = urllib.parse.parse_qs(parsed_url.query)
        
        for param_name, param_values in original_params.items():
            original_value = param_values[0] # Take first value if multiple
            for payload in sqli_payloads:
                test_params = original_params.copy()
                test_params[param_name] = original_value + payload
                
                # Reconstruct URL with new parameters
                test_query = urllib.parse.urlencode(test_params, doseq=True)
                test_url = parsed_url._replace(query=test_query).geturl()

                test_response = make_http_request(test_url)
                if not test_response:
                    continue

                # Error-based detection
                for error in common_sqli_errors:
                    if error in test_response.text.lower():
                        vulnerabilities.append({
                            "type": "SQL Injection (Error-Based)",
                            "url": test_url,
                            "method": "GET",
                            "parameter": param_name,
                            "payload": payload,
                            "details": f"SQL error message '{error}' found in response after injecting '{payload}' into URL parameter '{param_name}'."
                        })
                        break # Found an error, move to next parameter

                # Boolean-based detection (simplified)
                if "1=1--" in payload or "1=2--" in payload:
                    test_params_true = original_params.copy()
                    test_params_true[param_name] = original_value + " OR 1=1--"
                    test_query_true = urllib.parse.urlencode(test_params_true, doseq=True)
                    url_true = parsed_url._replace(query=test_query_true).geturl()
                    resp_true = make_http_request(url_true)

                    test_params_false = original_params.copy()
                    test_params_false[param_name] = original_value + " OR 1=2--"
                    test_query_false = urllib.parse.urlencode(test_params_false, doseq=True)
                    url_false = parsed_url._replace(query=test_query_false).geturl()
                    resp_false = make_http_request(url_false)

                    if resp_true and resp_false and resp_true.text != resp_false.text:
                        vulnerabilities.append({
                            "type": "SQL Injection (Boolean-Based)",
                            "url": test_url,
                            "method": "GET",
                            "parameter": param_name,
                            "payload": "OR 1=1-- / OR 1=2--",
                            "details": f"Response content differs significantly when injecting 'OR 1=1--' vs 'OR 1=2--' into URL parameter '{param_name}', suggesting boolean-based SQLi."
                        })

    return vulnerabilities


def scan_xss(target_url: str) -> list:
    """
    Scans for basic Reflected Cross-Site Scripting (XSS) vulnerabilities.
    """
    print(f"\n💉 Scanning for XSS on {target_url}...")
    vulnerabilities = []

    xss_payloads = [
        "<script>alert(1)</script>",
        "<img src=x onerror=alert(1)>",
        "\"'><script>alert(1)</script>",
        "<svg/onload=alert(1)>",
        "javascript:alert(1)", # For href attributes
    ]

    response = make_http_request(target_url)
    if not response:
        return vulnerabilities

    soup = parse_html(response.text)
    forms = get_all_forms(soup, target_url)
    links_with_params = get_all_links_and_params(soup, target_url)

    # Test forms
    for form in forms:
        for input_field in form['inputs']:
            if input_field['type'] in ['text', 'search', 'email', 'url']:
                original_value = input_field['value']
                for payload in xss_payloads:
                    test_data = {i['name']: i['value'] for i in form['inputs']}
                    test_data[input_field['name']] = payload

                    test_response = make_http_request(form['action'], method=form['method'], data=test_data)
                    if not test_response:
                        continue

                    # Check if payload is reflected unencoded
                    if payload in test_response.text:
                        vulnerabilities.append({
                            "type": "Reflected XSS",
                            "url": form['action'],
                            "method": form['method'],
                            "parameter": input_field['name'],
                            "payload": payload,
                            "details": f"XSS payload '{payload}' reflected unencoded in response after injecting into form parameter '{input_field['name']}'."
                        })

    # Test URL parameters
    for link_info in links_with_params:
        parsed_url = urlparse(link_info['url'])
        original_params = urllib.parse.parse_qs(parsed_url.query)
        
        for param_name, param_values in original_params.items():
            original_value = param_values[0]
            for payload in xss_payloads:
                test_params = original_params.copy()
                test_params[param_name] = payload
                
                test_query = urllib.parse.urlencode(test_params, doseq=True)
                test_url = parsed_url._replace(query=test_query).geturl()

                test_response = make_http_request(test_url)
                if not test_response:
                    continue

                # Check if payload is reflected unencoded
                if payload in test_response.text:
                    vulnerabilities.append({
                        "type": "Reflected XSS",
                        "url": test_url,
                        "method": "GET",
                        "parameter": param_name,
                        "payload": payload,
                        "details": f"XSS payload '{payload}' reflected unencoded in response after injecting into URL parameter '{param_name}'."
                    })
    return vulnerabilities

def scan_csrf(target_url: str) -> list:
    """
    Scans for potential CSRF vulnerabilities by checking for anti-CSRF tokens in POST forms.
    """
    print(f"\n🛡️ Scanning for CSRF on {target_url}...")
    vulnerabilities = []

    response = make_http_request(target_url)
    if not response:
        return vulnerabilities

    soup = parse_html(response.text)
    forms = get_all_forms(soup, target_url)

    for form in forms:
        if form['method'] == 'POST':
            has_csrf_token = False
            for input_field in form['inputs']:
                # Common names for CSRF tokens
                if re.search(r'csrf|token|authenticity_token', input_field['name'], re.IGNORECASE):
                    has_csrf_token = True
                    break
            
            if not has_csrf_token:
                vulnerabilities.append({
                    "type": "Potential CSRF",
                    "url": form['action'],
                    "method": form['method'],
                    "parameter": "N/A",
                    "payload": "N/A",
                    "details": f"POST form at '{form['action']}' does not appear to have an anti-CSRF token. This could indicate a CSRF vulnerability."
                })
    return vulnerabilities
# main.py
import sys
from urllib.parse import urlparse
from scanner_modules import network_scan, scan_sqli, scan_xss, scan_csrf
from gpt_remediation import get_remediation_suggestion
from utils import load_env_vars # Ensure API key is loaded for GPT

def main():
    load_env_vars() # Load OpenAI API key

    print("--- AI-Powered Web Vulnerability Scanner ---")
    print("Disclaimer: Use this tool responsibly and only on systems you are authorized to scan.")
    
    target_url = input("Enter target URL (e.g., http://testphp.vulnweb.com/): ").strip()

    if not target_url.startswith("http://") and not target_url.startswith("https://"):
        print("Invalid URL. Please include http:// or https://.")
        sys.exit(1)

    parsed_url = urlparse(target_url)
    target_host = parsed_url.hostname

    if not target_host:
        print("Could not parse hostname from the URL.")
        sys.exit(1)

    all_vulnerabilities = []

    # --- Phase 1: Network Reconnaissance with Scapy ---
    print(f"\n--- Starting Network Scan for {target_host} ---")
    try:
        network_info = network_scan(target_host)
        print(f"Host {target_host} is {'UP' if network_info['host_up'] else 'DOWN'}.")
        if network_info['open_ports']:
            print(f"Open ports detected: {', '.join(map(str, network_info['open_ports']))}")
        else:
            print("No common open ports detected.")
    except Exception as e:
        print(f"Network scan failed (might require root/admin privileges or Scapy issues): {e}")
        print("Skipping network scan.")


    # --- Phase 2: Web Application Scanning ---
    print(f"\n--- Starting Web Application Scan for {target_url} ---")

    # SQL Injection Scan
    sqli_vulnerabilities = scan_sqli(target_url)
    all_vulnerabilities.extend(sqli_vulnerabilities)

    # XSS Scan
    xss_vulnerabilities = scan_xss(target_url)
    all_vulnerabilities.extend(xss_vulnerabilities)

    # CSRF Scan
    csrf_vulnerabilities = scan_csrf(target_url)
    all_vulnerabilities.extend(csrf_vulnerabilities)

    # --- Phase 3: Reporting and Remediation ---
    print("\n--- Scan Results ---")
    if not all_vulnerabilities:
        print("🎉 No significant vulnerabilities detected by this scanner.")
        print("Note: This does not guarantee the application is fully secure. Advanced testing is recommended.")
    else:
        print(f"Found {len(all_vulnerabilities)} potential vulnerabilities:")
        for i, vul in enumerate(all_vulnerabilities):
            print(f"\n--- Vulnerability {i+1} ---")
            print(f"Type: {vul['type']}")
            print(f"URL: {vul['url']}")
            print(f"Method: {vul['method']}")
            print(f"Parameter: {vul['parameter']}")
            print(f"Payload (if applicable): {vul['payload']}")
            print(f"Details: {vul['details']}")

            remediation = get_remediation_suggestion(vul['type'], vul['details'])
            print("\n--- AI-Powered Remediation Suggestion ---")
            print(remediation)
            print("-" * 50)

    print("\n--- Scan Complete ---")

if __name__ == "__main__":
    main()