"""Read the two reviewed forum cases from a fixed archive allowlist.

The operator supplies the trusted directory (not an HTTP parameter).
Only immutable, SHA-bound archives are read. This pilot has no DB, network,
provider calls, production route, or publication capability.
"""
import argparse
import hashlib
import os
import stat
from hmac import compare_digest

from cases.research.forum_case_packet import MAX_REPORT_BYTES
from cases.brief.forum_review import render_forum_reports

CASE_ARCHIVES = {
    "prescott-11717919": (
        ("11717919",),
        (("targeted-forum-v3-prescott-20261225-1423.json",
          "a1059e63698c5d279d007f05dbd878a688fe520261349029dfc457ca56ee90e3"),),
    ),
    "mirage-11708990": (
        ("11687340", "11690483", "11708990"),
        (("targeted-forum-case-20261225-1406.json",
          "bdd778b8971b28bccb625633be1ee9d417b494cad829da07da88f91bada7db50"),
         ("targeted-forum-case-20261225-1408.json",
          "45f88f0e8243d5247a83408d88513fb04c0f9b857ad0d78d3fdf0d362bdbcc66")),
    ),
}

def _read_verified(directory_fd, filename, expected_sha):
    fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                 dir_fd=directory_fd)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_REPORT_BYTES:
            raise ValueError("archive_shape")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(MAX_REPORT_BYTES+1)
        if not 0 < len(raw) <= MAX_REPORT_BYTES:
            raise ValueError("archive_size")
        if not compare_digest(hashlib.sha256(raw).hexdigest(), expected_sha):
            raise ValueError("archive_integrity")
        return raw
    finally:
        os.close(fd)

def render_known_forum_case(archive_root, case_key):
    if type(case_key) is not str or case_key not in CASE_ARCHIVES:
        raise ValueError("unknown_review_case")
    tids, files = CASE_ARCHIVES[case_key]
    # Open once so filename resolution stays within the trusted directory
    # even if renamed between reads. File names never come from a request.
    directory_fd = os.open(archive_root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        archives = [_read_verified(directory_fd, name, sha) for name, sha in files]
    finally:
        os.close(directory_fd)
    return render_forum_reports(archives, list(tids))

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive-root", required=True)
    ap.add_argument("--case", choices=tuple(CASE_ARCHIVES), required=True)
    args = ap.parse_args()
    print(render_known_forum_case(args.archive_root, args.case))

if __name__=="__main__":
    main()
