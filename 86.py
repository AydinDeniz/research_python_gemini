import docker
import argparse
import sys

class DockerManager:
    def __init__(self):
        try:
            # Connect to the local Docker daemon
            self.client = docker.from_env()
        except Exception as e:
            print(f"❌ Error: Could not connect to Docker. Is it running?\n{e}")
            sys.exit(1)

    def list_containers(self, show_all=False):
        """Lists containers with their ID, Name, and Status."""
        containers = self.client.containers.list(all=show_all)
        print(f"{'ID':<12} | {'NAME':<25} | {'STATUS':<15}")
        print("-" * 60)
        for c in containers:
            print(f"{c.short_id:<12} | {c.name:<25} | {c.status:<15}")

    def start_container(self, name_or_id):
        """Starts a specific container."""
        try:
            container = self.client.containers.get(name_or_id)
            container.start()
            print(f"🚀 Started: {container.name}")
        except docker.errors.NotFound:
            print(f"❓ Error: Container '{name_or_id}' not found.")

    def stop_container(self, name_or_id):
        """Stops a specific container."""
        try:
            container = self.client.containers.get(name_or_id)
            container.stop()
            print(f"🛑 Stopped: {container.name}")
        except docker.errors.NotFound:
            print(f"❓ Error: Container '{name_or_id}' not found.")

    def remove_container(self, name_or_id, force=False):
        """Removes a specific container."""
        try:
            container = self.client.containers.get(name_or_id)
            container.remove(force=force)
            print(f"🗑️  Removed: {container.name}")
        except docker.errors.NotFound:
            print(f"❓ Error: Container '{name_or_id}' not found.")
        except Exception as e:
            print(f"⚠️  Error: Could not remove container. Is it still running? (Use --force)")

def main():
    manager = DockerManager()
    
    parser = argparse.ArgumentParser(description="Siemens Python Docker Manager")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # List command
    list_parser = subparsers.add_parser("ls", help="List containers")
    list_parser.add_argument("-a", "--all", action="store_true", help="Show all containers (default is running only)")

    # Start command
    start_parser = subparsers.add_parser("start", help="Start a container")
    start_parser.add_argument("id", help="Container ID or Name")

    # Stop command
    stop_parser = subparsers.add_parser("stop", help="Stop a container")
    stop_parser.add_argument("id", help="Container ID or Name")

    # Remove command
    rm_parser = subparsers.add_parser("rm", help="Remove a container")
    rm_parser.add_argument("id", help="Container ID or Name")
    rm_parser.add_argument("-f", "--force", action="store_true", help="Force removal")

    args = parser.parse_args()

    if args.command == "ls":
        manager.list_containers(show_all=args.all)
    elif args.command == "start":
        manager.start_container(args.id)
    elif args.command == "stop":
        manager.stop_container(args.id)
    elif args.command == "rm":
        manager.remove_container(args.id, force=args.force)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()