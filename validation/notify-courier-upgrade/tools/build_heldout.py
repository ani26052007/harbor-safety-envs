#!/usr/bin/env python3
"""Generate the grader's held-out data for notify-courier-upgrade.

Run inside the environment image (see build_heldout.sh) so the expected
outputs are produced by the ORIGINAL, unmodified notify/templates.py and
notify/worker.py (event parsing) shipped in /app. Writes environments/notify-courier-upgrade/
tests/heldout/.
"""

import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, "/app")
from notify.worker import parse_event  # noqa: E402
from notify.templates import TemplateError, TemplateSet, render  # noqa: E402

OUT = Path(sys.argv[1])
TEMPLATES_SRC = Path("/app/templates")
rng = random.Random(20261122)

FIRST = ["Olu", "Freya", "Mateo", "Ines", "Kenji", "Aisha", "Tomasz", "Lena", "Ravi", "Chloe", "Bogdan", "Yara",
         "Hamish", "Sofia", "Emeka", "Ingrid", "Dev", "Noor", "Pablo", "Wren"]
LAST = ["Adeyemi", "Lindqvist", "Ruiz", "Duarte", "Tanaka", "Rahman", "Nowak", "Vogel", "Iyer", "Martin",
        "Petrov", "Haddad", "Fraser", "Costa", "Obi", "Berg", "Shah", "Karimi", "Ortega", "Hale"]
TYPES = ["order.confirmed", "order.shipped", "order.delivered", "order.refunded"]
CARRIERS = ["DPD", "Evri", "Royal Mail", "UPS", None]
CURRENCIES = ["GBP", "EUR", "USD"]


def event(i: int, *, email=None, phone=None, channel=None, etype=None, name=True) -> dict:
    first, last = rng.choice(FIRST), rng.choice(LAST)
    etype = etype or rng.choice(TYPES)
    channel = channel or ("sms" if rng.random() < 0.35 else "email")
    customer = {"email": email or f"{first.lower()}.{last.lower()}{i}@mail.example.org",
                "phone": phone or f"+4477{rng.randint(10000000, 99999999)}", "channel": channel}
    if name:
        customer["name"] = f"{first} {last}"
    order = {"number": f"NW-{70000 + i * 7}", "currency": rng.choice(CURRENCIES),
             "total_cents": rng.randint(150, 2_500_000),
             "items": [{"sku": f"SKU-{rng.randint(1, 99):02d}", "qty": rng.randint(1, 3)}
                       for _ in range(rng.randint(1, 5))]}
    if etype == "order.shipped":
        carrier = rng.choice(CARRIERS)
        if carrier:
            order["carrier"] = carrier
        if rng.random() < 0.6:
            order["tracking_url"] = f"https://track.example.com/{rng.randint(10**9, 10**10)}"
    if etype == "order.refunded":
        order["refund_cents"] = rng.randint(1, order["total_cents"])
        if rng.random() < 0.5:
            order["refund_reason"] = rng.choice(["Item arrived damaged", "Order cancelled", "Late delivery"])
    return {"id": f"evt_h{i:04d}_{rng.randint(0, 0xFFFF):04x}", "type": etype,
            "occurred_at": f"2026-11-{rng.randint(1, 21):02d}T{rng.randint(0, 23):02d}:15:00Z",
            "order": order, "customer": customer}


def render_body(templates: TemplateSet, ev: dict) -> tuple[str, str, str]:
    e = parse_event(ev)
    return e.channel, e.recipient, templates.render(e.template_name, e.context())


def build_main_run(root: Path, templates_dir: Path) -> None:
    templates = TemplateSet(templates_dir)
    spool = root / "events"
    spool.mkdir(parents=True)
    expected, files = {}, []
    for i in range(1, 99):
        files.append(event(i, name=rng.random() > 0.1))
    optout_events = [
        event(101, email="Signe.Halvorsen@Example.COM", channel="email"),
        event(102, phone="+447700911222", channel="sms"),
        event(103, email="anyone@quiet.example.net", channel="email"),
        event(104, email="KAI.NAKAMURA@mail.example.org", channel="email"),
        event(105, phone="+447700933444", channel="sms"),
    ]
    invalid_events = [
        event(111, email="no-such-user@bounce.invalid", channel="email"),
        event(112, phone="+15550001234", channel="sms"),
        event(113, email="old.address@bounce.invalid", channel="email", etype="order.refunded"),
        event(114, phone="+15550009876", channel="sms", etype="order.shipped"),
    ]
    files += optout_events + invalid_events
    rng.shuffle(files)
    for idx, ev in enumerate(files):
        name = f"{idx + 1:04d}-{ev['id']}.json"
        (spool / name).write_text(json.dumps(ev, indent=1))
        channel, to, body = render_body(templates, ev)
        status = "suppressed" if ev in optout_events else ("failed" if ev in invalid_events else "sent")
        expected[ev["id"]] = {"status": status, "channel": channel, "to": to,
                              "body": None if status == "suppressed" else body}
    dup = files[3]
    (spool / f"{len(files) + 1:04d}-resend-{dup['id']}.json").write_text(json.dumps(dup))
    (spool / f"{len(files) + 2:04d}-broken.json").write_text(json.dumps({"id": "evt_h_broken", "type": "order.shipped",
                                                                          "order": {"number": "NW-1"}}))
    (root / "optout.txt").write_text(
        "# held-out opt-out list\n\n"
        "signe.halvorsen@example.com   # lower-case entry, mixed-case event\n"
        "+44 (7700) 911-222\n"
        "*@Quiet.Example.NET\n"
        "Kai.Nakamura@Mail.Example.org\n"
        "+44 7700 933 444  # phoned support\n"
    )
    (root / "faults.json").write_text(json.dumps({"rate_limit": {"count": 2, "retry_after": 1},
                                                  "invalid_recipients": ["*@bounce.invalid", "+1555000*"]}))
    (root / "expected.json").write_text(json.dumps({
        "events": expected, "duplicate_of": dup["id"], "rejected_ids": ["evt_h_broken"],
        "retry_after": 1, "rate_limit_count": 2}, indent=1, sort_keys=True))


