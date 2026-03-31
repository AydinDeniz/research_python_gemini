import markdown
import bleach
from bleach.linkifier import LinkifyFilter

def render_secure_markdown(text: str) -> str:
    """
    Converts Markdown to HTML and sanitizes it to prevent XSS.
    Removes scripts, iframes, and malicious protocols.
    """
    
    # 1. Convert Markdown to HTML
    # We use 'fenced_code' and 'tables' for Siemens-style technical docs
    raw_html = markdown.markdown(text, extensions=['fenced_code', 'tables'])

    # 2. Define the Whitelist (The "Safe Zone")
    allowed_tags = [
        'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 
        'p', 'br', 'strong', 'em', 'u', 'blockquote',
        'ul', 'ol', 'li', 
        'code', 'pre', 
        'a', 'img', 'table', 'thead', 'tbody', 'tr', 'th', 'td'
    ]

    allowed_attrs = {
        'a': ['href', 'title', 'target'],
        'img': ['src', 'alt', 'title', 'width', 'height'],
        'pre': ['class'],
        'code': ['class'],
    }

    allowed_protocols = ['http', 'https', 'mailto']

    # 3. Sanitize the HTML
    clean_html = bleach.clean(
        raw_html,
        tags=allowed_tags,
        attributes=allowed_attrs,
        protocols=allowed_protocols,
        strip=True # This removes disallowed tags entirely rather than escaping them
    )

    return clean_html

# --- Testing the Implementation ---

malicious_input = """
# Siemens Project Update

This is a **safe** bold text.

<script>alert('Your session has expired. Please re-login at fake-siemens.com');</script>

[Click here for free vouchers](javascript:alert('XSS'))

<iframe src="http://malicious-site.com"></iframe>

| Task | Status |
| --- | --- |
| Security Audit | Pending |
"""

if __name__ == "__main__":
    secure_output = render_secure_markdown(malicious_input)
    print("--- Sanitized Output ---")
    print(secure_output)