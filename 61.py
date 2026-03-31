import sqlite3
import inspect

class Field:
    def __init__(self, column_type):
        self.column_type = column_type
        self.name = None  # Set by metaclass

class CharField(Field):
    def __init__(self, max_length=255):
        super().__init__(f"VARCHAR({max_length})")

class IntegerField(Field):
    def __init__(self):
        super().__init__("INTEGER")

class ModelMetaclass(type):
    def __new__(cls, name, bases, attrs):
        if name == "Model":
            return super().__new__(cls, name, bases, attrs)
        
        # Extract fields defined in the class
        fields = {}
        for key, value in attrs.items():
            if isinstance(value, Field):
                value.name = key
                fields[key] = value
        
        attrs['_fields'] = fields
        attrs['_table_name'] = name.lower()
        return super().__new__(cls, name, bases, attrs)
class Manager:
    def __init__(self, model_class):
        self.model_class = model_class
        self.db_path = "siemens_assets.db"

    def _execute(self, sql, params=()):
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(sql, params)
            return cursor.fetchall()

    def all(self):
        table = self.model_class._table_name
        rows = self._execute(f"SELECT * FROM {table}")
        return [self.model_class(**dict(row)) for row in rows]

    def filter(self, **kwargs):
        table = self.model_class._table_name
        where_clause = " AND ".join([f"{k} = ?" for k in kwargs.keys()])
        params = tuple(kwargs.values())
        rows = self._execute(f"SELECT * FROM {table} WHERE {where_clause}", params)
        return [self.model_class(**dict(row)) for row in rows]

class Model(metaclass=ModelMetaclass):
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)

    @classmethod
    @property
    def objects(cls):
        return Manager(cls)

    @classmethod
    def migrate(cls):
        """Simple 'Migration' to create the table."""
        table = cls._table_name
        cols = [f"id INTEGER PRIMARY KEY AUTOINCREMENT"]
        for name, field in cls._fields.items():
            cols.append(f"{name} {field.column_type}")
        
        sql = f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(cols)})"
        with sqlite3.connect("siemens_assets.db") as conn:
            conn.execute(sql)
        print(f"✅ Table '{table}' is ready.")

    def save(self):
        table = self._table_name
        fields = self._fields.keys()
        values = [getattr(self, f) for f in fields]
        placeholders = ", ".join(["?" for _ in fields])
        column_names = ", ".join(fields)
        
        sql = f"INSERT INTO {table} ({column_names}) VALUES ({placeholders})"
        with sqlite3.connect("siemens_assets.db") as conn:
            conn.execute(sql, tuple(values))
        print(f"💾 Saved {self.__class__.__name__} to database.")
# Define a Siemens Asset model
class Asset(Model):
    name = CharField(max_length=100)
    serial_number = CharField(max_length=50)
    department_code = IntegerField()

# --- Execution ---
if __name__ == "__main__":
    # 1. Create the table (Migration)
    Asset.migrate()

    # 2. Create and Save an instance
    new_asset = Asset(name="SITRANS FM100", serial_number="SN-99281", department_code=402)
    new_asset.save()

    # 3. Query the database
    all_assets = Asset.objects.all()
    print(f"Found {len(all_assets)} assets in total.")

    # 4. Filtered query
    specific_assets = Asset.objects.filter(department_code=402)
    for a in specific_assets:
        print(f"Found: {a.name} ({a.serial_number})")