import io
import stat
import unittest
import zipfile

from packages.compiler.ingest import Limits, import_archive, import_file, inventory_hash


def pack(*members):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, contents in members:
            archive.writestr(name, contents)
    return stream


class IngestionTests(unittest.TestCase):
    def test_rejects_traversal_collisions_and_links(self):
        link = zipfile.ZipInfo("link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for members in (
            (("../private.sql", "x"),), (("C:/private.sql", "x"),),
            (("A.sql", "x"), ("a.sql", "x")), (("a", "x"), ("a/b.sql", "x")),
            ((link, "payload"),), (("aux.sql", "x"),),
        ):
            with self.subTest(members=members), self.assertRaises(ValueError):
                import_archive(pack(*members))
        with self.assertRaises(ValueError):
            import_archive(io.BytesIO(pack(("a/b.sql", "x")).getvalue().replace(b"a/b.sql", b"a\\b.sql")))

    def test_rejects_zip_and_xml_limits(self):
        with self.assertRaisesRegex(ValueError, "RESOURCE_LIMIT"):
            import_archive(pack(("query.sql", "x" * 8192)), Limits(file=100))
        with self.assertRaisesRegex(ValueError, "XML_RESOURCE_LIMIT"):
            import_file(io.BytesIO(b"<a><b><c/></b></a>"), "odi.xml", Limits(xml_depth=2))
        with self.assertRaisesRegex(ValueError, "XML_REJECTED"):
            import_file(io.BytesIO(b"<!DOCTYPE a><a/>"), "odi.xml")

    def test_safe_snapshot_preserves_code_as_data(self):
        files = import_archive(pack(
            (".env", "SYNTHETIC_TOKEN=omit"),
            ("secrets.json", "omit"),
            ("dist/index.js", "throw 5"),
            ("tables.sql", "CREATE TABLE only_data (id NUMBER);"),
            ("odi.xml", "<Root><Field name='Password'>omit</Field><Field name='NAME'>keep</Field></Root>"),
        ))
        self.assertEqual([file.path for file in files if file.text is not None], ["odi.xml", "tables.sql"])
        self.assertNotIn("omit", files[2].text)
        self.assertIn("keep", files[2].text)
        self.assertEqual(inventory_hash(files), inventory_hash(reversed(files)))
