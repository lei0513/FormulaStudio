"""Availability guards shared by tests that depend on the local Office install.

Office Math conversion needs Microsoft's MML2OMML.XSL, which is not shipped with
this project. Tests must report "skipped" instead of failing on machines without
Office, so CI and fresh checkouts still produce a meaningful result.
"""
import unittest

def office_available():
    try:
        from app.converters.core import office_xsl
        return office_xsl('MML2OMML.XSL').is_file()
    except Exception:
        return False

requires_office=unittest.skipUnless(office_available(),'需要本机 Office 的 MML2OMML.XSL 才能验证 Word 原生公式转换')
