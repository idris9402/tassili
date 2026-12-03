"""Compile an ISO Schematron (.sch) into a validating XSLT with the ISO skeleton.

usage: python scripts/compile_schematron.py <rules.sch> <skeleton-dir> <out.xslt>
<skeleton-dir> must contain iso_dsdl_include.xsl, iso_abstract_expand.xsl, iso_schematron_skeleton_for_saxon.xsl and
iso_svrl_for_xslt2.xsl (from https://github.com/Schematron/schematron, trunk/schematron/code).
Requires: pip install saxonche
"""
import os
import sys
import tempfile

from saxonche import PySaxonProcessor


def main(sch: str, skeleton: str, out: str) -> int:
    with PySaxonProcessor(license=False) as proc, tempfile.TemporaryDirectory() as tmp:
        current = os.path.abspath(sch)
        for step in ("iso_dsdl_include.xsl", "iso_abstract_expand.xsl", "iso_svrl_for_xslt2.xsl"):
            exe = proc.new_xslt30_processor().compile_stylesheet(stylesheet_file=os.path.join(skeleton, step))
            nxt = os.path.join(tmp, step + ".out") if step != "iso_svrl_for_xslt2.xsl" else out
            # keep intermediate files next to the source so relative includes keep resolving
            if step != "iso_svrl_for_xslt2.xsl":
                nxt = os.path.join(os.path.dirname(os.path.abspath(sch)), "." + step + ".tmp.sch")
            exe.transform_to_file(source_file=current, output_file=nxt)
            current = nxt
    print(f"compiled {sch} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
