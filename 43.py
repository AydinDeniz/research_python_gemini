# safe_calculator.py
import math
import re
from typing import Dict, Any, Optional

class SafeCalculator:
    """
    A calculator that evaluates mathematical expressions and supports user-defined functions,
    with robust measures to prevent arbitrary code execution.
    """
    def __init__(self):
        self.user_functions: Dict[str, Dict[str, Any]] = {}

        # --- Security: Restricted Global Environment for eval() ---
        # Crucial for security: disable all built-ins by providing an empty __builtins__ dict.
        # Only explicitly allowed functions and constants are added.
        self.safe_globals = {
            '__builtins__': {},
            'abs': abs,
            'round': round,
            'min': min,
            'max': max,
            'pow': math.pow,  # Use math.pow for explicit power function
            'floor': math.floor,
            'ceil': math.ceil,
        }
        # Add other functions and constants from the math module
        for name in dir(math):
            # Exclude private/special methods and already added functions
            if not name.startswith('_') and name not in self.safe_globals:
                obj = getattr(math, name)
                # Only add callable functions and numeric constants
                if callable(obj) or isinstance(obj, (int, float)):
                    self.safe_globals[name] = obj

        # --- Security: Input Sanitization Patterns ---
        # Regex to allow only safe characters in expressions.
        # This includes digits, letters (for function/variable names), common operators,
        # parentheses, dot (for floats), comma (for function args), equals (for definitions), and space.
        self.allowed_chars_pattern = re.compile(r"^[0-9a-zA-Z\s\.\+\-\*/%=$\),_]+$")
        
        # Regex to disallow known dangerous keywords or patterns that could lead to code execution.
        # This list is extensive to cover many common attack vectors.
        self.disallowed_patterns = [
            r'\bimport\b', r'\bos\b', r'\bsys\b', r'\blambda\b', r'\bdef\b',
            r'\bclass\b', r'\bexec\b', r'\beval\b', r'\b__\b', r'\[', r'\{', r';',
            r'\band\b', r'\bor\b', r'\bnot\b', r'\bif\b', r'\bwhile\b', r'\bfor\b',
            r'\bprint\b', r'\bopen\b', r'\bfile\b', r'\binput\b', r'\bsubprocess\b',
            r'\bgetattr\b', r'\bsetattr\b', r'\bdelattr\b', r'\bhasattr\b',
            r'\bcompile\b', r'\bexecfile\b', r'\bmemoryview\b', r'\bproperty\b',
            r'\btype\b', r'\bobject\b', r'\bdict\b', r'\blist\b', r'\btuple\b',
            r'\bset\b', r'\bstr\b', r'\bint\b', r'\bfloat\b', r'\bbool\b',
            r'\bbytes\b', r'\bbytearray\b', r'\bcomplex\b', r'\bdir\b', r'\bhelp\b',
            r'\bmap\b', r'\bfilter\b', r'\bzip\b', r'\benumerate\b', r'\biter\b',
            r'\bnext\b', r'\breversed\b', r'\bsorted\b', r'\bany\b', r'\ball\b',
            r'\bcallable\b', r'\bdivmod\b', r'\bformat\b', r'\bfrozenset\b',
            r'\bglobals\b', r'\blocals\b', r'\bhash\b', r'\bid\b', r'\bisinstance\b',
            r'\bisubclass\b', r'\blen\b', r'\bnext\b', r'\brange\b', r'\brepr\b',
            r'\bslice\b', r'\bsuper\b', r'\bvars\b', r'\bzip\b', r'\bexit\b', r'\bquit\b',
            r'\bsystem\b', r'\bget\b', r'\bset\b', r'\bdel\b', r'\bstaticmethod\b',
            r'\bclassmethod\b', r'\bproperty\b', r'\bsuper\b',
        ]
        self.disallowed_regex = re.compile('|'.join(self.disallowed_patterns))


    def _is_safe_expression(self, expression: str) -> bool:
        """
        Performs a strict check to ensure the expression only contains allowed characters
        and does not contain any disallowed keywords or patterns.
        """
        # 1. Check for general allowed characters
        if not self.allowed_chars_pattern.match(expression):
            # print(f"DEBUG: Character pattern mismatch for: '{expression}'") # For debugging security
            return False

        # 2. Check for disallowed keywords/patterns
        if self.disallowed_regex.search(expression):
            # print(f"DEBUG: Disallowed pattern found in: '{expression}'") # For debugging security
            return False
            
        # 3. Basic check for balanced parentheses (prevents some syntax errors and potential malformed input)
        if expression.count('(') != expression.count(')'):
            # print(f"DEBUG: Unbalanced parentheses in: '{expression}'") # For debugging security
            return False

        return True

    def _evaluate_expression(self, expression: str, local_vars: Optional[Dict[str, Any]] = None) -> Any:
        """
        Safely evaluates a mathematical expression using a restricted environment.
        Raises ValueError for any security or evaluation issues.
        """
        if not self._is_safe_expression(expression):
            raise ValueError("Unsafe character or operation detected in the expression.")

        try:
            # Combine safe_globals with local_vars (for function arguments).
            # local_vars will override safe_globals if there's a name collision, which is acceptable for arguments.
            evaluation_globals = {**self.safe_globals, **(local_vars or {})}
            
            # Use eval with a very restricted environment.
            # The empty dict for __builtins__ is critical to prevent access to Python's built-in functions.
            result = eval(expression, evaluation_globals, {})
            return result
        except SyntaxError:
            raise ValueError("Invalid mathematical expression syntax.")
        except NameError as e:
            raise ValueError(f"Undefined variable or function: {e}. Check available math functions or defined user functions.")
        except TypeError as e:
            raise ValueError(f"Type error in expression: {e}. Ensure correct arguments for functions.")
        except ZeroDivisionError:
            raise ValueError("Division by zero is not allowed.")
        except Exception as e:
            raise ValueError(f"An unexpected error occurred during evaluation: {e}")

    def define_function(self, definition_str: str) -> str:
        """
        Parses a function definition string like 'f(x,y) = x**2 + y' and stores it.
        Performs validation on function name, arguments, and expression safety.
        """
        match = re.match(r'^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\(([^)]*)$\s*=\s*(.+)$', definition_str)
        if not match:
            raise ValueError("Invalid function definition format. Use: 'f(x,y) = expression'")

        func_name, args_str, expr_str = match.groups()
        args = [arg.strip() for arg in args_str.split(',') if arg.strip()]

        # Validate function name and argument names
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', func_name):
            raise ValueError(f"Invalid function name: '{func_name}'. Must be a valid Python identifier.")
        for arg in args:
            if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', arg):
                raise ValueError(f"Invalid argument name: '{arg}'. Must be a valid Python identifier.")

        # Ensure the function's expression itself is safe
        if not self._is_safe_expression(expr_str):
            raise ValueError("Unsafe character or operation detected in the function expression.")
        
        # Prevent redefining built-in math functions or constants
        if func_name in self.safe_globals:
            raise ValueError(f"Cannot redefine built-in function or constant: '{func_name}'.")

        self.user_functions[func_name] = {
            'args': args,
            'expr': expr_str
        }
        return f"Function {func_name}({', '.join(args)}) defined as {expr_str}"

    def evaluate(self, input_str: str) -> Any:
        """
        Main evaluation method. Determines if the input is a function definition,
        a function call, or a direct expression, and processes it accordingly.
        """
        input_str = input_str.strip()
        if not input_str:
            return "No input provided."

        # 1. Check for function definition (e.g., f(x) = x**2)
        if '=' in input_str and '(' in input_str and ')' in input_str:
            try:
                return self.define_function(input_str)
            except ValueError as e:
                return f"Error defining function: {e}"
        
        # 2. Check for function call (e.g., f(10) or sin(pi/2))
        func_call_match = re.match(r'^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*$([^)]*)$\s*$', input_str)
        if func_call_match:
            func_name, call_args_str = func_call_match.groups()
            call_args = [arg.strip() for arg in call_args_str.split(',') if arg.strip()]

            if func_name in self.user_functions:
                func_data = self.user_functions[func_name]
                defined_args = func_data['args']
                func_expr = func_data['expr']

                if len(call_args) != len(defined_args):
                    raise ValueError(f"Function '{func_name}' expects {len(defined_args)} arguments, but {len(call_args)} were given.")
                
                # Evaluate each argument provided in the call (e.g., f(2+3) -> evaluate 2+3 first)
                local_vars = {}
                for i, arg_name in enumerate(defined_args):
                    try:
                        arg_value = self._evaluate_expression(call_args[i])
                        local_vars[arg_name] = arg_value
                    except ValueError as e:
                        raise ValueError(f"Error evaluating argument '{call_args[i]}' for function '{func_name}': {e}")

                # Evaluate the user-defined function's expression with the calculated arguments
                return self._evaluate_expression(func_expr, local_vars)
            else:
                # If it's not a user-defined function, it might be a math function call (e.g., sin(pi/2)).
                # These are handled by the direct expression evaluation below, as 'sin' is in safe_globals.
                pass

        # 3. Direct expression evaluation (e.g., 2 + 3 * 4)
        try:
            return self._evaluate_expression(input_str)
        except ValueError as e:
            return f"Error evaluating expression: {e}"
        except Exception as e: # Catch any other unexpected errors during evaluation
            return f"An unexpected error occurred: {e}"

