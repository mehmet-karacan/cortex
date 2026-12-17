import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from packages.knowledge import open_package
from packages.knowledge.standalone import validate_file


def main():
    parser = argparse.ArgumentParser(description="Cortex bilgi paketi yerel doğrulaması")
    parser.add_argument("--project", required=True)
    parser.add_argument("--package", type=Path, help="SQLite dosyası. Varsayılan, çalışma dizininde <proje>.sqlite.")
    parser.add_argument("--serve", action="store_true", help="Güncel SQLite dosyasını izleyerek MCP HTTP açar.")
    parser.add_argument("--port", type=int, default=8766)
    options = parser.parse_args()
    try:
        from packages.knowledge.standalone import PROJECT
        if not PROJECT.fullmatch(options.project):
            raise ValueError("RUNTIME_CONFIG_INVALID")
        package = options.package or Path(f"{options.project}.sqlite")
        if options.serve:
            from apps.runtime.cli import serve
            serve(options.project, package, options.port)
            return
        if package.is_dir():
            manifest, database = open_package(package, options.project)
            with closing(database):
                pass
        else:
            manifest = validate_file(package, options.project)
        print(f"Yerel paket doğrulandı ({manifest['package_id']}).")
    except (KeyError, OSError, ValueError, sqlite3.Error):
        parser.exit(1, "Bilgi paketi doğrulanamadı.\n")


if __name__ == "__main__":
    main()
