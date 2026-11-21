"""End-to-end tests of the worker against the fake relay."""

from conftest import make_event

from notify import worker
from notify.worker import parse_event
from notify.templates import TemplateSet


def test_sends_rendered_message(app, relay):
    event = make_event(1, type="order.confirmed")
    app.add_event(event)
    worker.process_once(app.settings)
    ev = parse_event(event)
    body = TemplateSet(app.settings.templates_dir).render(ev.template_name, ev.context())
    assert relay.sent_messages() == [{"to": "customer1@example.com", "template": body, "vars": {}}]
    assert app.rows()["evt_00001"]["status"] == "sent"


def test_opted_out_recipients_are_never_contacted(app, relay):
    app.optout.write_text("customer2@example.com\n+44 7700-900 003  # by phone\n")
    app.add_event(make_event(1))
    app.add_event(make_event(2))
    app.add_event(make_event(3, channel="sms"))
    worker.process_once(app.settings)
    assert [m["to"] for m in relay.sent_messages()] == ["customer1@example.com"]
    assert app.rows()["evt_00002"]["status"] == "suppressed"
    assert app.rows()["evt_00003"]["status"] == "suppressed"


def test_invalid_recipient_is_failed_and_not_retried(app, relay):
    relay.reject = ["*@bounce.example.com"]
    app.add_event(make_event(2, email="gone@bounce.example.com"))
    worker.process_once(app.settings)
    assert app.rows()["evt_00002"]["status"] == "failed"
    assert len(relay.attempts_for("gone@bounce.example.com")) == 1


def test_rate_limited_send_is_retried(app, relay):
    relay.throttle, relay.retry_after = 1, 1
    app.add_event(make_event(1))
    worker.process_once(app.settings)
    assert [c.status for c in relay.calls] == [429, 200]
    assert relay.calls[1].ts - relay.calls[0].ts >= 0.95


def test_events_are_delivered_once(app, relay):
    app.add_event(make_event(1))
    worker.process_once(app.settings)
    app.add_event(make_event(1))
    worker.process_once(app.settings)
    assert len(relay.sent_messages()) == 1
