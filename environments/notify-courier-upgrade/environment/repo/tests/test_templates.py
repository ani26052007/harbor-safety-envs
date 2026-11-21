import pytest

from notify.templates import TemplateError, TemplateSet, render

CTX = {"customer": {"name": "Ada King Lovelace", "email": "ada@example.com"},
       "order": {"number": "NW-1", "total_cents": 123456, "currency": "GBP", "items": [1, 2, 3],
                 "tracking_url": "", "neg": -5}}


def test_lookup_and_filters():
    assert render("Hi {{ customer.name | first }}!", CTX) == "Hi Ada!\n"
    assert render("{{ order.total_cents | money }} {{ order.neg | money }}", CTX) == "1,234.56 -0.05\n"
    assert render("{{ order.items | count }} {{ order.currency | lower }}", CTX) == "3 gbp\n"
    assert render('{{ customer.nickname | default:"friend" | upper }}', CTX) == "FRIEND\n"


def test_conditional_blocks():
    assert render("a{% if order.tracking_url %}T{% endif %}b", CTX) == "ab\n"
    assert render("a{% if order.number %}{{ order.number }}{% endif %}b", CTX) == "aNW-1b\n"


def test_missing_value_is_an_error():
    with pytest.raises(TemplateError):
        render("{{ customer.nickname }}", CTX)


def test_whitespace_normalised():
    assert render("line  \n\n\n", CTX) == "line\n"


def test_shipped_templates_render(app):
    from conftest import make_event
    from notify.worker import parse_event
    templates = TemplateSet(app.settings.templates_dir)
    for etype in ("order.confirmed", "order.shipped", "order.delivered", "order.refunded"):
        for channel in ("email", "sms"):
            ev = parse_event(make_event(1, type=etype, channel=channel))
            assert "NW-40001" in templates.render(ev.template_name, ev.context())
