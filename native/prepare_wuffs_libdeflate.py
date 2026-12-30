"""Prepare the pinned Wuffs amalgamation for the optional libdeflate bridge."""

import argparse
import hashlib
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Pinned upstream wuffs-v0.3.c")
    parser.add_argument("output", type=Path, help="Where to write the patched copy")
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("write the patched copy to a different file")

    source = args.source.read_bytes()
    # The hook uses private decoder state from this exact Wuffs revision.
    expected = "ca10c422ebd4bf9f2cc469bafec4d5606eed3db0db7cbe21cb5232249ac0fe68"
    if hashlib.sha256(source).hexdigest() != expected:
        parser.error("expected Wuffs commit e3f919ccfe3ef542cfc983a82146070258fb57f8")

    text = source.decode("utf-8")
    marker = "// -------- func png.decoder.do_decode_frame\n"
    call = "wuffs_png__decoder__decode_pass(self, a_src, a_workbuf);"
    text = text.replace(marker, '#include "wuffs_libdeflate.h"\n' + marker)
    text = text.replace(call, "gd_decode_pass(self, a_src, a_workbuf);")
    args.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
