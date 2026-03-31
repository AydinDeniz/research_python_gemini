import sqlite3
from functools import wraps

class RBACManager:
    def __init__(self, db_path="access_control.db"):
        self.db_path = db_path
        self._init_db()

    def _execute(self, query, params=(), fetch=False):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            if fetch:
                return cursor.fetchall()
            conn.commit()

    def _init_db(self):
        """Initialize the RBAC tables."""
        # Roles table
        self._execute("CREATE TABLE IF NOT EXISTS roles (id INTEGER PRIMARY KEY, name TEXT UNIQUE)")
        # Permissions table
        self._execute("CREATE TABLE IF NOT EXISTS permissions (id INTEGER PRIMARY KEY, name TEXT UNIQUE)")
        # Role-Permission Mapping (Many-to-Many)
        self._execute("""
            CREATE TABLE IF NOT EXISTS role_permissions (
                role_id INTEGER, 
                perm_id INTEGER,
                FOREIGN KEY(role_id) REFERENCES roles(id),
                FOREIGN KEY(perm_id) REFERENCES permissions(id)
            )
        """)
        # User-Role Mapping (Many-to-Many)
        self._execute("""
            CREATE TABLE IF NOT EXISTS user_roles (
                username TEXT, 
                role_id INTEGER,
                FOREIGN KEY(role_id) REFERENCES roles(id)
            )
        """)
def add_role(self, name):
        self._execute("INSERT OR IGNORE INTO roles (name) VALUES (?)", (name,))

    def add_permission(self, name):
        self._execute("INSERT OR IGNORE INTO permissions (name) VALUES (?)", (name,))

    def assign_perm_to_role(self, role_name, perm_name):
        self._execute("""
            INSERT INTO role_permissions (role_id, perm_id)
            SELECT r.id, p.id FROM roles r, permissions p
            WHERE r.name = ? AND p.name = ?
        """, (role_name, perm_name))

    def assign_role_to_user(self, username, role_name):
        self._execute("""
            INSERT INTO user_roles (username, role_id)
            SELECT ?, id FROM roles WHERE name = ?
        """, (username, role_name))

    def check_permission(self, username, permission_name):
        """The core security check."""
        query = """
            SELECT 1 FROM user_roles ur
            JOIN role_permissions rp ON ur.role_id = rp.role_id
            JOIN permissions p ON rp.perm_id = p.id
            WHERE ur.username = ? AND p.name = ?
        """
        result = self._execute(query, (username, permission_name), fetch=True)
        return len(result) > 0
# Global manager instance
rbac = RBACManager()

def require_permission(perm_name):
    """Decorator to enforce permissions on functions."""
    def decorator(func):
        @wraps(func)
        def wrapper(username, *args, **kwargs):
            if rbac.check_permission(username, perm_name):
                return func(username, *args, **kwargs)
            else:
                print(f"🚫 Access Denied: User '{username}' lacks '{perm_name}' permission.")
                raise PermissionError(f"Required permission: {perm_name}")
        return wrapper
    return decorator
# --- Setup Data ---
rbac.add_role("admin")
rbac.add_role("editor")
rbac.add_role("viewer")

rbac.add_permission("reboot_plc")
rbac.add_permission("edit_config")
rbac.add_permission("view_telemetry")

# Assign permissions to roles
rbac.assign_perm_to_role("admin", "reboot_plc")
rbac.assign_perm_to_role("editor", "edit_config")
rbac.assign_perm_to_role("viewer", "view_telemetry")

# Assign roles to Siemens employees
rbac.assign_role_to_user("m_mueller", "admin")
rbac.assign_role_to_user("j_doe", "viewer")

# --- Protected Functions ---
@require_permission("reboot_plc")
def reboot_controller(username, controller_id):
    print(f"⚙️ Controller {controller_id} is rebooting (Authorized by {username}).")

@require_permission("view_telemetry")
def get_dashboard(username):
    print(f"📊 Displaying telemetry data for {username}.")

# --- Execution ---
if __name__ == "__main__":
    # This will succeed
    reboot_controller("m_mueller", "S7-1500-A1")
    get_dashboard("j_doe")

    # This will raise PermissionError
    try:
        reboot_controller("j_doe", "S7-1500-A1")
    except PermissionError as e:
        print(f"Caught expected error: {e}")