from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import qualified_editorial as checks


def encoded(value):
    return json.dumps(value).encode("utf-8")


def fixture_directory(test):
    temporary = TemporaryDirectory()
    test.addCleanup(temporary.cleanup)
    return Path(temporary.name)


def render_fixture(pages, *, hide_second=False):
    """Create two small PDFs with the same extracted words and different ink."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 2 /Kids [4 0 R 6 0 R] >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for index, lines in enumerate(pages):
        content = f"BT /F1 19 Tf 36 265 Td 24 TL {3 if hide_second and index else 0} Tr\n"
        content += "\n".join(f"({line}) Tj T*" for line in lines) + "\nET\n"
        stream = content.encode("ascii")
        contents_id = len(objects) + 2
        objects.extend((
            (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 320 320] "
             f"/Resources << /Font << /F1 3 0 R >> >> /Contents {contents_id} 0 R >>").encode("ascii"),
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream",
        ))
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii") + body + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii"))
    return bytes(pdf)


class ResearchClaimsTest(unittest.TestCase):
    profile = "research-claims"

    def setUp(self):
        self.root = fixture_directory(self)
        sources = {}
        for name, status, exit_code in (("initial-check", "FAIL", 2), ("corrected-check", "PASS", 0)):
            path = f"{name}.json"
            raw = json.dumps({"status": status, "exit_code": exit_code}) + "\n"
            (self.root / path).write_bytes(raw.encode("utf-8"))
            sources[name] = {"path": path, "sha256": sha256(raw.encode("utf-8")).hexdigest(), "raw_json": raw}
        required = {
            "initial-inventory-check-outcome": {"source": "initial-check", "pointer": "/status"},
            "corrected-inventory-check-outcome": {"source": "corrected-check", "pointer": "/status"},
            "corrected-inventory-check-exit-code": {"source": "corrected-check", "pointer": "/exit_code"},
        }
        self.source = encoded({"schema_version": 1, "sources": sources, "required": required})
        claims = {}
        for (name, citation), value in zip(required.items(), ("FAIL", "PASS", 0)):
            claims[name] = {**citation, "value": value}
        self.good = encoded({"schema_version": 1, "claims": claims})

    def test_original_receipts_match_embedded_bytes_and_corrected_claims_pass(self):
        for receipt in json.loads(self.source)["sources"].values():
            original = (self.root / receipt["path"]).read_bytes()
            self.assertEqual(original, receipt["raw_json"].encode("utf-8"))
            self.assertEqual(sha256(original).hexdigest(), receipt["sha256"])
        result = checks.validate(self.profile, self.source, self.good)
        self.assertEqual(result["source_count"], 2)
        self.assertEqual(len(result["claim_ids"]), 3)

    def test_right_citation_with_wrong_outcome_fails(self):
        bad = json.loads(self.good)
        bad["claims"]["initial-inventory-check-outcome"]["value"] = "PASS"
        with self.assertRaisesRegex(ValueError, "differs from cited source for initial-inventory-check-outcome"):
            checks.validate(self.profile, self.source, encoded(bad))

    def test_correct_value_cannot_use_other_source_or_omit_a_claim(self):
        candidate = json.loads(self.good)
        candidate["claims"]["corrected-inventory-check-outcome"]["source"] = "initial-check"
        with self.assertRaisesRegex(ValueError, "citation differs"):
            checks.validate(self.profile, self.source, encoded(candidate))
        candidate["claims"].pop("initial-inventory-check-outcome")
        with self.assertRaisesRegex(ValueError, "invalid fields for candidate claims"):
            checks.validate(self.profile, self.source, encoded(candidate))

    def test_boolean_cannot_pass_for_integer_exit_status(self):
        candidate = json.loads(self.good)
        candidate["claims"]["corrected-inventory-check-exit-code"]["value"] = False
        with self.assertRaisesRegex(ValueError, "differs from cited source for corrected-inventory-check-exit-code"):
            checks.validate(self.profile, self.source, encoded(candidate))

    def test_tampered_receipt_and_duplicate_json_keys_fail(self):
        source = json.loads(self.source)
        source["sources"]["initial-check"]["raw_json"] += " "
        with self.assertRaisesRegex(ValueError, "source record digest differs"):
            checks.validate(self.profile, encoded(source), self.good)
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            checks.validate(self.profile, self.source, b'{"claims": {}, "claims": {}}')


class RenderedPdfTest(unittest.TestCase):
    profile = "document-pdf"

    def setUp(self):
        self.root = fixture_directory(self)
        pages = [
            ["Local inventory", "Frozen source", "Read each member", "Check every digest"],
            ["Scope and evidence", "Review current bytes", "Compare the counts", "Record the result"],
        ]
        requirements = {"pages": pages}
        provenance = encoded(requirements)
        (self.root / "requirements.json").write_bytes(provenance)
        self.source = encoded({
            "schema_version": 1,
            "provenance": {"path": "requirements.json", "sha256": sha256(provenance).hexdigest()},
            "pages": [{"required_text": lines, "min_dark_pixels": 200} for lines in pages],
        })
        self.good = render_fixture(pages)
        self.bad = render_fixture(pages, hide_second=True)
        (self.root / "good.pdf").write_bytes(self.good)
        (self.root / "bad.pdf").write_bytes(self.bad)

    def poppler(self):
        try:
            return checks._find_poppler()
        except ValueError as error:
            self.skipTest(str(error))

    def test_pdf_provenance_and_rendered_page_requirements(self):
        requirements = json.loads(self.source)
        provenance = requirements["provenance"]
        original = (self.root / provenance["path"]).read_bytes()
        self.assertEqual(sha256(original).hexdigest(), provenance["sha256"])
        self.poppler()
        result = checks.validate(self.profile, self.source, self.good)
        self.assertEqual([page["text_anchors"] for page in result["pages"]], [4, 4])
        for observed, required in zip(result["pages"], requirements["pages"]):
            self.assertGreaterEqual(observed["dark_pixels"], required["min_dark_pixels"])
            self.assertLessEqual(max(observed["width"], observed["height"]), checks.RASTER_SIDE)

    def test_blank_second_page_passes_text_extraction_but_fails_render_check(self):
        pdftotext = self.poppler()["pdftotext"]
        extracted = []
        for filename in ("bad.pdf", "good.pdf"):
            extracted.append(subprocess.check_output(
                [str(pdftotext), "-f", "2", "-l", "2", "-layout", str(self.root / filename), "-"], timeout=5
            ))
        self.assertEqual(extracted[0], extracted[1])
        self.assertIn(b"Scope and evidence", extracted[0])
        with self.assertRaisesRegex(ValueError, "page 2 renders blank"):
            checks.validate(self.profile, self.source, self.bad)

    def test_pdf_validation_stops_if_toolchain_missing(self):
        with patch.object(checks, "POPPLER_DIRECTORIES", ()):
            with self.assertRaisesRegex(ValueError, "requires pdfinfo, pdftotext and pdftoppm"):
                checks.validate(self.profile, self.source, self.good)

    def test_wrong_page_count_and_wrong_page_content_fail(self):
        self.poppler()
        requirements = json.loads(self.source)
        requirements["pages"].reverse()
        with self.assertRaisesRegex(ValueError, "page 1 is missing required text"):
            checks.validate(self.profile, encoded(requirements), self.good)
        requirements["pages"].pop()
        with self.assertRaisesRegex(ValueError, r"page count differs from required count \(1\)"):
            checks.validate(self.profile, encoded(requirements), self.good)


if __name__ == "__main__":
    unittest.main()
