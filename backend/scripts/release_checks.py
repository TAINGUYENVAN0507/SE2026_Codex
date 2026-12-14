"""Các ca nghiệm thu dùng chung cho máy phát triển và CI, mỗi ca có Compose riêng."""

import argparse
import time

from scripts import release_api, release_client

CASES = {
    "lifecycle": release_api.lifecycle,
    "disabled": release_api.disabled,
    "retry": release_api.retry,
    "contested": release_api.contested,
    "playback": release_api.playback,
    "restore": release_api.restore,
    "restart": release_api.restart,
    "isolation": release_api.isolation,
    "browser": release_client.main,
}


def main(argv=None):
    if not __debug__:
        raise RuntimeError("Cần bật assert để nghiệm thu")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, action="append", dest="cases")
    args = parser.parse_args(argv)
    for name in args.cases or CASES:
        print("Đang chạy", name, flush=True)
        start = time.monotonic()
        CASES[name]()
        print("Đạt", name, round(time.monotonic() - start, 2), "giây", flush=True)


if __name__ == "__main__":
    main()
