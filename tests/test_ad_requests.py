"""Local request totals and the offline Tk entry point."""
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
import runpy
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from analytics_tool.app import App
from analytics_tool import ad_requests as model

SECRET = "PRIVATE_TEST_45792"
CSV = model.HEADER + "\n" + "\n".join(",".join(r) for r in model.SAMPLE)


def inputs(requests="100", matched="80"):
    return (model.SAMPLE[0], (*model.SAMPLE[1][:2], requests, matched))


class RequestTests(unittest.TestCase):
    def test_confirmed_only(self):
        for value in (None, 1, "yes", False):
            with self.assertRaisesRegex(model.Invalid, "scope"):
                model.compare(model.SAMPLE, value)

    def test_sample_volume_up_match_rate_down(self):
        self.assertEqual(model.compare(model.SAMPLE, True),
                         ((1000, 1200, 200), (800, 900, 100), (Fraction(4,5), Fraction(3,4), Fraction(-1,20))))

    def test_total_weight_not_daily_mean(self):
        # 1/1 and 0/99 average to 50% unweighted. The combined rate is 1%.
        rate = model.compare(inputs("100", "1"), True)[2]
        self.assertEqual(rate[1], Fraction(1,100))
        self.assertEqual(model.display(rate[2], True, True), "-79.00 pp")

    def test_zero_requests(self):
        rows = model.compare(inputs("0", "0"), True)
        self.assertEqual(rows[0], (1000, 0, -1000))
        self.assertEqual(rows[1], (800, 0, -800))
        self.assertEqual(rows[2][1:], (None, None))

    def test_measured_zero_rate(self):
        rate = model.compare(inputs("100", "0"), True)[2]
        self.assertEqual(model.display(rate[1], True), "0.00%")
        self.assertEqual(model.display(rate[2], True, True), "-80.00 pp")

    def test_missing_matched(self):
        rows = model.compare(inputs("100", " "), True)
        self.assertEqual(rows[0][2], -900)
        self.assertEqual(rows[1][1:], (None, None))
        self.assertIsNone(rows[2][2])

    def test_missing_requests(self):
        rows = model.compare(inputs("", "25"), True)
        self.assertEqual(rows[1][2], -775)
        self.assertIsNone(rows[0][2])
        self.assertEqual(model.display(rows[2][1], True), "—")

    def test_missing_both(self):
        self.assertTrue(all(r[1:] == (None, None) for r in model.compare(inputs("", ""), True)))

    def test_matched_limit(self):
        for value in ("0", "1"):
            with self.assertRaisesRegex(model.Invalid, "matched"):
                model.compare(inputs(value, "2"), True)
        self.assertEqual(model.compare(inputs("2","2"), True)[2][1], 1)

    def test_invalid_counts(self):
        for bad in ("-1", "1,000", "2.5", "1e5", "100%", "+1", "١", "=1", "1"*16, None, True, 1.0):
            for pair in (inputs(bad,"0"), inputs("10",bad)):
                with self.assertRaisesRegex(model.Invalid, "count"):
                    model.compare(pair, True)

    def test_no_rounding_before_delta(self):
        rows = (("2025-01-01","2025-01-01","3","1"), ("2025-01-02","2025-01-02","3","2"))
        self.assertEqual(model.display(model.compare(rows, True)[2][2], True, True), "+33.33 pp")
        self.assertEqual(model.display(Fraction(1,100000), True), "<0.01%")
        self.assertEqual(model.display(Fraction(-1,100000), True, True), ">-0.01 pp")

    def test_invalid_dates(self):
        for bad in ("20250108","2025-02-29","2024-13-01","",None):
            with self.assertRaisesRegex(model.Invalid,"dates"):
                model.validate((model.SAMPLE[0],(bad,"2025-01-14","10","3")))

    def test_invalid_order_duration_and_overlap(self):
        for start, end in (("2025-01-07","2025-01-13"), ("2025-01-08","2025-01-15"),
                           ("2025-01-14","2025-01-08"), ("2024-12-01","2024-12-07")):
            with self.assertRaises(model.Invalid):
                model.validate((model.SAMPLE[0], (start, end, "5","4")))

    def test_leap_and_gap(self):
        a,b = model.validate((("2024-02-28","2024-02-29","5","1"),("2024-03-05","2024-03-06","1","1")))
        self.assertEqual(a.end-a.start, b.end-b.start)

    def test_recent(self):
        today = datetime.now(timezone.utc).date().isoformat()
        with self.assertRaisesRegex(model.Invalid,"recent"):
            model.validate((("2024-02-28","2024-02-28","5","1"),(today,today,"1","1")))

    def read(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/(SECRET+".csv")
            path.write_bytes(data)
            try:
                return model.read_template(path)
            finally:
                self.assertEqual(data, path.read_bytes())

    def test_bom_and_crlf(self):
        self.assertEqual(self.read(CSV.replace("\n","\r\n").encode("utf-8-sig")), model.SAMPLE)

    def test_wrong_header(self):
        for header in ("", "date,clicks", model.HEADER.lower(), model.HEADER.replace(",", ";"),
                       model.HEADER.replace("MATCHED_AD_REQUESTS","AD_REQUESTS")):
            with self.assertRaisesRegex(model.Invalid, "header"):
                self.read(CSV.replace(model.HEADER, header).encode())

    def test_extra_missing_and_duplicate(self):
        for data in (CSV+"\n1,2,3,4", CSV.rsplit("\n",1)[0], CSV.rsplit(",",1)[0],
                     CSV.replace("2025-01-08","2025-01-01").replace("2025-01-14","2025-01-07")):
            with self.assertRaises(model.Invalid):
                self.read(data.encode())

    def test_csv_blank_vs_zero(self):
        pair = self.read(CSV.replace("1200,900","0,").encode())
        self.assertEqual(model.compare(pair, True)[0][1], 0)
        self.assertIsNone(model.compare(pair, True)[1][1])

    def test_bad_encoding_malformed_oversize(self):
        for data in (b"\xff", b'"unfinished', b"0"*(model.LIMIT+1)):
            with self.assertRaisesRegex(model.Invalid, "file"):
                self.read(data)

    def test_no_echo(self):
        with self.assertNoLogs(), self.assertRaises(model.Invalid) as error:
            self.read(CSV.replace("900",SECRET).encode())
        self.assertEqual(str(error.exception), "count")


class RequestWindowTests(unittest.TestCase):
    def test_metrivue_pyw_ad_requests(self):
        errors = []
        mainloop = App.mainloop

        def run(root):
            root.report_callback_exception = lambda _, exc, tb: errors.append(exc)

            def drive():
                try:
                    self.exercise(root)
                except Exception as exc:
                    errors.append(exc)
                finally:
                    root.quit()
                    for timer in root.tk.call("after", "info"):
                        root.tk.call("after", "cancel", timer)
                    root.destroy()

            root.after(50, drive)
            mainloop(root)

        with tempfile.TemporaryDirectory() as tmp, \
                patch.multiple("analytics_tool.app", BASE=Path(tmp), TOKEN=Path(tmp)/"no-token", OUT=Path(tmp)), \
                patch("analytics_tool.tracking_ui.OUT", Path(tmp)), \
                patch.object(sys, "argv", ["metrivue.pyw"]), patch.object(App, "mainloop", run), \
                patch("analytics_tool.app.load_config", return_value={}), \
                patch("analytics_tool.diagnostics.start_log"), patch("analytics_tool.app.GoogleClient") as client, \
                patch("socket.getaddrinfo") as network:
            try:
                with self.assertRaises(SystemExit) as rc:
                    runpy.run_path(str(Path(__file__).resolve().parents[1]/"metrivue.pyw"), run_name="__main__")
            except tk.TclError as exc:
                if "display" in str(exc).lower():
                    self.skipTest(str(exc))
                raise
            if errors:
                raise errors[0]
            self.assertEqual(rc.exception.code, 0)
            self.assertEqual(client.return_value.mock_calls, [])
            network.assert_not_called()

    def exercise(self, root):
        tab = root.publisher_tab
        root.open_section(tab)
        root.update()
        before = (tab.data, dict(root.tables), dict(root.last_info))
        with patch("analytics_tool.publisher_ui.collect") as collect, patch("analytics_tool.ai_brief.build") as ai, \
                patch("analytics_tool.app.diagnostic_event") as log, tempfile.TemporaryDirectory() as tmp:
            tab.request_button.invoke()
            root.update()
            win = tab.request_window
            win.buttons[2].invoke()
            self.assertEqual(win.tree.set("2","change"), "-5.00 pp")
            self.assertTrue(win.entries[0].instate(["readonly"]))
            for size, popup in (("840x650","550x450"),("1334x678","740x530")):
                root.geometry(size+"+0+0")
                win.geometry(popup+"+0+0")
                for lang in ("tr","en"):
                    for theme in ("light","dark"):
                        root.ui_preferences.update(language=lang, theme=theme)
                        root.apply_appearance()
                        root.update()
                        self.assertIn("TEMSİLİ" if lang=="tr" else "SAMPLE", win.status.cget("text"))
                        self.assertGreater(win.tree.winfo_height(), 55)
                        self.assertEqual(len(win.tree.get_children()), 3)
                        for button in win.buttons:
                            self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
            win.buttons[3].invoke()
            self.assertFalse(win.tree.get_children())
            self.assertFalse(win.confirmed.get())
            path = Path(tmp)/(SECRET+".csv")
            with patch("analytics_tool.ad_requests_ui.filedialog.askopenfilename", return_value=str(path)):
                path.write_bytes(SECRET.encode())
                win.buttons[1].invoke()
                self.assertEqual(win.message, "header")
                self.assertNotIn(SECRET, win.status.cget("text"))
                path.write_bytes(CSV.encode())
                win.buttons[1].invoke()
                self.assertEqual(win.source,"csv")
                self.assertFalse(win.confirmed.get())
                win.buttons[0].invoke()
                self.assertFalse(win.tree.get_children())
                win.check.invoke()
                win.buttons[0].invoke()
                self.assertEqual(win.tree.set("2","change"), "-5.00 pp")
                self.assertEqual(path.read_bytes(),CSV.encode())
            win.entries[7].delete(0,"end")
            self.assertEqual(win.source,"manual")
            self.assertFalse(win.confirmed.get())
            self.assertFalse(win.tree.get_children())
            win.entries[7].insert(0,"0")
            win.check.invoke()
            win.buttons[0].invoke()
            self.assertEqual(win.tree.set("2","current"),"0.00%")
            win.check.invoke()
            self.assertFalse(win.tree.get_children())
            self.assertEqual(before, (tab.data, root.tables, root.last_info))
            collect.assert_not_called()
            ai.assert_not_called()
            self.assertNotIn(SECRET, str(log.mock_calls))
            tab.reset()
            self.assertIsNone(tab.request_window)
            self.assertFalse(win.winfo_exists())
            self.assertTrue(all(not var.get() for var in win.fields))
