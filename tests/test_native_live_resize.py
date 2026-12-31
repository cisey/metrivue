"""Own-window polling integration checks, with deterministic modal-state fixtures."""
import sys
import time
import unittest
from unittest.mock import patch

@unittest.skipUnless(sys.platform == 'win32', 'Windows native thread state')
class NativeLiveResizeTests(unittest.TestCase):
    def setUp(self):
        from analytics_tool.app import App
        self.app = App()
        self.addCleanup(self.destroy_test_app)
        self.app.geometry('1334x678+10+10'); self.app.update()
        self.assertFalse(self.app.connected); self.assertFalse(self.app.active_profile())
        self.app.overview_tab.example(); self.app.update()
        self.viewport = self.app.viewport
        self.tracker = self.viewport._native_tracker
        self.assertTrue(self.tracker and self.tracker.thread and self.tracker.hwnd)
        active,size=self.tracker.state();self.assertFalse(active);self.assertIsNotNone(size)
        self.modal=False
        self.original=self.tracker.state
        def state():
            _, size = self.original()
            return self.modal,size
        self.patch=patch.object(self.tracker,'state',side_effect=state);self.patch.start();self.addCleanup(self.patch.stop)

    def destroy_test_app(self):
        for job in self.app.tk.splitlist(self.app.tk.call('after','info')):
            self.app.tk.call('after','cancel',job)
        self.app.destroy()

    def pump_timer(self):
        import tkinter as tk
        ready=tk.BooleanVar(self.app,False)
        self.app.after(35,lambda:ready.set(True))
        self.app.wait_variable(ready);self.app.update()

    def start_sizing(self):
        self.modal=True
        self.assertFalse(self.viewport.detect_native_resize())
        w,h=self.app.winfo_width(),self.app.winfo_height()
        begin=time.perf_counter();self.app.geometry(f'{w-1}x{h}+10+10');self.app.update();self.pump_timer()
        return (time.perf_counter()-begin)*1000

    def finish(self):
        self.modal=False;self.pump_timer()

    def test_move_does_not_hold_or_capture(self):
        self.modal=True;self.app.geometry('+40+40');self.app.update();self.pump_timer()
        self.assertFalse(self.viewport.live_resize);self.assertIsNone(self.viewport._sizing_image)
        self.finish();self.assertFalse(self.viewport.live_resize)

    def test_sizing_snapshot_preserves_data_and_restores_final_scroll_layout(self):
        tree=self.app.overview_tab.tree;before=tree.get_children();selection=tree.selection()
        enter_ms=self.start_sizing()
        self.assertTrue(self.viewport.live_resize)
        self.assertIsNotNone(self.viewport._sizing_photo);self.assertIsNotNone(self.viewport._sizing_image)
        self.assertEqual(self.viewport.canvas.itemcget(self.viewport.item,'state'),'hidden')
        current=self.viewport._layout_size;times=[]
        for w,h in [(1200,650),(1100,600),(1000,550),(900,500),(760,450)]:
            start=time.perf_counter();self.app.geometry(f'{w}x{h}+10+10');self.app.update();times.append((time.perf_counter()-start)*1000)
            self.assertEqual(self.viewport._layout_size,current)
        self.finish();self.assertFalse(self.viewport.live_resize)
        self.assertIsNone(self.viewport._sizing_photo);self.assertIsNone(self.viewport._sizing_image)
        self.assertNotEqual(self.viewport.canvas.itemcget(self.viewport.item,'state'),'hidden')
        self.assertTrue(self.viewport.horizontal.winfo_ismapped() and self.viewport.vertical.winfo_ismapped())
        self.assertEqual(tree.get_children(),before);self.assertEqual(tree.selection(),selection)
        self.viewport.canvas.xview_moveto(1);self.viewport.canvas.yview_moveto(1);self.app.update()
        self.assertGreater(self.viewport.canvas.xview()[0],0);self.assertGreater(self.viewport.canvas.yview()[0],0)
        self.start_sizing();self.app.geometry('1500x850+10+10');self.app.update();self.finish()
        self.assertFalse(self.viewport.horizontal.winfo_ismapped() or self.viewport.vertical.winfo_ismapped())
        self.assertEqual(self.viewport.canvas.xview()[0],0);self.assertEqual(self.viewport.canvas.yview()[0],0)
        print('snapshot enter ms',round(enter_ms,2),'five frame ms',[round(t,2) for t in times],flush=True)

    def test_capture_failure_falls_back_and_clears(self):
        with patch('analytics_tool.layout.own_client_snapshot',return_value=None):
            self.start_sizing();self.assertTrue(self.viewport.live_resize)
            self.assertIsNone(self.viewport._sizing_image)
            self.assertNotEqual(self.viewport.canvas.itemcget(self.viewport.item,'state'),'hidden')
            self.app.geometry('760x450+10+10');self.app.update();self.finish()
            self.assertFalse(self.viewport.live_resize);self.assertTrue(self.viewport.horizontal.winfo_ismapped())
        self.app.state('zoomed');self.app.update();self.assertEqual(self.app.state(),'zoomed')
        self.app.state('normal');self.app.update();self.assertEqual(self.app.state(),'normal')

if __name__=='__main__':unittest.main()
