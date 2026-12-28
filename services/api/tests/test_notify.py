"""Every saved enquiry is emailed to Umesh, using a fake Resend: nothing is really sent."""

import logging

import httpx
import pytest

from app import notify
from test_enquiries import KINDS, TEXT, api, every_kind, saved, send  # noqa: F401  (api is a fixture)

VISITOR = {
    "email": "visitor@example.com",
    "first_name": "Mei",
    "last_name": None,
    "phone_number": None,
}


@pytest.fixture
def resend(monkeypatch):
    """A fake Resend: keeps what it was sent, and answers with `resend.status`."""

    class FakeResend:
        status = 200
        calls = []

        def post(self, url, **request):
            self.calls.append({"url": url, **request})
            return httpx.Response(self.status, request=httpx.Request("POST", url))

    fake = FakeResend()
    fake.calls = []
    monkeypatch.setattr(notify.httpx, "post", fake.post)
    monkeypatch.setenv("RESEND_API_KEY", "made-up-key")
    monkeypatch.setenv("ENQUIRY_EMAIL_FROM", "Duo <from@example.com>")
    monkeypatch.setenv("ENQUIRY_EMAIL_TO", "to@example.com")
    return fake


@pytest.mark.parametrize(
    ("kind", "about"),
    [
        ("artwork", "About: Shown, no price (artwork CC09)"),
        ("service", "About: Repair"),
        ("masterclass", "About: Seals\nType: Group"),
    ],
)
def test_each_enquiry_sends_one_email(api, db, resend, kind, about):
    db.execute("UPDATE users SET first_name = 'Mei', last_name = 'Tan', phone_number = '555'")
    db.commit()
    assert send(api, kind, KINDS[kind]["body"]).status_code == 201
    [call] = resend.calls
    assert call["url"] == "https://api.resend.com/emails"
    assert call["headers"]["Authorization"] == "Bearer made-up-key"
    email = call["json"]
    assert email["from"] == "Duo <from@example.com>"
    assert email["to"] == ["to@example.com"]
    assert email["reply_to"] == "visitor@example.com"
    assert email["subject"] == f"New {kind} enquiry: A question"
    [row] = saved(db, kind)
    for part in (
        about,
        "From: Mei Tan",
        "Email: visitor@example.com",
        "Phone: 555",
        TEXT["message"],
        f"Enquiry ID: {row['id']}",
    ):
        assert part in email["text"]


def test_reply_to_is_the_email_in_the_database_not_the_old_token(api, db, resend):
    db.execute("UPDATE users SET email = 'new@example.com'")
    db.commit()
    send(api, "service", KINDS["service"]["body"])
    assert resend.calls[0]["json"]["reply_to"] == "new@example.com"


@every_kind
def test_refused_enquiry_sends_no_email(api, resend, kind):
    assert send(api, kind, {**KINDS[kind]["body"], "subject": ""}).status_code == 400
    assert send(api, kind, {**KINDS[kind]["body"], KINDS[kind]["id_field"]: "nope"}).status_code == 404
    assert resend.calls == []


def test_enquiry_that_fails_to_save_sends_no_email(api, db, resend):
    # A rule Postgres checks only at the moment of saving, after the endpoint has finished.
    db.execute(
        "CREATE FUNCTION refuse() RETURNS trigger LANGUAGE plpgsql"
        " AS $$ BEGIN RAISE EXCEPTION 'refused'; END $$"
    )
    db.execute(
        "CREATE CONSTRAINT TRIGGER refuse_save AFTER INSERT ON service_enquiries"
        " DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION refuse()"
    )
    db.commit()
    try:
        with pytest.raises(Exception, match="refused"):
            send(api, "service", KINDS["service"]["body"])
        assert saved(db, "service") == []
        assert resend.calls == []
    finally:
        db.rollback()
        db.execute("DROP FUNCTION refuse CASCADE")
        db.commit()


@pytest.mark.parametrize("problem", ["error answer", "no connection"])
def test_visitor_still_gets_success_when_the_email_fails(
    api, db, resend, monkeypatch, caplog, problem
):
    def unreachable(url, **request):
        raise httpx.ConnectError("no connection")

    resend.status = 500
    if problem == "no connection":
        monkeypatch.setattr(notify.httpx, "post", unreachable)
    assert send(api, "service", KINDS["service"]["body"]).status_code == 201
    [row] = saved(db, "service")
    assert f"Email for enquiry {row['id']} was not sent" in caplog.text
    assert "made-up-key" not in caplog.text


@pytest.mark.parametrize("name", notify.SETTINGS)
def test_a_missing_setting_sends_nothing_and_says_which(resend, monkeypatch, caplog, name):
    monkeypatch.delenv(name)
    with caplog.at_level(logging.WARNING):
        notify.send_email({"subject": "s", "text": "t"}, "e1")
    assert resend.calls == []
    assert f"No email for enquiry e1: {name} not set" in caplog.text


@pytest.mark.parametrize("extra", [" ", "\n"])
def test_a_stray_space_or_line_break_after_a_setting_is_removed(resend, monkeypatch, extra):
    monkeypatch.setenv("RESEND_API_KEY", "made-up-key" + extra)
    monkeypatch.setenv("ENQUIRY_EMAIL_FROM", "Duo <from@example.com>" + extra)
    monkeypatch.setenv("ENQUIRY_EMAIL_TO", "to@example.com" + extra)
    notify.send_email({"subject": "s", "text": "t"}, "e1")
    [call] = resend.calls
    assert call["headers"]["Authorization"] == "Bearer made-up-key"
    assert call["json"]["from"] == "Duo <from@example.com>"
    assert call["json"]["to"] == ["to@example.com"]


@pytest.mark.parametrize("name", notify.SETTINGS)
def test_a_setting_with_only_spaces_counts_as_not_set(resend, monkeypatch, caplog, name):
    monkeypatch.setenv(name, "   ")
    with caplog.at_level(logging.WARNING):
        notify.send_email({"subject": "s", "text": "t"}, "e1")
    assert resend.calls == []
    assert f"No email for enquiry e1: {name} not set" in caplog.text


def test_subject_is_one_short_line():
    body = {"subject": "Hello\r\nBcc: someone@example.com " + "x" * 500, "message": "m"}
    subject = notify.build_email("artwork", "e1", "A work", VISITOR, body)["subject"]
    assert subject.startswith("New artwork enquiry: Hello Bcc: someone@example.com xxx")
    assert "\n" not in subject and "\r" not in subject
    assert len(subject) == notify.MAX_SUBJECT


@pytest.mark.parametrize("address", ["not an email", "a@b", "a@b.com, c@d.com", ""])
def test_bad_visitor_email_is_shown_but_not_used_as_reply_to(address):
    visitor = {**VISITOR, "email": address}
    email = notify.build_email("artwork", "e1", "A work", visitor, TEXT)
    assert "reply_to" not in email
    assert f"Email: {address}" in email["text"]
    assert "From: Mei\n" in email["text"] and "Phone: (not given)" in email["text"]
