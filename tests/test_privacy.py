import pytest

FAKE_KEY = "sk-" + "ant-api03-" + "abcdefghijklmnopqrstuvwxyz"  # built at runtime: a harmless made-up key

from supertutor.llm import client
from supertutor.llm.client import complete
from supertutor.llm.types import Completion, Task
from supertutor.privacy import PRIVACY_RULE, REMOVED, StreamScrubber, scrub


@pytest.mark.parametrize("text", ["Your email is someone@gmail.com", "(first.last+x@school.k12.ca.us)"])
def test_emails_never_get_through(text):
    assert "@" not in scrub(text) and REMOVED in scrub(text)


def test_home_folders_keys_and_phones_go_but_maths_stays():
    assert "janedoe" not in scrub("in /Us" + "ers/janedoe/Documents") and "555" not in scrub("call 555-123-4567")
    assert FAKE_KEY not in scrub(FAKE_KEY)
    keep = "If 3x + 5 = 20 then x = 5, and 1,250 people (35%) agreed on 12/25."
    assert scrub(keep) == keep


def test_streamed_email_split_across_pieces_is_caught():
    s, out = StreamScrubber(), ""
    for p in ["Mail jane", "doe@gm", "ail.com now"]:
        out += s.feed(p)
    out += s.flush()
    assert "janedoe" not in out and out == f"Mail {REMOVED} now"


@pytest.mark.asyncio
async def test_the_model_is_told_the_rule_and_a_leaked_email_is_scrubbed_from_the_reply(monkeypatch):
    seen = {}

    async def leaky(task, system, messages, **kw):
        seen["system"] = system
        return Completion("Sure! Your email is janedoe@gmail.com.", "haiku", 1, 1)

    monkeypatch.setattr(client, "_complete_with_fallback", leaky)
    out = await complete(Task.COACH, "Be a tutor.", [{"role": "user", "content": "what is my email"}])
    assert PRIVACY_RULE in seen["system"] and "janedoe" not in out.text and REMOVED in out.text


def test_scrub_is_fast_on_a_long_unbroken_run_and_still_finds_a_long_email():
    import time

    from supertutor.privacy import REMOVED, scrub

    start = time.time()
    scrub("x" * 100000)
    scrub("a-" * 50000)
    assert time.time() - start < 1.0
    assert scrub("write to " + "a" * 90 + "@example.com now") == f"write to {REMOVED} now"


def test_an_address_glued_after_another_is_still_scrubbed():
    from supertutor.privacy import REMOVED, scrub

    for glued in ("a@b.com.c@d.com", "a@b.com-c@d.com", "ab@b.cd1@b.cd"):
        assert "@" not in scrub(glued), glued


def test_three_glued_addresses_are_all_scrubbed_and_matching_stays_fast():
    import time

    from supertutor.privacy import scrub

    for glued in ("a@b.com.c@d.com.e@f.com", "a@b.com-c@d.com-e@f.com", "a@b.com.a@b.com." * 50):
        assert "@" not in scrub(glued), glued
    start = time.time()
    scrub("x" * 200000), scrub("a-" * 100000), scrub("a@b.cc" * 30000)
    assert time.time() - start < 1.0
