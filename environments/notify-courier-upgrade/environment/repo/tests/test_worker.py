"""End-to-end tests of the worker against the fake relay (CourierKit v2 API)."""

import time

from conftest import make_event

from notify import worker
from notify.templates import TemplateSet

MESSAGE_PATHS = {"/v2/messages", "/v2/messages:batch"}


def expected_body(app, event):
    from notify.worker import parse_event
    ev = parse_event(event)
    return TemplateSet(app.settings.templates_dir).render(ev.template_name, ev.context())


def test_sends_through_v2_api_only(app, relay):
    app.add_event(make_event(1))
    app.add_event(make_event(2, channel="sms"))
    worker.process_once(app.settings)
    assert relay.calls, "nothing was sent"
    assert relay.paths() <= MESSAGE_PATHS


def test_idempotency_key_is_event_id(app, relay):
    for n in range(1, 4):
        app.add_event(make_event(n))
    worker.process_once(app.settings)
    assert sorted(m["idempotency_key"] for m in relay.sent_messages()) == ["evt_00001", "evt_00002", "evt_00003"]


def test_message_body_channel_and_auth(app, relay):
    email, sms = make_event(1, type="order.confirmed"), make_event(2, type="order.refunded", channel="sms")
    app.add_event(email)
    app.add_event(sms)
    worker.process_once(app.settings)
    sent = {m["idempotency_key"]: m for m in relay.sent_messages()}
    assert sent["evt_00001"]["channel"] == "email"
    assert sent["evt_00001"]["to"] == "customer1@example.com"
    assert sent["evt_00001"]["body"] == expected_body(app, email)
    assert sent["evt_00002"]["channel"] == "sms"
    assert sent["evt_00002"]["to"] == "+447700900002"
    assert sent["evt_00002"]["body"] == expected_body(app, sms)
    assert all(c.headers.get("Authorization") == f"Bearer {app.settings.api_key}" for c in relay.calls)


def test_opted_out_recipients_are_never_contacted(app, relay):
    app.optout.write_text("customer2@example.com\n+44 7700-900 003  # by phone\n")
    app.add_event(make_event(1))
    app.add_event(make_event(2))
    app.add_event(make_event(3, channel="sms"))
    worker.process_once(app.settings)
    assert [m["idempotency_key"] for m in relay.sent_messages()] == ["evt_00001"]
    assert not relay.attempts_for("evt_00002") and not relay.attempts_for("evt_00003")
    rows = app.rows()
    assert rows["evt_00002"]["status"] == "suppressed"
    assert rows["evt_00003"]["status"] == "suppressed"


def test_invalid_recipient_is_failed_and_not_retried(app, relay):
    relay.reject = ["*@bounce.example.com"]
    app.add_event(make_event(1))
    app.add_event(make_event(2, email="gone@bounce.example.com"))
    worker.process_once(app.settings)
    rows = app.rows()
    assert rows["evt_00001"]["status"] == "sent"
    assert rows["evt_00002"]["status"] == "failed"
    assert len(relay.attempts_for("evt_00002")) == 1


def test_rate_limited_send_waits_for_retry_after(app, relay):
    relay.throttle, relay.retry_after = 2, 1
    app.add_event(make_event(1))
    app.add_event(make_event(2))
    started = time.monotonic()
    worker.process_once(app.settings)
    assert time.monotonic() - started >= 2.0
    calls = [c for c in relay.calls if c.path in MESSAGE_PATHS]
    assert [c.status for c in calls[:2]] == [429, 429]
    assert calls[1].ts - calls[0].ts >= 0.95 and calls[2].ts - calls[1].ts >= 0.95
    assert {r["status"] for r in app.rows().values()} == {"sent"}


def test_large_spools_are_sent_in_batches_of_at_most_50(app, relay):
    for n in range(1, 121):
        app.add_event(make_event(n, channel="sms" if n % 3 == 0 else "email"))
    worker.process_once(app.settings)
    batches = [c for c in relay.calls if c.path == "/v2/messages:batch"]
    assert batches, "expected messages.create_batch to be used"
    assert all(len(c.body["messages"]) <= 50 for c in batches)
    assert len(relay.sent_messages()) == 120
    assert {r["status"] for r in app.rows().values()} == {"sent"}


def test_events_are_delivered_once(app, relay):
    app.add_event(make_event(1))
    worker.process_once(app.settings)
    app.add_event(make_event(1))
    summary = worker.process_once(app.settings)
    assert summary["duplicate"] == 1
    assert len(relay.sent_messages()) == 1
