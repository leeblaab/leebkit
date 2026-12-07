# SPDX-License-Identifier: AGPL-3.0-only
"""Dashboard Foundation 1.0 — image upload integration regression gate.

Exercises the same multipart upload + /media static-file path used by the
browser editor. Run with: python tests/test_upload_api.py
"""
import io
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PIL import Image
from starlette.testclient import TestClient

import app as A


def png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (3, 2), (40, 120, 180)).save(buf, format="PNG")
    return buf.getvalue()


def check(name, condition, detail=""):
    if not condition:
        raise AssertionError("%s: %s" % (name, detail))
    print("PASS %s" % name)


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
            client = TestClient(A.app)
            headers = {"host": "127.0.0.1:8735"}
            payload = png_bytes()

            first = client.post(
                "/api/upload",
                files={"file": ("dashboard-test.png", payload, "image/png")},
                headers=headers,
            )
            check("upload endpoint accepts a valid PNG", first.status_code == 200,
                  first.text[:200])
            data = first.json()
            check("upload response uses media-relative path",
                  data.get("path") == "uploads/dashboard-test.png", repr(data))
            check("upload response returns matching static URL",
                  data.get("url") == "/media/uploads/dashboard-test.png", repr(data))
            check("uploaded file exists on disk",
                  os.path.isfile(os.path.join(upload_dir, "dashboard-test.png")))

            preview = client.get(data["url"], headers=headers)
            check("uploaded image is immediately served by /media",
                  preview.status_code == 200 and preview.content == payload,
                  "status=%d bytes=%d" % (preview.status_code, len(preview.content)))

            duplicate = client.post(
                "/api/upload",
                files={"file": ("dashboard-test.png", payload, "image/png")},
                headers=headers,
            )
            check("duplicate filenames are kept distinct",
                  duplicate.status_code == 200 and
                  duplicate.json().get("path") == "uploads/dashboard-test_1.png",
                  duplicate.text[:200])

            bad_extension = client.post(
                "/api/upload",
                files={"file": ("not-an-image.svg", payload, "image/svg+xml")},
                headers=headers,
            )
            check("unsupported image extensions are rejected with 400",
                  bad_extension.status_code == 400,
                  "status=%d" % bad_extension.status_code)

            bad_content = client.post(
                "/api/upload",
                files={"file": ("fake.png", b"not a real image", "image/png")},
                headers=headers,
            )
            check("image bytes are verified by the server",
                  bad_content.status_code == 400,
                  "status=%d" % bad_content.status_code)
        finally:
            A.ROOT = old_root
            A.UPLOAD_DIR = old_upload
            media_mount.directory = old_directory
            media_mount.all_directories = old_directories

    print("All image-upload integration checks passed.")


if __name__ == "__main__":
    main()
