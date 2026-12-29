import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
import workflow as w


class TestWorkflow(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name) / "测试 任务"

    def new(self):
        w.init(self.root, False)
        (self.root / "patents.tsv").write_text("公开号\t题名\nCN119371794A\t=1+1\n", encoding="utf-8")

    def test_demo(self):
        w.init(self.root, True)
        w.report(self.root)
        b = load_workbook(self.root / "report.xlsx")
        self.assertEqual([b[k].max_row-1 for k in ("DOC","SMP工艺","FML投料","EVD结果")],
                         [86,117,608,739])

    def test_bad_key(self):
        self.new()
        with (self.root / "FML投料.tsv").open("a",encoding="utf-8") as f:
            f.write("未知\tPLA\t1\tg\t实投\t表1\n")
        with self.assertRaises(ValueError):
            w.report(self.root)

    def test_offline(self):
        self.new()
        self.assertEqual(w.collect(self.root, False, True),1)
        w.report(self.root)
        sheet = load_workbook(self.root / "report.xlsx")["DOC"]
        self.assertEqual(sheet["B2"].data_type,"s")
        self.assertEqual(sheet["D2"].value,"待核")

    def test_conflict(self):
        self.new()
        with (self.root / "patents.tsv").open("a",encoding="utf-8") as f:
            f.write("CN119371794A\t其他题名\n")
        with self.assertRaises(ValueError):
            w.publications(self.root)

    def test_cache(self):
        self.new()
        (self.root / "inbox/CN119371794A.pdf").write_bytes(b"%PDF-test")
        with patch.object(w, "inspect", return_value=(1,"sample",0)) as inspect:
            self.assertEqual(w.collect(self.root, False, True),0)
            self.assertEqual(w.collect(self.root, False, True),0)
            self.assertEqual(inspect.call_count,1)
        (self.root / "pdf/CN119371794A.pdf").write_bytes(b"%PDF-changed")
        with self.assertRaises(ValueError):
            w.report(self.root)

    def test_bad_source(self):
        with self.assertRaises(ValueError):
            w.download("http://localhost/file")
