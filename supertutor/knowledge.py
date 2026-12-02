"""What the tutor knows about every kind of SAT question, and how Desmos helps with each.

Kept short on purpose: it is sent in slices (the one note for the question on screen, or the short catalogue when planning),
never all at once, so it costs few tokens.
"""

from __future__ import annotations

from supertutor.pack import SAT_PACK

#: skill id -> what it tests, how it is usually asked, the common slip, and (for math) the Desmos method.
SKILL_NOTES: dict[str, str] = {
    # ---- Reading and writing
    "words-in-context": "Pick the word that fits the sentence's meaning and tone. Read the whole sentence for clues, predict a word before looking at choices, test each choice in the blank. Slip: choosing a common meaning the context does not support.",
    "text-structure-and-purpose": "Asks what a sentence or whole passage does (introduces, contrasts, qualifies, supports). Name the job of the part, then match the choice's verb. Slip: describing the topic instead of the function.",
    "cross-text-connections": "Two short texts: how would author 2 respond to author 1, or how do they relate. Sum each view in a few words first, then compare. Slip: mixing up whose view is whose.",
    "central-ideas-and-details": "Main idea or a stated detail. The answer is directly supported by the text; the main idea covers the whole, not one detail. Slip: an accurate detail that is too narrow.",
    "command-of-evidence": "Two forms: pick the quote that best supports a claim, or the data (table or graph) that best supports it. Match the claim's exact scope and direction. Slip: evidence that is related but does not prove the claim.",
    "inferences": "Complete the text with what must follow from what is stated. Stay within the text; the right choice is the smallest safe step. Slip: a plausible idea the text never supports.",
    "boundaries": "Punctuation between clauses: period, semicolon, colon, dash, comma. A semicolon or period needs a complete sentence on both sides; a comma alone cannot join two sentences; a colon needs a complete clause before it.",
    "form-structure-and-sense": "Grammar: subject-verb agreement, verb tense, pronoun agreement, modifiers, plural and possessive. Find the real subject (ignore interrupting phrases) and check the choice against it.",
    "rhetorical-synthesis": "Bullet-point notes and a stated goal; choose the sentence that uses the right notes for that goal. Underline the goal, then pick the choice that uses only the notes that serve it.",
    "transitions": "Choose the connecting word. Decide the relationship first (contrast, addition, cause, example, sequence), then match the word. Slip: choosing by sound rather than relationship.",
    # ---- Math: Algebra
    "linear-equations-in-one-variable": "Solve a linear equation, or find a value that gives no/infinite solutions. Desmos: type each side as y1 = left side and y2 = right side; click the crossing to read x. For 'no solution' the lines are parallel; 'infinitely many' they coincide.",
    "linear-functions": "f(x)=mx+b from words, tables or graphs; slope as a rate; intercepts. Desmos: type the function, click the graph to read intercepts; enter two table points and use y1~mx1+b to get m and b.",
    "linear-equations-in-two-variables": "Equations like ax+by=c, building one from a situation, and reading what a point or intercept means. Desmos: type the equation directly (it graphs implicit lines) and click the intercepts.",
    "systems-of-two-linear-equations-in-two-variables": "Solve a system, or find a constant that makes it have no or infinite solutions. Desmos: type both equations and click the intersection; for a constant, add a slider and watch the lines become parallel.",
    "linear-inequalities-in-one-or-two-variables": "Solve or interpret inequalities, test points in a shaded region. Desmos: type the inequality (y>2x-3) to shade it; type a point like (2,1) to see if it is inside the shading.",
    # ---- Math: Advanced
    "nonlinear-functions": "Quadratics, exponentials, polynomials: vertex, zeros, growth/decay, transformations. Desmos: type the function and click the vertex, zeros and y-intercept; for exponential growth use a table and fit y1~a*b^x1.",
    "nonlinear-equations-in-one-variable-and-systems-of-equations-in-two-variables": "Solve quadratics, radicals, rationals, and line-with-curve systems. Desmos: graph each side as its own equation and click the intersections; check for extraneous solutions by testing.",
    "equivalent-expressions": "Rewrite or factor an expression into an equivalent form. Desmos: graph the original and each choice; the equivalent one lies exactly on top of the original (or type the difference and see it is 0).",
    # ---- Math: Problem solving and data analysis
    "ratios-rates-proportional-relationships-and-units": "Unit conversions, rates, proportions, scale. Set up the units so they cancel. Slip: converting squared or cubed units without squaring the factor.",
    "percentages": "Percent of, percent change, successive changes, reverse percentages. Multiplier idea: increase by 20% is times 1.2. Slip: applying the second percent to the original amount.",
    "one-variable-data-distributions-and-measures-of-center-and-spread": "Mean, median, range, standard deviation (compare spread, no computing), effect of an outlier. Desmos: type a list L=[...] then mean(L), median(L), stdev(L).",
    "two-variable-data-models-and-scatterplots": "Line of best fit, interpreting slope and intercept, choosing linear vs exponential from a scatterplot. Desmos: make a table of the points and type y1~mx1+b (or y1~a*b^x1); r^2 shows the fit.",
    "probability-and-conditional-probability": "Probability from two-way tables, conditional probability ('given that' narrows the group). Slip: dividing by the grand total instead of the 'given' group.",
    "inference-from-sample-statistics-and-margin-of-error": "What a sample lets you conclude about a population, and what a margin of error means (a range of plausible values, not a guarantee). Conclusions only reach the population actually sampled.",
    "evaluating-statistical-claims": "Observational study vs experiment (random assignment allows cause-and-effect); random sampling allows generalising. Match the claim to what the design can support.",
    # ---- Math: Geometry and trigonometry
    "area-and-volume": "Areas and volumes of standard figures and composite shapes; the reference sheet gives the formulas. Slip: mixing units or using diameter for radius.",
    "lines-angles-and-triangles": "Parallel lines, triangle angle sums, similar and congruent triangles (ratios of sides), isosceles properties. Draw and label; use similar-triangle ratios.",
    "right-triangles-and-trigonometry": "Pythagorean theorem, special right triangles, sin/cos/tan, and sin x = cos(90-x). Slip: mixing opposite and adjacent. Desmos: the calculator can do trig in degrees (switch in the settings).",
    "circles": "Arc length and sector area as a fraction of the circle, circle equation (x-h)^2+(y-k)^2=r^2, completing the square. Desmos: type the circle equation to see centre and radius, and click the graph.",
}

