from contextlib import contextmanager
from pathlib import PurePosixPath
from tempfile import TemporaryFile

from py7zr import SevenZipFile
from py7zr.exceptions import AbsolutePathError, ArchiveError, PasswordRequired
from py7zr.io import Py7zIO, WriterFactory

from packages.compiler.ingest import relative_path


class MemberWriter(Py7zIO, WriterFactory):
    def __init__(self, stream, limit):
        self.stream = stream
        self.limit = limit
        self.bytes_written = 0
        self.created = False

    def create(self, filename):
        if self.created:
            raise ValueError("ODI_XML_REQUIRED")
        self.created = True
        return self

    def write(self, data):
        self.bytes_written += len(data)
        if self.bytes_written > self.limit:
            raise ValueError("ODI_RESOURCE_LIMIT")
        return self.stream.write(data)

    def read(self, size=-1):
        return self.stream.read(size)

    def seek(self, offset, whence=0):
        return self.stream.seek(offset, whence)

    def flush(self):
        self.stream.flush()

    def size(self):
        return self.bytes_written


@contextmanager
def open_odi_member(stream, limit):
    with TemporaryFile() as output:
        try:
            with SevenZipFile(stream, max_extract_size=limit) as archive:
                entries = archive.list()
                if len(entries) > 1000 or archive.needs_password():
                    raise ValueError("ARCHIVE_MEMBER_REJECTED")
                files, seen = [], set()
                for entry in entries:
                    name = relative_path(entry.filename.removesuffix("/") if entry.is_directory else entry.filename)
                    if name.casefold() in seen or not (entry.is_file or entry.is_directory) or entry.is_symlink:
                        raise ValueError("ARCHIVE_MEMBER_REJECTED")
                    seen.add(name.casefold())
                    if entry.is_file:
                        if PurePosixPath(name).suffix.lower() != ".xml" or not 0 < entry.uncompressed <= limit:
                            raise ValueError("ARCHIVE_MEMBER_REJECTED")
                        files.append(entry)
                if len(files) != 1:
                    raise ValueError("ODI_XML_REQUIRED")
                member = files[0]
                writer = MemberWriter(output, member.uncompressed)
                archive.extract(targets=[member.filename], factory=writer)
                if writer.size() != member.uncompressed:
                    raise ValueError("ARCHIVE_MEMBER_REJECTED")
        except (AbsolutePathError, ArchiveError, PasswordRequired, EOFError) as error:
            raise ValueError("ARCHIVE_REJECTED") from error
        output.seek(0)
        yield output, member.filename
