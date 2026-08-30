from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
from pypdf import PdfWriter


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "28_retrieve_human_core_a_pdfs_prisma_v2.py"
)
SPEC = importlib.util.spec_from_file_location("retrieve_core_a_pdfs", SCRIPT)
assert SPEC and SPEC.loader
retrieval = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = retrieval
SPEC.loader.exec_module(retrieval)


class FakeResponse:
    def __init__(self, *, payload=None, body=b"", status_code=200, url="https://source.example/item"):
        self._payload = payload or {}
        self._body = body
        self.status_code = status_code
        self.url = url

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise retrieval.requests.HTTPError(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size=1024):
        del chunk_size
        yield self._body


class FakeSession:
    def __init__(self, api_responses, file_responses):
        self.api_responses = api_responses
        self.file_responses = file_responses
        self.headers = {}

    def get(self, url, **kwargs):
        del kwargs
        if url.startswith(retrieval.UNPAYWALL_ENDPOINT):
            doi = url.rsplit("/", 1)[-1]
            return self.api_responses[doi]
        return self.file_responses[url]


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(self.tempdir.name)
        self.paths = retrieval.RetrievalPaths(
            input_xlsx=root / "queue.xlsx",
            input_sheet="human_core_A_download_queue",
            status_csv=root / "status.csv",
            validation_md=root / "validation.md",
            pdf_dir=root / "pdfs",
            expected_rows=None,
        )
        self.paths.pdf_dir.mkdir(parents=True)
        rows = [
            self.row("STUDY_001", "RID001", "10.1/open", "GROUP_A"),
            self.row("STUDY_002", "RID002", "10.1/no-pdf", "GROUP_A"),
            self.row("STUDY_003", "RID003", "10.1/html", ""),
            self.row("STUDY_004", "RID004", "", ""),
            self.row("STUDY_005", "RID005", "10.1/broken", ""),
        ]
        pd.DataFrame(rows).to_excel(
            self.paths.input_xlsx, sheet_name=self.paths.input_sheet, index=False
        )

    def tearDown(self):
        self.tempdir.cleanup()

    def row(self, study_id, record_id, doi, duplicate_group):
        filename = f"{study_id}_{record_id}.pdf"
        return {
            "study_id": study_id,
            "primary_review_record_id": record_id,
            "doi": doi,
            "title_en": f"Title for {study_id}",
            "year": "2024",
            "venue": "Test Journal",
            "expected_pdf_filename": filename,
            "expected_pdf_path": str(self.paths.pdf_dir / filename),
            "near_duplicate_group_candidate_id": duplicate_group,
        }

    def make_pdf(self, path: Path, pages=1):
        writer = PdfWriter()
        for _ in range(pages):
            writer.add_blank_page(width=72, height=72)
        with path.open("wb") as handle:
            writer.write(handle)
        return path

    def pdf_bytes(self):
        path = Path(self.tempdir.name) / "temporary.pdf"
        self.make_pdf(path)
        return path.read_bytes()

    def test_input_validation_rejects_target_outside_pdf_directory(self):
        queue = pd.read_excel(self.paths.input_xlsx, dtype=str).fillna("")
        queue.loc[0, "expected_pdf_path"] = str(Path(self.tempdir.name) / "outside.pdf")
        queue.to_excel(self.paths.input_xlsx, sheet_name=self.paths.input_sheet, index=False)
        with self.assertRaises(retrieval.InputValidationError):
            retrieval.report(self.paths)

    def test_auto_oa_downloads_only_valid_open_pdf_and_reports_other_rows(self):
        pdf_data = self.pdf_bytes()
        open_url = "https://oa.example/open.pdf?token=secret"
        html_url = "https://oa.example/login.pdf"
        broken_url = "https://oa.example/broken.pdf"
        fake = FakeSession(
            {
                "10.1%2Fopen": FakeResponse(
                    payload={"best_oa_location": {"url_for_pdf": open_url}}
                ),
                "10.1%2Fno-pdf": FakeResponse(payload={"best_oa_location": {"url": "https://landing"}}),
                "10.1%2Fhtml": FakeResponse(
                    payload={"best_oa_location": {"url_for_pdf": html_url}}
                ),
                "10.1%2Fbroken": FakeResponse(
                    payload={"best_oa_location": {"url_for_pdf": broken_url}}
                ),
            },
            {
                open_url: FakeResponse(body=pdf_data, url=open_url),
                html_url: FakeResponse(body=b"<html>authentication required</html>", url=html_url),
                broken_url: FakeResponse(body=b"%PDF-1.4\ntruncated file", url=broken_url),
            },
        )
        status = retrieval.auto_oa(
            self.paths, email="reader@example.org", delay=0, session=fake
        ).set_index("study_id")
        self.assertEqual(status.at["STUDY_001", "retrieval_status"], "downloaded_oa")
        self.assertEqual(status.at["STUDY_001", "retrieval_source_url"], "https://oa.example/open.pdf")
        self.assertEqual(status.at["STUDY_002", "retrieval_status"], "pending_authenticated_download")
        self.assertEqual(status.at["STUDY_003", "retrieval_status"], "failed_validation")
        self.assertEqual(status.at["STUDY_004", "retrieval_status"], "pending_no_doi_lookup")
        self.assertEqual(status.at["STUDY_005", "retrieval_status"], "failed_validation")
        self.assertTrue((self.paths.pdf_dir / "STUDY_001_RID001.pdf").exists())

    def test_auto_oa_leaves_network_failures_for_authorised_retrieval(self):
        class FakeRequestException(Exception):
            pass

        class FailureSession:
            headers = {}

            def get(self, url, **kwargs):
                del url, kwargs
                raise FakeRequestException("temporary request failure")

        network_types = SimpleNamespace(RequestException=FakeRequestException)
        with patch.object(retrieval, "requests", network_types):
            status = retrieval.auto_oa(
                self.paths,
                email="reader@example.org",
                delay=0,
                session=FailureSession(),
            ).set_index("study_id")
        self.assertEqual(status.at["STUDY_001", "retrieval_status"], "pending_authenticated_download")
        self.assertEqual(status.at["STUDY_001", "retrieval_method"], "unpaywall_request_failed")
        self.assertIn("temporary request failure", status.at["STUDY_001", "retrieval_error"])

    def test_auto_openalex_downloads_explicit_public_pdf_url(self):
        pdf_data = self.pdf_bytes()
        public_url = "https://repository.example/fulltext.pdf?download_token=private"

        class OpenAlexSession:
            headers = {}

            def get(self, url, **kwargs):
                del kwargs
                if url.endswith("10.1/open"):
                    return FakeResponse(
                        payload={"best_oa_location": {"pdf_url": public_url}}
                    )
                if url == public_url:
                    return FakeResponse(body=pdf_data, url=public_url)
                return FakeResponse(status_code=404)

        status = retrieval.auto_openalex(
            self.paths, delay=0, session=OpenAlexSession()
        ).set_index("study_id")
        self.assertEqual(status.at["STUDY_001", "retrieval_status"], "downloaded_oa")
        self.assertEqual(status.at["STUDY_001", "retrieval_method"], "openalex_open_pdf")
        self.assertEqual(
            status.at["STUDY_001", "retrieval_source_url"],
            "https://repository.example/fulltext.pdf",
        )

    def test_fetch_open_url_archives_verified_public_pdf(self):
        pdf_data = self.pdf_bytes()
        public_url = "https://public.example/article.pdf?token=discard"

        class PublicSession:
            headers = {}

            def get(self, url, **kwargs):
                del kwargs
                self.assert_url = url
                return FakeResponse(body=pdf_data, url=url)

        status = retrieval.fetch_open_url(
            "STUDY_002", public_url, self.paths, session=PublicSession()
        ).set_index("study_id")
        self.assertEqual(status.at["STUDY_002", "retrieval_status"], "downloaded_oa")
        self.assertEqual(status.at["STUDY_002", "retrieval_method"], "verified_public_pdf_url")
        self.assertEqual(status.at["STUDY_002", "retrieval_source_url"], "https://public.example/article.pdf")

    def test_import_pdf_validates_conflicts_and_invalid_file(self):
        source = self.make_pdf(Path(self.tempdir.name) / "manual.pdf")
        status = retrieval.import_pdf(
            "STUDY_003", source, "https://publisher.example/item?session=private", self.paths
        ).set_index("study_id")
        self.assertEqual(status.at["STUDY_003", "retrieval_status"], "imported_authenticated")
        self.assertEqual(status.at["STUDY_003", "retrieval_source_url"], "https://publisher.example/item")

        differing = self.make_pdf(Path(self.tempdir.name) / "different.pdf", pages=2)
        with self.assertRaises(retrieval.FileConflictError):
            retrieval.import_pdf("STUDY_003", differing, "https://publisher.example/other", self.paths)

        invalid = Path(self.tempdir.name) / "not-pdf.pdf"
        invalid.write_text("<html>not a pdf</html>", encoding="utf-8")
        with self.assertRaises(retrieval.PdfValidationError):
            retrieval.import_pdf("STUDY_004", invalid, "https://publisher.example/login", self.paths)
        refreshed = pd.read_csv(self.paths.status_csv, dtype=str).fillna("").set_index("study_id")
        self.assertEqual(refreshed.at["STUDY_004", "retrieval_status"], "failed_validation")

    def test_confirmed_duplicate_reuses_pdf_under_target_filename(self):
        source = self.make_pdf(Path(self.tempdir.name) / "source.pdf")
        retrieval.import_pdf("STUDY_001", source, "https://publisher.example/paper", self.paths)
        with self.assertRaises(retrieval.RetrievalError):
            retrieval.reuse_duplicate("STUDY_001", "STUDY_002", False, self.paths)
        status = retrieval.reuse_duplicate(
            "STUDY_001", "STUDY_002", True, self.paths
        ).set_index("study_id")
        self.assertEqual(status.at["STUDY_002", "retrieval_status"], "reused_confirmed_duplicate")
        self.assertEqual(status.at["STUDY_002", "reuse_source_study_id"], "STUDY_001")
        self.assertEqual(status.at["STUDY_001", "pdf_sha256"], status.at["STUDY_002", "pdf_sha256"])

    def test_report_marks_a_previously_recorded_missing_pdf_as_failed(self):
        source = self.make_pdf(Path(self.tempdir.name) / "source.pdf")
        retrieval.import_pdf("STUDY_001", source, "https://publisher.example/paper", self.paths)
        (self.paths.pdf_dir / "STUDY_001_RID001.pdf").unlink()
        status = retrieval.report(self.paths).set_index("study_id")
        self.assertEqual(status.at["STUDY_001", "retrieval_status"], "failed_validation")
        self.assertIn("missing", status.at["STUDY_001", "retrieval_error"].lower())


if __name__ == "__main__":
    unittest.main()
