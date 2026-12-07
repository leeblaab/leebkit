# SPDX-License-Identifier: AGPL-3.0-only
"""Dashboard Foundation 1.0 — image upload + static preview regression gate.

Exercises the upload endpoint and the exact StaticFiles lookup used by the
browser's /media preview URL. No optional HTTP client dependency is required.
Run with: python tests/test_upload_api.py
"""
import asyncio
import io
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PIL import Image
from fastapi import HTTPException, UploadFile

import app as A


def png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (3, 2), (40, 120, 180)).save(buf, format="PNG")
    return buf.getvalue()


def check(name, condition, detail=""):
    if not condition:
        raise AssertionError("%s: %s" % (name, detail))
    print("PASS %s" % name)


def upload(name, payload):
    return asyncio.run(A.upload(UploadFile(
        filename=name, file=io.BytesIO(payload)
    )))


def main():
    old_root, old_upload = A.ROOT, A.UPLOAD_DIR
    media_mount = next(r.app for r in A.app.routes
                       if getattr(r, "path", None) == "/media")
    old_directory = media_mount.directory
    old_directories = media_mount.all_directories

    with tempfile.TemporaryDirectory(prefix="leebkit-upload-test-") as tmp:
        media_dir = os.path.join(tmp, "media")
        upload_dir = os.path.join(media_dir, "uploads")
        os.makedirs(upload_dir)
        A.ROOT = tmp
        A.UPLOAD_DIR = upload_dir
        media_mount.directory = media_dir
        media_mount.all_directories = [media_dir]
        try:
            payload = png_bytes()
            data = upload("dashboard-test.png", payload)

            check("upload endpoint accepts a valid PNG", data.get("path") ==
                  "uploads/dashboard-test.png", repr(data))
            check("upload response returns matching static URL",
                  data.get("url") == "/media/uploads/dashboard-test.png", repr(data))

            # StaticFiles resolves the URL path against the mounted media root.
            resolved, stat = media_mount.lookup_path("uploads/dashboard-test.png")
            check("uploaded image is reachable through /media static mapping",
                  bool(stat) and os.path.abspath(resolved) ==
                  os.path.abspath(os.path.join(upload_dir, "dashboard-test.png")),
                  resolved)
            with open(resolved, "rb") as fh:
                check("served image bytes match the uploaded image",
                      fh.read() == payload)

            duplicate = upload("dashboard-test.png", payload)
            check("duplicate filenames are kept distinct",
                  duplicate.get("path") == "uploads/dashboard-test_1.png",
                  repr(duplicate))

            try:
                upload("not-an-image.svg", payload)
                check("unsupported extensions are rejected with 400", False,
                      "no HTTPException raised")
            except HTTPException as exc:
                check("unsupported extensions are rejected with 400",
                      exc.status_code == 400, str(exc.detail))

            try:
                upload("fake.png", b"not a real image")
                check("image bytes are verified by the server", False,
                      "no HTTPException raised")
            except HTTPException as exc:
                check("image bytes are verified by the server",
                      exc.status_code == 400, str(exc.detail))
        finally:
            A.ROOT = old_root
            A.UPLOAD_DIR = old_upload
            media_mount.directory = old_directory
            media_mount.all_directories = old_directories

    print("All image-upload integration checks passed.")


if __name__ == "__main__":
    main()