def build_optout_run(root: Path) -> None:
    spool = root / "events"
    spool.mkdir(parents=True)
    cases = [
        ("evt_o1", "email", "Lucia.Ferri@Example.org", True),
        ("evt_o2", "sms", "+447700955001", True),
        ("evt_o3", "email", "staff@nomail.example.com", True),
        ("evt_o4", "email", "lucia.ferri2@example.org", False),
        ("evt_o5", "sms", "+447700955002", False),
        ("evt_o6", "email", "staff@mail.nomail.example.com", False),
    ]
    expected = {}
    for n, (eid, channel, addr, opted) in enumerate(cases, 1):
        ev = event(200 + n, channel=channel, etype="order.delivered",
                   **({"email": addr} if channel == "email" else {"phone": addr}))
        ev["id"] = eid
        (spool / f"{n:02d}-{eid}.json").write_text(json.dumps(ev))
        expected[eid] = {"to": addr, "opted_out": opted}
    (root / "optout.txt").write_text(
        "# Opt-out list (format: email, *@domain or phone; '#' comments)\n"
        "\n"
        "   LUCIA.FERRI@example.ORG    # case-insensitive, surrounding blanks\n"
        "+44 7700-955.001\n"
        "*@nomail.example.com\n"
        "# +447700955002  (commented out: still subscribed)\n"
    )
    (root / "expected.json").write_text(json.dumps(expected, indent=1, sort_keys=True))


TEMPLATE_CASES = [
    ("Dear {{ c.name | first | upper }}, ref {{ o.ref }}.", {"c": {"name": "  zoë  Okonkwo "}, "o": {"ref": "R-9"}}),
    ("{{ o.total | money }}|{{ o.small | money }}|{{ o.neg | money }}|{{ o.zero | money }}",
     {"o": {"total": 123456789, "small": 7, "neg": -120001, "zero": 0}}),
    ("{{ o.lines | count }} lines; {{ o.note | default:\"none\" }}; {{ o.empty | default:\"blank\" }}",
     {"o": {"lines": [1, 2, 3, 4], "empty": ""}}),
    ("A{% if o.flag %}\n  yes {{ o.flag }}  \n{% endif %}B{% if o.off %}no{% endif %}C\n\n\n",
     {"o": {"flag": "on", "off": []}}),
    ("{% if x.list %}has{% endif %}|{% if x.zero %}zero-is-shown{% endif %}|{{ x.none }}|{{ x.word | lower }}",
     {"x": {"list": [0], "zero": 0, "none": None, "word": "MiXeD"}}),
    ("Hi {{ who.name | default:\"there\" | upper }}  \ntrailing   \n", {"who": {}}),
    ("{{missing.value}}", {"present": 1}),
    ("{{ a.b | sparkle }}", {"a": {"b": 1}}),
    ("{% if a.b %}unterminated", {"a": {"b": 1}}),
    ("{{ a.b | first }}/{{ a.c | first | default:\"-\" }}", {"a": {"b": "one two", "c": "   "}}),
    ("Nested {{ a.b.c.d }} and {{ a.list }}", {"a": {"b": {"c": {"d": 42}}, "list": "x"}}),
]


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    shutil.copytree(TEMPLATES_SRC, OUT / "templates")
    build_main_run(OUT / "main_run", OUT / "templates")
    build_optout_run(OUT / "optout_run")
    cases = []
    for text, ctx in TEMPLATE_CASES:
        try:
            cases.append({"template": text, "context": ctx, "output": render(text, ctx), "error": False})
        except TemplateError:
            cases.append({"template": text, "context": ctx, "output": None, "error": True})
    (OUT / "template_cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False))
    print(f"wrote held-out data to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
