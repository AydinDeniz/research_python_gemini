from fastapi import APIRouter
from sqlalchemy.orm import Session

class BasePlugin:
    def __init__(self, name: str):
        self.name = name
        self.router = APIRouter(prefix=f"/plugins/{name}", tags=[name])
        self.enabled = True

    def setup(self, db: Session, storage_path: str):
        """Initialize DB tables or folders needed by the plugin."""
        pass

    def register_routes(self):
        """Define routes here."""
        pass

    def get_cli_commands(self):
        """Return a list of functions to be used as CLI commands."""
        return []
        
import importlib.util
import sys
import os
import shutil
import zipfile
from pathlib import Path

class PluginManager:
    def __init__(self, plugin_dir: str, app):
        self.plugin_dir = Path(plugin_dir)
        self.app = app
        self.registry = {} # {plugin_name: plugin_instance}
        self.plugin_dir.mkdir(exist_ok=True)

    def load_plugin(self, name: str):
        module_path = self.plugin_dir / name / "__init__.py"
        if not module_path.exists():
            module_path = self.plugin_dir / f"{name}.py"

        spec = importlib.util.spec_from_file_location(name, module_path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)

        # Assume the module has a 'Plugin' class
        instance = module.Plugin(name)
        instance.register_routes()
        
        # Inject routes into FastAPI
        self.app.include_router(instance.router)
        self.registry[name] = instance
        return instance

    def upload_plugin(self, file_path: str):
        # Logic to extract ZIPs or move .py files into self.plugin_dir
        if file_path.endswith(".zip"):
            with zipfile.ZipFile(file_path, 'r') as zip_ref:
                zip_ref.extractall(self.plugin_dir)
        return True
from fastapi import FastAPI, UploadFile, File, Depends
from manager import PluginManager
import shutil

app = FastAPI(title="Siemens Modular OS")
manager = PluginManager(plugin_dir="./plugins", app=app)

@app.get("/admin/plugins")
async def list_plugins():
    return {name: {"enabled": p.enabled} for name, p in manager.registry.items()}

@app.post("/admin/plugins/upload")
async def upload_plugin(file: UploadFile = File(...)):
    save_path = f"./temp_{file.filename}"
    with open(save_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # In a real app, you'd parse the name from the file
    plugin_name = file.filename.split(".")[0]
    manager.upload_plugin(save_path)
    manager.load_plugin(plugin_name)
    
    return {"status": f"Plugin {plugin_name} loaded and active!"}

@app.post("/admin/plugins/{name}/reload")
async def reload_plugin(name: str):
    # Dynamic reloading requires removing from sys.modules and re-importing
    if name in manager.registry:
        manager.load_plugin(name)
        return {"status": f"Plugin {name} reloaded."}
    return {"error": "Plugin not found"}, 404
from base import BasePlugin

class Plugin(BasePlugin):
    def register_routes(self):
        @self.router.get("/greet")
        async def greet():
            return {"message": "Hello from the dynamic plugin!"}

    def get_cli_commands(self):
        def sync_data():
            print("Syncing industrial data...")
        return [sync_data]