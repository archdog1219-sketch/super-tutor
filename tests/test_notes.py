import json

from supertutor.notes import bulletize_notes, split_facts


def test_run_on_notes_become_one_bullet_per_fact_under_their_heading():
    raw = ("While researching a topic, a student has taken the following notes:\n\n"
           "Novelist Willa Cather grew up in Nebraska and attended the University of Nebraska-Lincoln. "
           "Some of Cather’s best-known novels are set in Nebraska. Two such novels are O Pioneers! (1913) and My Ántonia (1918). "
           "Cather’s novels describe the experiences of immigrants who settled in the Great Plains.")
    out = bulletize_notes(raw)
    assert out.startswith("While researching a topic, a student has taken the following notes:\n\n- Novelist Willa Cather")
    lines = out.split("\n")
    assert [l for l in lines if l.startswith("- ")] == [
        "- Novelist Willa Cather grew up in Nebraska and attended the University of Nebraska-Lincoln.",
        "- Some of Cather’s best-known novels are set in Nebraska.",
        "- Two such novels are O Pioneers! (1913) and My Ántonia (1918).",
        "- Cather’s novels describe the experiences of immigrants who settled in the Great Plains.",
    ]


def test_abbreviations_initials_and_decimals_do_not_split_a_fact():
    facts = split_facts("Dr. Mae Jemison flew on the Space Shuttle Endeavour in 1992. J. K. Rowling was born in the U.S. in no year we know. The rate was 3.5 percent. It rose.")
    assert facts == [
        "Dr. Mae Jemison flew on the Space Shuttle Endeavour in 1992.",
        "J. K. Rowling was born in the U.S. in no year we know.",
        "The rate was 3.5 percent.",
        "It rose.",
    ]


def test_existing_bullets_are_kept_and_other_passages_are_left_alone():
    already = "A student took these notes:\n\n• First fact.\n• Second fact."
    assert bulletize_notes(already) == "A student took these notes:\n\n- First fact.\n- Second fact."
    prose = "In 1885 a poet wrote a letter to a friend. It was long.\n\nThe friend wrote back."
    assert bulletize_notes(prose) == prose
    assert bulletize_notes(None) is None and bulletize_notes("") == ""
    one = "A student has taken the following notes:\n\nOnly one fact here."
    assert bulletize_notes(one) == one


def test_every_notes_question_in_the_seed_gets_at_least_two_bullets():
    import glob

    n = 0
    for f in glob.glob("seed-local/questions.jsonl") + glob.glob("supertutor/seed/*.jsonl"):
        for line in open(f, encoding="utf-8"):
            j = json.loads(line)
            p = j.get("passage_latex") or ""
            if j.get("skill_id") == "rhetorical-synthesis" and "notes" in p[:200].lower() and "\n\n" in p:
                out = bulletize_notes(p)
                assert out.count("\n- ") >= 2, p[:200]
                n += 1
    assert n > 0
