# -*- coding: utf-8 -*-
"""
InPage se Unicode/Word Converter - Desktop Shell
--------------------------------------------------
This wraps the already-tested inpage_converter.html tool (same conversion
engine used in the browser version) inside a native desktop window using
pywebview, and adds one desktop-only feature: pick a folder (recursively
pulling in every .inp file from it and all of its subfolders), then the
folder dialog reopens automatically so you can keep adding more folders
one after another until you press Cancel.

Build into a single .exe with PyInstaller (see README.md in this folder).
"""
import base64
import os
import sys
import webview


def resource_path(relative_path):
    """Works both when run as a plain script and when bundled by PyInstaller."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


class Api:
    def __init__(self):
        self.window = None

    def pick_folder_and_convert(self):
        """Windows' classic folder-browser dialog (which pywebview uses here)
        has no native multi-select at all - only one folder per dialog call,
        no matter what options are passed. To still let the user gather many
        folders in one session, this re-opens the dialog in a loop: pick a
        folder, it's scanned and sent to the page immediately, then the
        dialog reopens automatically. Selecting Cancel ends the loop.
        Each folder is walked recursively, so a single pick that contains
        many subfolders (the common case) already grabs everything under it
        in one go.

        NOTE: pywebview already invokes every exposed js_api method
        (including this one) on its own worker thread, off the GUI thread -
        that's what lets a native dialog stay open without freezing the
        window. Wrapping this in an extra manually-spawned thread caused a
        thread/dialog conflict that showed up as the app hanging, so this
        just runs directly."""
        if self.window is None:
            return
        total_folders = 0
        total_files = 0
        while True:
            result = self.window.create_file_dialog(webview.FOLDER_DIALOG)
            if not result:
                break  # user cancelled - stop asking
            root_folder = result[0] if isinstance(result, (list, tuple)) else result

            entries = []
            for dirpath, _dirnames, filenames in os.walk(root_folder):
                for fname in filenames:
                    if fname.lower().endswith(".inp"):
                        full_path = os.path.join(dirpath, fname)
                        rel_path = os.path.relpath(full_path, os.path.dirname(root_folder))
                        try:
                            with open(full_path, "rb") as f:
                                data = f.read()
                        except OSError:
                            continue
                        entries.append({
                            "name": rel_path.replace("\\", "/"),
                            "dataBase64": base64.b64encode(data).decode("ascii"),
                        })

            total_folders += 1
            total_files += len(entries)

            if entries:
                batch_size = 200
                for i in range(0, len(entries), batch_size):
                    batch = entries[i:i + batch_size]
                    self.window.evaluate_js(
                        "window.receiveFilesFromPython(%s)" % _to_js_array(batch)
                    )

            msg = (str(total_folders) + ' فولڈریں منتخب کی جا چکیں (کل ' + str(total_files)
                   + ' .inp فائلیں ملیں)۔ اگلی فولڈر منتخب کریں، یا Cancel دبا کر ختم کریں...')
            self.window.evaluate_js(
                "statusEl.className='status'; statusEl.textContent=%s;" % _to_js_string(msg)
            )

        if total_folders > 0:
            done_msg = (str(total_folders) + ' فولڈریں مکمل ہو گئیں، کل ' + str(total_files) + ' .inp فائلیں پروسیس ہوئیں۔')
            self.window.evaluate_js(
                "statusEl.className='status'; statusEl.textContent=%s;" % _to_js_string(done_msg)
            )

    def save_files_bulk(self, files):
        """For a merged download that split into many parts (large
        collections easily produce dozens of parts), popping up a separate
        native Save-As dialog for every single one is what made the window
        look stuck/'Not Responding' - each dialog blocks until the user
        answers it, dozens of times in a row. This asks ONCE for a
        destination folder and writes every part straight into it."""
        if self.window is None:
            return
        result = self.window.create_file_dialog(webview.FOLDER_DIALOG)
        if not result:
            return  # user cancelled
        folder = result[0] if isinstance(result, (list, tuple)) else result
        saved = 0
        for entry in files:
            try:
                data = base64.b64decode(entry["dataBase64"])
                fname = os.path.basename(entry["name"])  # never trust a path from JS
                with open(os.path.join(folder, fname), "wb") as f:
                    f.write(data)
                saved += 1
            except Exception:
                continue
        msg = str(saved) + ' فائلیں محفوظ ہو گئیں: ' + folder
        self.window.evaluate_js(
            "statusEl.className='status'; statusEl.textContent=%s;" % _to_js_string(msg)
        )

    def save_file(self, filename, data_base64):
        """The desktop window's embedded browser control doesn't support the
        normal Blob-URL + <a download> trick a real browser uses - clicks on
        the download buttons just silently did nothing. This is the fix:
        the page hands the finished file over as base64, and this opens a
        native 'Save As' dialog and writes the bytes to disk directly with
        Python, bypassing the browser download mechanism entirely."""
        if self.window is None:
            return
        result = self.window.create_file_dialog(
            webview.SAVE_DIALOG, save_filename=filename
        )
        if not result:
            return  # user cancelled
        path = result if isinstance(result, str) else result[0]
        try:
            data = base64.b64decode(data_base64)
            with open(path, "wb") as f:
                f.write(data)
            self.window.evaluate_js(
                "statusEl.className='status'; statusEl.textContent=%s;"
                % _to_js_string('فائل محفوظ ہو گئی: ' + os.path.basename(path))
            )
        except Exception as e:
            self.window.evaluate_js(
                "statusEl.className='status err'; statusEl.textContent=%s;"
                % _to_js_string('فائل محفوظ نہیں ہو سکی: ' + str(e))
            )


def _to_js_array(entries):
    import json
    return json.dumps(entries)


def _to_js_string(s):
    import json
    return json.dumps(s)


def main():
    api = Api()
    window = webview.create_window(
        "InPage سے یونیکوڈ / ورڈ کنورٹر",
        resource_path("inpage_converter.html"),
        js_api=api,
        width=1000,
        height=800,
        min_size=(700, 500),
    )
    api.window = window
    webview.start()


if __name__ == "__main__":
    main()
