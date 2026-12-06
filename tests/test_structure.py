from supertutor.structure import label_texts, separate_excerpt, split_instruction


def test_the_instruction_at_the_end_is_pulled_off_so_it_can_sit_above_the_choices():
    stem = "Marine biologists once thought octopuses were solitary. New work shows they ______ with others. Which choice completes the text with the most logical and precise word or phrase?"
    body, instr = split_instruction(stem)
    assert instr == "Which choice completes the text with the most logical and precise word or phrase?"
    assert body.endswith("with others.") and "Which choice" not in body


def test_a_question_that_is_only_an_instruction_is_left_alone_and_so_is_a_passage_ending_in_a_quoted_question():
    assert split_instruction("Which choice best states the main idea of the text?") == ("Which choice best states the main idea of the text?", None)
    body = "She asked him, “What do you want from me?” He did not answer for a long time."
    assert split_instruction(body)[1] is None


def test_as_used_in_the_text_and_underlined_questions_count_as_instructions():
    body, instr = split_instruction("The fog was thick and the lamps were <u>diffident</u> in it. As used in the text, what does the word “diffident” most nearly mean?")
    assert instr.startswith("As used in the text") and body.endswith("in it.")


def test_a_book_excerpt_gets_its_description_then_a_break_then_the_excerpt():
    raw = ("The following text is from Mara Lind’s 1922 poem “Noon Field.” In the poem, the speaker walks a road in an outdoor setting. "
           "The dry grass bends in the heat— my worries scatter like the chaff. They sting me, I fear their weight.")
    out = separate_excerpt(raw)
    desc, excerpt = out.split("\n\n")
    assert desc == "The following text is from Mara Lind’s 1922 poem “Noon Field.” In the poem, the speaker walks a road in an outdoor setting."
    assert excerpt.startswith("The dry grass bends")


def test_the_narrator_sentence_belongs_to_the_description_and_an_excerpt_that_starts_with_a_quote_starts_the_excerpt():
    ghost = "The following text is adapted from Tomas Ruiz’s 2019 novel Sprint. The narrator, a seventh grader, waits outside a bakery. I just go there to watch the cars. See, the corner store has a big window."
    assert separate_excerpt(ghost).split("\n\n")[0].endswith("waits outside a bakery.")
    alice = "The following text is adapted from Lewis Carroll’s 1865 novel Alice’s Adventures in Wonderland. “The second thing is to find my way into that garden.” It sounded like an excellent plan."
    d, e = separate_excerpt(alice).split("\n\n")
    assert d.endswith("Wonderland.") and e.startswith("“The second thing")


def test_other_texts_are_left_alone_and_two_texts_get_labels():
    plain = "Octopuses are curious animals. They solve puzzles."
    assert separate_excerpt(plain) == plain
    assert label_texts("Text 1 Flamingos are pink. They eat shrimp. Text 2 Researchers disagree.") == "**Text 1**\n\nFlamingos are pink. They eat shrimp.\n\n**Text 2**\n\nResearchers disagree."
    assert label_texts("Text 1\n\nFirst.\n\nText 2\n\nSecond.") == "**Text 1**\n\nFirst.\n\n**Text 2**\n\nSecond."
    assert label_texts("No labels here.") == "No labels here."


def test_text_labels_with_a_colon_are_still_headings():
    from supertutor.structure import label_texts

    assert label_texts("Text 1: Green roofs help. Text 2: Others doubt it.") == "**Text 1**\n\nGreen roofs help.\n\n**Text 2**\n\nOthers doubt it."
