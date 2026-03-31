import ast
import re
import os
from collections import defaultdict

class CodeReviewAssistant:
    """
    An automated code review assistant that analyzes Python code for
    best practices, efficiency, security vulnerabilities, and readability.
    """
    def __init__(self):
        # Stores findings categorized by file path
        # Example: {'file.py': [{'line': 10, 'type': 'Security', ...}, ...]}
        self.findings = defaultdict(list) 
        
        # Keywords to look for when detecting hardcoded sensitive information
        self.common_secret_keywords = {
            "password", "secret", "api_key", "token", "credential", "private_key"
        }
        
        # Mapping for issue types for clearer reporting
        self.issue_type_map = {
            "best_practice": "Best Practice",
            "efficiency": "Efficiency",
            "security": "Security",
            "readability": "Readability",
            "error": "Error"
        }

    def _add_finding(self, file_path, line_number, issue_type, description, suggestion, severity="Medium"):
        """
        Adds a new finding to the internal findings dictionary.
        
        Args:
            file_path (str): The path to the file being reviewed.
            line_number (int): The line number where the issue was found.
            issue_type (str): Category of the issue (e.g., 'security', 'efficiency').
            description (str): A brief description of the issue.
            suggestion (str): A suggestion to resolve the issue.
            severity (str): The severity level ('Low', 'Medium', 'High', 'Critical').
        """
        self.findings[file_path].append({
            "line": line_number,
            "type": self.issue_type_map.get(issue_type, issue_type),
            "description": description,
            "suggestion": suggestion,
            "severity": severity
        })

    # --- Readability Checks ---
    def _check_line_length(self, file_path, line_number, line, max_len=80):
        """
        Checks if a line exceeds the maximum allowed length (default 80 characters).
        """
        if len(line) > max_len:
            self._add_finding(
                file_path, line_number, "readability",
                f"Line exceeds {max_len} characters ({len(line)}).",
                "Consider refactoring for better readability, breaking long lines, or using explicit line continuations.",
                "Low"
            )

    # --- Best Practice Checks ---
    def _check_wildcard_imports(self, file_path, line_number, line):
        """
        Checks for 'from module import *' imports.
        """
        if re.match(r'^\s*from\s+\S+\s+import\s+\*', line):
            self._add_finding(
                file_path, line_number, "best_practice",
                "Wildcard import ('from module import *') detected.",
                "Avoid wildcard imports as they can lead to namespace pollution and make code harder to understand and debug. Import specific names instead.",
                "Medium"
            )

    def _check_docstrings(self, file_path, node):
        """
        Checks for missing docstrings in functions, async functions, and classes.
        This check operates on AST nodes.
        """
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not ast.get_docstring(node):
                self._add_finding(
                    file_path, node.lineno, "best_practice",
                    f"{node.__class__.__name__} '{node.name}' is missing a docstring.",
                    "Add a docstring to explain the purpose, arguments, and return value (for functions) or overall purpose (for classes).",
                    "Medium"
                )
    
    # --- Efficiency Checks ---
    def _check_inefficient_loop_pattern(self, file_path, node):
        """
        Checks for inefficient loop patterns like `for i in range(len(list))`.
        This check operates on AST nodes.
        """
        if isinstance(node, ast.For):
            # Check if the iterator is `range(len(something))`
            if isinstance(node.iter, ast.Call) and \
               isinstance(node.iter.func, ast.Name) and node.iter.func.id == 'range' and \
               len(node.iter.args) == 1 and \
               isinstance(node.iter.args[0], ast.Call) and \
               isinstance(node.iter.args[0].func, ast.Name) and node.iter.args[0].func.id == 'len':
                
                self._add_finding(
                    file_path, node.lineno, "efficiency",
                    "Inefficient loop: `for i in range(len(list))` detected.",
                    "Iterate directly over the collection using `for item in my_list:` or use `enumerate()` for index access: `for i, item in enumerate(my_list):`.",
                    "Low"
                )
        
    def _check_string_concat_in_loop(self, file_path, node):
        """
        Heuristic check for string concatenation using `+=` inside loops.
        This is a heuristic and may produce false positives as it doesn't
        perform full type inference.
        """
        if isinstance(node, (ast.For, ast.While)):
            for sub_node in ast.walk(node):
                if isinstance(sub_node, ast.AugAssign): # Check for `x += y`
                    if isinstance(sub_node.op, ast.Add): # Is it an addition?
                        # This flags any `+=` inside a loop as a potential string concat.
                        # More robust detection would require type analysis.
                        self._add_finding(
                            file_path, sub_node.lineno, "efficiency",
                            "Potential inefficient string concatenation (`+=`) inside a loop.",
                            "Prefer using `str.join()` for concatenating many strings in a loop, as it is generally more efficient.",
                            "Low"
                        )
                        break # Only report once per loop for this heuristic

    # --- Security Checks ---
    def _check_hardcoded_secrets(self, file_path, line_number, line):
        """
        Checks for potential hardcoded sensitive information using keywords.
        This is a basic regex-based check and can have false positives/negatives.
        """
        for keyword in self.common_secret_keywords:
            # Look for patterns like `keyword = "value"` or `keyword = 'value'`
            if re.search(r'\b' + re.escape(keyword) + r'\s*=\s*["\']', line, re.IGNORECASE):
                self._add_finding(
                    file_path, line_number, "security",
                    f"Potential hardcoded sensitive information ('{keyword}') detected.",
                    "Avoid hardcoding sensitive data directly in code. Use environment variables, configuration files, or a secure secret management system.",
                    "High"
                )
                break # Only report once per line for any keyword

    def _check_dangerous_functions(self, file_path, node):
        """
        Checks for dangerous function calls like `eval()`, `exec()`, and `pickle.load()`.
        This check operates on AST nodes.
        """
        if isinstance(node, ast.Call):
            func = node.func
            
            # Check for direct calls to eval or exec
            if isinstance(func, ast.Name):
                if func.id in ['eval', 'exec']:
                    self._add_finding(
                        file_path, node.lineno, "security",
                        f"Usage of '{func.id}()' detected.",
                        f"Avoid '{func.id}()' with untrusted input as it can lead to arbitrary code execution. Consider safer alternatives.",
                        "High"
                    )
            
            # Check for pickle.load()
            elif isinstance(func, ast.Attribute):
                if func.attr == 'load' and isinstance(func.value, ast.Name) and func.value.id == 'pickle':
                     self._add_finding(
                        file_path, node.lineno, "security",
                        "Usage of 'pickle.load()' detected.",
                        "Deserializing untrusted data with 'pickle' is insecure and can lead to arbitrary code execution. Consider safer serialization formats like JSON or custom parsers.",
                        "High"
                    )

    def _check_subprocess_shell(self, file_path, node):
        """
        Checks for `subprocess` calls with `shell=True`, which can be a security risk.
        This check operates on AST nodes.
        """
        if isinstance(node, ast.Call):
            func = node.func
            is_subprocess_call = False
            
            # Check for direct calls like `call(...)` or `run(...)` (if `subprocess` functions are imported directly)
            if isinstance(func, ast.Name) and func.id in ['call', 'check_call', 'run', 'Popen']: 
                is_subprocess_call = True
            # Check for `subprocess.call(...)` or `subprocess.run(...)`
            elif isinstance(func, ast.Attribute) and func.attr in ['call', 'check_call', 'run', 'Popen']:
                if isinstance(func.value, ast.Name) and func.value.id == 'subprocess':
                    is_subprocess_call = True
            
            if is_subprocess_call:
                for keyword in node.keywords:
                    # Check if `shell=True` is explicitly passed
                    if keyword.arg == 'shell' and isinstance(keyword.value, (ast.Constant, ast.NameConstant)) and keyword.value.value is True:
                        self._add_finding(
                            file_path, node.lineno, "security",
                            "Subprocess call with 'shell=True' detected.",
                            "Using 'shell=True' can be a security risk if the command is constructed from untrusted input. Prefer 'shell=False' and pass arguments as a list.",
                            "High"
                        )
                        break # Only one finding per call

    def review_code(self, code_content, file_path="<string>"):
        """
        Performs a code review on the given Python code content.
        
        Args:
            code_content (str): The Python code as a string.
            file_path (str): An identifier for the code, typically a file path.
        """
        self.findings[file_path] = [] # Reset findings for this file

        # --- Phase 1: Line-by-line checks (regex-based) ---
        lines = code_content.splitlines()
        for i, line in enumerate(lines):
            line_number = i + 1
            self._check_line_length(file_path, line_number, line)
            self._check_hardcoded_secrets(file_path, line_number, line)
            self._check_wildcard_imports(file_path, line_number, line)
        
        # --- Phase 2: AST-based checks ---
        try:
            tree = ast.parse(code_content)
            for node in ast.walk(tree):
                self._check_docstrings(file_path, node)
                self._check_dangerous_functions(file_path, node)
                self._check_subprocess_shell(file_path, node)
                self._check_inefficient_loop_pattern(file_path, node)
                self._check_string_concat_in_loop(file_path, node) 
        except SyntaxError as e:
            self._add_finding(
                file_path, e.lineno, "error",
                f"Syntax Error: {e.msg}",
                "Fix the syntax error in the code before it can be fully analyzed.",
                "Critical"
            )
        except Exception as e:
            self._add_finding(
                file_path, 1, "error",
                f"An unexpected error occurred during AST parsing: {e}",
                "Ensure the code is valid Python and try again.",
                "Critical"
            )

    def review_file(self, file_path):
        """
        Reads code from a file and performs a code review.
        
        Args:
            file_path (str): The path to the Python file to review.
        """
        if not os.path.exists(file_path):
            print(f"Error: File not found at '{file_path}'")
            return
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                code_content = f.read()
            self.review_code(code_content, file_path)
        except Exception as e:
            print(f"Error reading file '{file_path}': {e}")
            self._add_finding(file_path, 1, "error", f"Could not read file: {e}", "Check file permissions or path.", "Critical")

    def generate_report(self):
        """
        Generates a formatted report of all findings from the review process.
        
        Returns:
            str: A multi-line string containing the formatted code review report.
        """
        report_lines = []
        for file_path, findings_list in self.findings.items():
            report_lines.append(f"--- Code Review Report for '{file_path}' ---")
            if not findings_list:
                report_lines.append("  No issues found. Great job! 🎉")
            else:
                # Sort findings by line number and then severity for consistent output
                # Severity order: Critical > High > Medium > Low
                severity_order = {'Critical': 0, 'High': 1, 'Medium': 2, 'Low': 3}
                sorted_findings = sorted(
                    findings_list, 
                    key=lambda x: (x['line'], severity_order.get(x['severity'], 99))
                )
                
                for finding in sorted_findings:
                    report_lines.append(
                        f"[{finding['severity']}] [{finding['type']}] Line {finding['line']}: "
                        f"{finding['description']} (Suggestion: {finding['suggestion']})"
                    )
            report_lines.append("\n") # Add a newline between file reports

        return "\n".join(report_lines)

