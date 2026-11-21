"""Tests of notify.sender against the fake relay."""

import courierkit

from notify.sender import Sender
from notify.store import FAILED, PENDING, SENT, Delivery


def delivery(n, to=None, channel="email"):
    to = to or (f"user{n}@example.com" if channel == "email" else f"+4477009{n:05d}")
    return Delivery(f"evt_{n}", "order.shipped", channel, to, f"body {n}\n", PENDING)


def test_client_is_a_courierkit_2_client(app):
    sender = Sender(app.settings)
    assert isinstance(sender.client, courierkit.Client)
    assert courierkit.__version__.startswith("2.")


def test_outcomes_in_order(app, relay):
    relay.reject = ["bad@*"]
    outcomes = Sender(app.settings).deliver([delivery(1), delivery(2, to="bad@example.com"), delivery(3, channel="sms")])
    assert [o.event_id for o in outcomes] == ["evt_1", "evt_2", "evt_3"]
    assert [o.status for o in outcomes] == [SENT, FAILED, SENT]
    assert outcomes[0].message_id and outcomes[2].message_id


def test_transient_errors_are_retried_then_left_pending(app, relay):
    relay.fail_status, relay.fail_count = 503, 100
    slept = []
    outcomes = Sender(app.settings, sleep=slept.append).deliver([delivery(1)])
    assert outcomes[0].status == PENDING
    assert outcomes[0].attempts == app.settings.max_attempts
    assert slept == [0.5, 1.0, 2.0, 4.0]