FORMATS = (
    "Digital SAT format: Reading and Writing is 2 modules of 27 questions (about 71 seconds each); Math is 2 modules of 22 questions (about 95 seconds each); "
    "the second module of each section adapts to the first. Math has the Desmos graphing calculator and a reference sheet on every question. "
    "Most questions are 4-choice; some math questions are student-produced (type the answer: fractions, decimals, negatives allowed, no units)."
)


def note_for(skill_id: str | None) -> str:
    """The one note for the skill on screen, or an empty string."""
    return SKILL_NOTES.get(skill_id or "", "")


def catalog() -> str:
    """Every area and its skill ids, one line each: what the tutor needs to plan or to build a set."""
    lines = []
    for domain in SAT_PACK.domains:
        lines.append(f"{domain.id} ({domain.section}): " + ", ".join(skill.id for skill in domain.skills))
    return "\n".join(lines)


# ---- Course notes (from the SAT Obsidian vault, see NOTICE) --------------------------------------------------------------
#: skill id -> vault note titles, most useful first. Only the first note(s) that fit the budget are sent.
VAULT_MAP: dict[str, tuple[str, ...]] = {
    "words-in-context": ("Reading Comprehension", "Red Flags and Guessing"),
    "text-structure-and-purpose": ("Reading Comprehension", "Red Flags and Guessing"),
    "cross-text-connections": ("Reading Comprehension", "Red Flags and Guessing"),
    "central-ideas-and-details": ("Reading Comprehension", "Red Flags and Guessing"),
    "command-of-evidence": ("Reading Comprehension", "Red Flags and Guessing"),
    "inferences": ("Reading Comprehension", "Red Flags and Guessing"),
    "boundaries": ("Grammar - Punctuation", "Grammar - Other Patterns"),
    "form-structure-and-sense": ("Grammar - Verbs", "Grammar - Other Patterns"),
    "rhetorical-synthesis": ("Bullet Points (Rhetorical Synthesis)",),
    "transitions": ("Transitions",),
    "linear-equations-in-one-variable": ("Single Variable Equations", "Number of Solutions", "Time Saving Hacks"),
    "linear-functions": ("Functions", "Function Word Problems", "Regression"),
    "linear-equations-in-two-variables": ("Function Word Problems", "Functions", "Regression"),
    "systems-of-two-linear-equations-in-two-variables": ("Systems of Equations", "Number of Solutions", "Time Saving Hacks"),
    "linear-inequalities-in-one-or-two-variables": ("Inequalities", "Function Word Problems"),
    "nonlinear-functions": ("Functions", "Factoring", "Regression"),
    "nonlinear-equations-in-one-variable-and-systems-of-equations-in-two-variables": ("Single Variable Equations", "Systems of Equations", "Factoring"),
    "equivalent-expressions": ("Equivalent Expressions", "Factoring", "Isolation"),
    "ratios-rates-proportional-relationships-and-units": ("Unit Conversion", "Percents"),
    "percentages": ("Percents",),
    "one-variable-data-distributions-and-measures-of-center-and-spread": ("Single Variable Data",),
    "two-variable-data-models-and-scatterplots": ("Two Variable Data", "Regression"),
    "probability-and-conditional-probability": ("Probability",),
    "inference-from-sample-statistics-and-margin-of-error": ("Interpretation", "Single Variable Data"),
    "evaluating-statistical-claims": ("Interpretation", "Generalization"),
    "area-and-volume": ("Area and Volume",),
    "lines-angles-and-triangles": ("Angles and Triangles", "Similar Shapes", "Proving Triangles"),
    "right-triangles-and-trigonometry": ("Right Triangles", "Unit Circle"),
    "circles": ("Circle Characteristics", "Circle Equations"),
}

