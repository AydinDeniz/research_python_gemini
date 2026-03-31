import markdown
from weasyprint import HTML, CSS
from pygments.formatters import HtmlFormatter

def convert_md_to_pdf(input_md_path, output_pdf_path):
    with open(input_md_path, 'r', encoding='utf-8') as f:
        md_content = f.read()

    # Ensure [TOC] is present for Table of Contents generation
    if "[TOC]" not in md_content:
        md_content = "[TOC]\n\n" + md_content

    # Convert Markdown to HTML with extensions
    extensions = [
        'extra',
        'codehilite',
        'toc',
        'tables',
        'fenced_code'
    ]
    
    html_body = markdown.markdown(md_content, extensions=extensions)
    
    # Generate Pygments syntax highlighting CSS
    formatter = HtmlFormatter(style='friendly')
    syntax_css = formatter.get_style_defs('.codehilite')

    # Basic Document Styling
    base_css = """
    @page {
        size: A4;
        margin: 2cm;
        @bottom-right {
            content: counter(page);
        }
    }
    body {
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
        line-height: 1.6;
        color: #333;
    }
    h1, h2, h3 { color: #005a8c; }
    pre { 
        background-color: #f4f4f4; 
        padding: 10px; 
        border-radius: 5px; 
        overflow: hidden;
    }
    code { font-family: 'Consolas', 'Monaco', monospace; }
    table {
        border-collapse: collapse;
        width: 100%;
        margin-bottom: 1em;
    }
    th, td {
        border: 1px solid #ddd;
        padding: 8px;
        text-align: left;
    }
    th { background-color: #f2f2f2; }
    .toc {
        background: #f9f9f9;
        padding: 20px;
        border: 1px solid #ddd;
        margin-bottom: 20px;
    }
    .toc ul { list-style-type: none; }
    a { color: #0078d4; text-decoration: none; }
    """

    full_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <style>
            {base_css}
            {syntax_css}
        </style>
    </head>
    <body>
        {html_body}
    </body>
    </html>
    """

    # Generate PDF
    HTML(string=full_html).write_pdf(output_pdf_path)

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage: python script.py input.md output.pdf")
    else:
        convert_md_to_pdf(sys.argv[1], sys.argv[2])