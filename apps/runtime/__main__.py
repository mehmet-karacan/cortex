import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from packages.knowledge import open_package


def main():
    parser = argparse.ArgumentParser(description="Cortex bilgi paketi yerel doğrulaması")
    parser.add_argument("--project", choices=["gpu", "sky"], required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--serve", action="store_true", help="Etkin paket dizinini doğrulayıp MCP HTTP açar.")
    parser.add_argument("--port", type=int, default=8766)
    options = parser.parse_args()
    try:
        if options.serve:
            from apps.runtime.cli import serve
            serve(options.project, options.package, options.port)
            return
        manifest, database = open_package(options.package, options.project)
        with closing(database):
            print(f"Yerel paket doğrulandı ({manifest['package_id']}).")
    except (KeyError, OSError, ValueError, sqlite3.Error):
        parser.exit(1, "Bilgi paketi doğrulanamadı.\n")


if __name__ == "__main__":
    main()