def main():
    """
    Main function to run the interactive command-line calculator.
    """
    calculator = SafeCalculator()
    print("Welcome to the Safe Calculator!")
    print("Type 'help' for commands, 'exit' to quit.")
    print("Example: f(x) = x**2 + 3*x - 5")
    print("Example: f(10)")
    print("Example: 2 * pi + sin(0.5)")

    while True:
        try:
            user_input = input("> ").strip()
            if user_input.lower() == 'exit':
                print("Exiting calculator. Goodbye!")
                break
            elif user_input.lower() == 'help':
                print("\n--- Calculator Commands ---")
                print("  Enter a mathematical expression (e.g., 2 + 3 * 4)")
                print("  Define a function (e.g., f(x,y) = x**2 + y**2)")
                print("  Call a function (e.g., f(3, 4))")
                print("  Available math functions: sin, cos, tan, asin, acos, atan, sqrt, log, log10, exp, pi, e, abs, round, min, max, pow, floor, ceil")
                print("  'exit' to quit")
                print("---------------------------\n")
                continue

            result = calculator.evaluate(user_input)
            # Only print if evaluate returns a result (not an error message it already printed)
            if result is not None:
                print(result)
        except Exception as e:
            # Catch any top-level exceptions not handled within the calculator logic
            print(f"Unhandled error in main loop: {e}")

if __name__ == "__main__":
    main()