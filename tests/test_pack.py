from supertutor.pack import SAT_PACK

RW = ["Craft and Structure", "Information and Ideas", "Standard English Conventions", "Expression of Ideas"]
MATH = ["Algebra", "Advanced Math", "Problem-Solving and Data Analysis", "Geometry and Trigonometry"]


def test_sat_pack_has_the_eight_college_board_domains():
    assert [d.name for d in SAT_PACK.domains if d.section == "rw"] == RW
    assert [d.name for d in SAT_PACK.domains if d.section == "math"] == MATH


def test_sat_pack_has_29_skills_with_unique_ids():
    ids = [s.id for s in SAT_PACK.skills()]
    assert len(ids) == 29
    assert len(set(ids)) == 29


def test_every_skill_resolves_to_its_domain():
    domain_ids = {d.id for d in SAT_PACK.domains}
    for skill in SAT_PACK.skills():
        assert skill.domain_id in domain_ids
        assert SAT_PACK.skill(skill.id) == skill


def test_unknown_skill_raises_key_error():
    import pytest

    with pytest.raises(KeyError):
        SAT_PACK.skill("not-a-skill")
