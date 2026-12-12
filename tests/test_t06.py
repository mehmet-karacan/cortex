import unittest

from packages.compiler.odi import analyze_odi, sanitize_odi


def object_xml(kind, **fields):
    elements = "".join(f'<Field name="{name}">{value}</Field>' for name, value in fields.items())
    return f'<Object class="com.sunopsis.dwg.dbobj.{kind}">{elements}</Object>'


class OdiTests(unittest.TestCase):
    def test_dataset_resolves_even_without_direct_mapping_id(self):
        xml = [
            object_xml("SnpSourceTab", ISourceTab=2, IDataSet=5, ITable=7, Password="omit-me"),
            object_xml("SnpDataSet", IDataSet=5, IPop=3),
            object_xml("SnpPop", IPop=3, PopName="Interface"),
            object_xml("SnpTable", ITable=7, TableName="Source"),
        ]
        output = analyze_odi("<SunopsisExport>" + "".join(xml) + "</SunopsisExport>")
        self.assertEqual([(item.kind, item.target) for item in output.relations], [("reads", ("odi_datastore", "SnpTable.7"))])
        self.assertNotIn("omit-me", repr(output))

    def test_package_and_scenario_step_identity(self):
        xml = [
            object_xml("SnpPackage", IPackage=8),
            object_xml("SnpStep", IPackage=8, IStep=4, Nno=2, OkNextStep=9),
            object_xml("SnpStep", IPackage=8, IStep=9, Nno=3),
            object_xml("SnpScen", ScenNo=8),
            object_xml("SnpScenStep", ScenNo=8, Nno=2, OkNextStep=3),
            object_xml("SnpScenStep", ScenNo=8, Nno=3),
        ]
        result = analyze_odi("<Root>" + "".join(xml) + "</Root>")
        self.assertEqual([item.target[1] for item in result.relations if item.kind == "routes_to"],
                         ["SnpStep.8.9", "SnpScenStep.8.3"])
        self.assertEqual(len(result.entities), 6)

    def test_ambiguous_reference_and_xml_rejected(self):
        result = analyze_odi("<!DOCTYPE a><a/>")
        self.assertEqual(result.gaps, ["ODI_PARSE_REJECTED"])
        row = object_xml("SnpTable", ITable=1)
        result = analyze_odi(f"<a>{row}{row}</a>")
        self.assertIn("ODI_DUPLICATE_IDENTITIES", result.gaps)
        self.assertFalse(result.entities)

    def test_newer_export_header_rejects_overlapping_11g_objects(self):
        row = object_xml("SnpTable", ITable=1, TableName="SharedName")
        for header in ('RepositoryVersion="05.02.02.09" OdiVersion="12.2.1"',
                       'RepositoryVersion="05.02.02.09"', 'OdiVersion="12.2.1"'):
            with self.subTest(header=header):
                xml = f'<SunopsisExport><Admin {header}/>{row}</SunopsisExport>'
                result = analyze_odi(xml)
                self.assertEqual(result.gaps, ["ODI_VERSION_UNSUPPORTED"])
                self.assertFalse(result.entities)
                with self.assertRaisesRegex(ValueError, "^ODI_VERSION_UNSUPPORTED$"):
                    sanitize_odi(xml.encode())

    def test_11g_export_header_is_accepted(self):
        row = object_xml("SnpTable", ITable=1, TableName="LegacyName")
        xml = (f'<SunopsisExport><Admin RepositoryVersion="04.03.04.02" '
               f'OdiVersion="11.1.1.9.0 - 27/04/2015"/>{row}</SunopsisExport>')
        result = analyze_odi(sanitize_odi(xml.encode()))
        self.assertEqual([entity.name for entity in result.entities], ["SnpTable.1"])