# --- Example Usage ---
if __name__ == "__main__":
    assistant = CodeReviewAssistant()

    print("🌟 Welcome to the Automated Code Review Assistant! 🌟")
    print("This tool helps identify potential issues in Python code.\n")

    # --- Example 1: Reviewing a string of code ---
    print("--- Reviewing an example code string ---")
    example_code_string = """
import os, sys
from math import * # Wildcard import - Bad Practice

class MyProcessor:
    "A simple processor class." # Class docstring
    def __init__(self, data):
        self.data = data
        self.api_key = "super_secret_key_123" # Hardcoded secret - Security Risk

    def process_data(self, items):
        # Missing docstring here - Best Practice
        result = []
        for i in range(len(items)): # Inefficient loop - Efficiency
            item = items[i]
            result.append(str(item) + " processed") # String concat in loop - Efficiency
        return result

    def execute_command(self, command):
        # Missing docstring here - Best Practice
        # Potentially dangerous subprocess call - Security Risk
        import subprocess
        subprocess.run(command, shell=True)

    def load_config(self, config_path):
        # Missing docstring here - Best Practice
        # Dangerous pickle usage - Security Risk
        import pickle
        with open(config_path, 'rb') as f:
            config = pickle.load(f)
        return config

    def calculate_value(self, expression):
        # Missing docstring here - Best Practice
        # Dangerous eval usage - Security Risk
        return eval(expression)

# This is a very long line that exceeds the typical 80-character limit for Python code, which can make it harder to read and maintain, especially on smaller screens or when comparing code side-by-side, leading to readability issues.
def main():
    # Missing docstring here - Best Practice
    processor = MyProcessor([1, 2, 3])
    processed = processor.process_data(["a", "b", "c"])
    print(processed)
    # processor.execute_command("ls -l") 
    # print(processor.calculate_value("2 + 2"))

if __name__ == "__main__":
    main()
"""
    # Simulate a file context for the string for reporting purposes
    assistant.review_code(example_code_string, file_path="example_code_string.py")
    print(assistant.generate_report())

    print("\n" + "="*80 + "\n")

    # --- Example 2: Reviewing a temporary file ---
    print("--- Reviewing a temporary file ---")
    temp_file_path = "temp_code_to_review.py"
    with open(temp_file_path, "w") as f:
        f.write("""
def greet(name):
    \"\"\"Greets the user by name.\"\"\"
    message = "Hello, " + name + "!" # String concat, but not in a loop, so less critical
    return message

def calculate_sum(numbers):
    # This function is missing a docstring
    total = 0
    for num in numbers: # Efficient loop
        total += num
    return total

def safe_command(cmd_args):
    import subprocess
    subprocess.run(cmd_args, check=True, shell=False) # Safe subprocess call

class DataHolder:
    \"\"\"A simple class to hold data.\"\"\" # Added docstring for demonstration
    pass 

# A short line.
# Another short line.
""")
    
    assistant.review_file(temp_file_path)
    print(assistant.generate_report())
    
    # Clean up temporary file
    if os.path.exists(temp_file_path):
        os.remove(temp_file_path)
        print(f"Cleaned up '{temp_file_path}'.")

    print("\n" + "="*80 + "\n")

    # --- Example 3: Reviewing code with minimal issues ---
    print("--- Reviewing code with minimal issues ---")
    clean_code_string = """
import os
import json # Specific import
from collections import deque

class MyUtility:
    \"\"\"A utility class for various operations.\"\"\"
    def __init__(self):
        self.config = {}

    def load_configuration(self, path):
        \"\"\"Loads configuration from a JSON file safely.\"\"\"
        with open(path, 'r') as f:
            self.config = json.load(f) # Safe JSON deserialization
        return self.config

    def process_items(self, items):
        \"\"\"Processes a list of items using a list comprehension (efficient).\"\"\"
        return [item.upper() for item in items if item]

    def run_safe_script(self, script_path):
        \"\"\"Executes a script using subprocess with shell=False (safe).\"\"\"
        import subprocess
        subprocess.run(['python', script_path], check=True, shell=False)

# This is a line that is well within the 80 character limit and is easy to read.
def main():
    \"\"\"Main function to demonstrate MyUtility usage.\"\"\"
    utility = MyUtility()
    # Assuming config.json exists for demonstration
    # utility.load_configuration("config.json") 
    processed_data = utility.process_items(["apple", "banana", "", "cherry"])
    print(processed_data)

if __name__ == "__main__":
    main()
"""
    assistant.review_code(clean_code_string, file_path="clean_code_example.py")
    print(assistant.generate_report())

    print("\n🎉 Automated Code Review Complete! 🎉")
    print("Remember, automated tools are a great first step, but human review is invaluable for nuanced issues.")