#: How the tutor works with a student: the vault's "fix the process, not just the answer" method, in a few lines.
METHOD = (
    "Teach the PROCESS, not just the answer: Target (what is asked) -> Tool (pick Desmos, algebra, or plugging in values -- whichever fits the question, "
    "or whichever the student asks for) -> Translate only if the tool you picked needs it (algebra does; reading a value straight off a Desmos graph "
    "or table does not, so do not force an algebra translation step in front of a Desmos answer). Have the student predict what comes next and which "
    "tool, then check. If stuck, pivot: regression -> graph -> algebra -> plug in values -> work backwards. "
    "If the student solves it, or argues for an answer, a different way than this: judge THEIR method on its own terms, not by whether it matches this one. "
    "Actually work through their steps before you respond. If their logic is valid and lands on the correct answer, say plainly that it works and why, even "
    "if it is not the method you would have taught; never call a correct, valid method wrong, a lucky guess, or a coincidence just because it differs from "
    "the official explanation or these course notes, which are one path among several, not the only correct one. Only after you find an actual error in "
    "their reasoning (not merely a difference from this process) should you name the first step where it broke (missed trigger, wrong tool, setup, slip, "
    "misread, no pivot) and state a rule 'see X -> do Y'. "
    "Equation choices in a word problem: plug in a point from the story. Reading: predict before the choices; eliminate three with a word-level reason. "
    "Warm, direct, no empty praise; one focused hint or parallel example, student does the last step. If they are blank, name the concrete first move "
    "(and the Desmos setup when it fits) instead of only asking questions; at most one question per reply."
)


def _trim(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    return cut[: cut.rfind("\n\n")] if "\n\n" in cut[limit // 2:] else cut


def vault_note(skill_id: str | None, limit: int = 2000) -> str:
    """The course notes for one skill, within a character budget. Empty if the skill has none."""
    from supertutor.vault_notes import NOTES

    out: list[str] = []
    used = 0
    for title in VAULT_MAP.get(skill_id or "", ()):
        body = NOTES.get(title)
        if not body or used >= limit:
            continue
        piece = _trim(body, limit - used)
        out.append(f"## {title}\n{piece}")
        used += len(piece)
    return "\n\n".join(out)
