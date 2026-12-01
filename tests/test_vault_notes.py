from supertutor import knowledge
from supertutor.pack import SAT_PACK
from supertutor.vault_notes import NOTES


def test_every_skill_has_course_notes_that_exist():
    for skill in SAT_PACK.skills():
        titles = knowledge.VAULT_MAP[skill.id]
        assert titles and all(t in NOTES for t in titles), skill.id
        assert knowledge.vault_note(skill.id)


def test_budget_is_respected_and_unknown_skill_is_empty():
    assert len(knowledge.vault_note("percentages", 500)) < 700
    assert knowledge.vault_note("nope") == ""
    assert knowledge.vault_note(None) == ""


def test_notes_are_plain_text_without_obsidian_markup():
    blob = "\n".join(NOTES.values())
    assert "[[" not in blob and "<script" not in blob.lower()
