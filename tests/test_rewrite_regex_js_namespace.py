from pywb.rewrite.url_rewriter import UrlRewriter
from pywb.rewrite.regex_rewriters import JSWombatModuleRewriter, JSLinkAndLocationRewriter


def _url_rewriter():
    return UrlRewriter(
        "20261112155000js_/http://example.com/app.js",
        prefix="https://archive.example.org/web/",
    )


def test_js_module_rewriter_skips_svg_namespace():
    rw = JSWombatModuleRewriter(_url_rewriter())
    src = "n='http://www.w3.org/2000/svg';"
    assert rw.rewrite(src) == src


def test_js_module_rewriter_skips_escaped_svg_namespace():
    rw = JSWombatModuleRewriter(_url_rewriter())
    src = r"n='http:\/\/www.w3.org\/2000\/svg';"
    assert rw.rewrite(src) == src


def test_js_module_rewriter_skips_other_xml_namespaces():
    rw = JSWombatModuleRewriter(_url_rewriter())
    src = (
        "a='http://www.w3.org/1999/xhtml';"
        "b='http://www.w3.org/1998/Math/MathML';"
        "c='http://www.w3.org/1999/xlink';"
    )
    assert rw.rewrite(src) == src


def test_js_module_rewriter_still_rewrites_normal_urls():
    rw = JSWombatModuleRewriter(_url_rewriter())
    src = "u='http://example.com/foo.js';"
    assert rw.rewrite(src) == (
        "u='https://archive.example.org/web/20261112155000js_/http://example.com/foo.js';"
    )


def test_js_rewriter_skips_svg_namespace_but_not_other_w3_urls():
    rw = JSLinkAndLocationRewriter(_url_rewriter())
    src = "a='http://www.w3.org/2000/svg';b='http://www.w3.org/other';"
    assert rw.rewrite(src) == (
        "a='http://www.w3.org/2000/svg';"
        "b='https://archive.example.org/web/20261112155000js_/http://www.w3.org/other';"
    )
