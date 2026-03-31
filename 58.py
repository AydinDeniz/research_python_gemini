from flask import Flask, request, g, abort
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
import uuid

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://user:pass@localhost/siemens_db'
db = SQLAlchemy(app)

class Tenant(db.Model):
    __tablename__ = 'tenants'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True)
    schema_name = db.Column(db.String(50), unique=True) # e.g., 'tenant_siemens_mobility'
    api_key = db.Column(db.String(50), default=lambda: str(uuid.uuid4()))

def set_tenant_schema(schema_name):
    """Sets the PostgreSQL search path to the tenant's private schema."""
    db.session.execute(text(f"SET search_path TO {schema_name}, public"))

@app.before_request
def identify_tenant():
    # Identify tenant via subdomain or header (e.g., X-Tenant-ID)
    tenant_id = request.headers.get('X-Tenant-ID')
    if not tenant_id and request.endpoint != 'register_tenant':
        abort(403, "Missing Tenant Identifier")
    
    tenant = Tenant.query.filter_by(name=tenant_id).first()
    if tenant:
        g.tenant = tenant
        set_tenant_schema(tenant.schema_name)
class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True)
    email = db.Column(db.String(120))
    role = db.Column(db.String(20), default='member') # 'admin' or 'member'

class ActivityLog(db.Model):
    __tablename__ = 'activity_logs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    action = db.Column(db.String(255))
    timestamp = db.Column(db.DateTime, default=db.func.now())

class TenantApiKey(db.Model):
    __tablename__ = 'api_keys'
    id = db.Column(db.Integer, primary_key=True)
    key_name = db.Column(db.String(50))
    secret_value = db.Column(db.String(100))
@app.route('/admin/members')
def manage_members():
    """Paginated list of members for the current tenant."""
    page = request.args.get('page', 1, type=int)
    per_page = 10
    
    # This query automatically respects the 'search_path' set in before_request
    members_pagination = User.query.paginate(page=page, per_page=per_page)
    
    return {
        "tenant": g.tenant.name,
        "members": [
            {"id": u.id, "username": u.username, "role": u.role} 
            for u in members_pagination.items
        ],
        "total_pages": members_pagination.pages,
        "current_page": members_pagination.page
    }

@app.route('/admin/logs')
def view_logs():
    """Activity logs for the specific organization."""
    logs = ActivityLog.query.order_by(ActivityLog.timestamp.desc()).limit(50).all()
    return {
        "logs": [{"user": l.user_id, "action": l.action, "time": l.timestamp} for l in logs]
    }