"""Chạy Chromium trên bản web đã đóng gói với cấu hình riêng."""

import os
import subprocess

from scripts.release_lab import ROOT, load, stack


def main() -> None:
    with stack(web=True, scenario="summary_disabled", upload_mb=7):
        subprocess.run(
            ["node", ROOT / "backend/scripts/release_client.mjs"],
            env=dict(os.environ, TEST_EMAIL=load.EMAIL, TEST_PASSWORD=load.PASSWORD),
            check=True,
            timeout=180,
        )


if __name__ == "__main__":
    main()
