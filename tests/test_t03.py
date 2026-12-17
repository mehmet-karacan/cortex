import io
import stat
import unittest
import zipfile

from packages.compiler.ingest import Limits, import_archive, import_file, inspect, inventory_hash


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

    def test_runtime_credential_references_preserve_source_text(self):
        examples = (
            ("Login.java", "class Login { String password; void set(String password) { this.password = password; } }"),
            ("Login.java", "class Login { void run(String input) { Encoder encoder = new Encoder(); "
                           "String password = encoder.encode(input); } }"),
            ("login.ts", "const password=process.env.LOGIN_PASSWORD;"),
            ("login.ts", "// çeviri\nconst password = process.env.LOGIN_PASSWORD;"),
            ("login.ts", "function update(state: State, event: Event) { state.token = event.payload; }"),
            ("login.tsx", "import { useSelector } from 'app';\n"
                          "const token = useSelector((state: State) => state.auth.value);"),
            ("login.ts", "import { getToken as read } from 'next-auth/jwt'; "
                         "async function load(req: Request) { const token = await read({req}); }"),
            ("login.ts", "import { getCsrfToken } from 'next-auth/react'; "
                         "async function load() { const token = await getCsrfToken(); }"),
            ("login.ts", "export function view(token: string | undefined) { return {token: token}; }"),
            ("Login.java", "import jakarta.servlet.http.HttpServletRequest; class Login { void load(HttpServletRequest r) { "
                           "String token = r.getHeader(Headers.AUTH); if (token == null) return; } }"),
        )
        for name, source in examples:
            with self.subTest(name=name, source=source):
                result = inspect(name, source.encode(), Limits(), kind="git")
                self.assertEqual((result.status, result.text), ("ACCEPTED", source))

    def test_runtime_reference_does_not_admit_credential_values(self):
        examples = (
            ("login.ts", "const password=process.env.LOGIN_PASSWORD;const token='synthetic-value';"),
            ("login.ts", "const password=process.env.LOGIN_PASSWORD;const apiKey=123456;"),
            ("login.ts", "const password=process.env.LOGIN_PASSWORD;const token\u00a0=\u00a0'synthetic-value';"),
            ("login.ts", "const password=process.env.LOGIN_PASSWORD;const token=`synthetic-value`;"),
            ("login.ts", "const password=process.env.LOGIN_PASSWORD;const connection='jdbc:oracle:mock';"),
            ("login.ts", "const password=process.env.LOGIN_PASSWORD;const url='https://user:sample@example.test';"),
            ("login.ts", "const password=process.env.LOGIN_PASSWORD;const key='-----BEGIN PRIVATE KEY-----';"),
            ("login.ts", "const alias='synthetic-value';const token=alias;"),
            ("login.ts", "const process={env:{LOGIN_PASSWORD:'synthetic-value'}};const password=process.env.LOGIN_PASSWORD;"),
            ("login.ts", "process.env.LOGIN_PASSWORD='synthetic-value';const password=process.env.LOGIN_PASSWORD;"),
            ("login.ts", "function read(input={payload:'synthetic-value'}) { const token=input.payload; }"),
            ("login.ts", "function read(){return {payload:'synthetic-value'}} const token=read().payload;"),
            ("login.ts", "import { getToken } from 'next-auth/jwt'; async function read(req: Request) { "
                         "const token = await getToken({req, secret:'synthetic-value'}); }"),
            ("login.ts", "function getToken() { return 'synthetic-value'; } const token = getToken();"),
            ("login.ts", "import { getCsrfToken } from 'next-auth/react'; "
                         "function read(getCsrfToken = () => 'synthetic-value') { const token = getCsrfToken(); }"),
            ("login.ts", "interface Login { token: 'synthetic-value'; }"),
            ("login.ts", "const token=process.env.TOKEN; const invalid = ;"),
            ("login.tsx", "function Login() { const token = 'synthetic-value'; return <p>A & test</p>; }"),
            ("login.ts", "// password=synthetic-value\nconst password = process.env.LOGIN_PASSWORD;"),
            ("Login.java", 'class Login { void run(String input) { input = "synthetic-value"; '
                           'Encoder encoder = new Encoder(); String password = encoder.encode(input); } }'),
            ("app.txt", "const token=process.env.TOKEN;"),
            (".env", "const token=process.env.TOKEN;"),
        )
        for name, source in examples:
            with self.subTest(name=name, source=source):
                result = inspect(name, source.encode(), Limits(), kind="git")
                self.assertEqual((result.status, result.text), ("SECRET_EXCLUDED", None))
