"""The stored validation null test is the blank-sky one; the reports must not call it a same-visit test."""
from hipparchus import minireport, minireport_tex


def test_reports_name_the_blank_sky_null_test():
    for case in ("rw_aur", "wise0855"):
        for text in (minireport.render_html(case), minireport_tex.render_tex(case)):
            assert "Blank-sky null test" in text and "same-visit" not in text.lower()
