"""After every question: was it answered within the time the real test allows, and, if not, how to be quicker on this kind of question.

The par time is the test's pace for the section (math about 95 s, reading and writing about 71 s) scaled by the question's difficulty. The tips are
written for each kind of question and rotate, so the same advice is not repeated every time. Nothing here calls a model.
"""

from __future__ import annotations

from supertutor.timing import PACE, OUTLIER_CAP, clock

DIFFICULTY_FACTOR = {"easy": 0.75, "medium": 1.0, "hard": 1.25}

TIPS: dict[str, list[str]] = {
    # ---- reading and writing
    "words-in-context": [
        "Cover the answer choices and put your own word in the blank first. Then pick the choice closest to it instead of testing all four.",
        "Read only the sentence with the blank plus one sentence around it. The tone words (although, despite, because) usually decide it.",
        "Cross out choices whose meaning is the opposite of the sentence's tone first. That often leaves two in under ten seconds.",
    ],
    "text-structure-and-purpose": [
        "Before you read the choices, finish the thought 'the author is trying to ___' in a few words. Then match it.",
        "Notice the shape as you read: claim, example, twist, or conclusion. Skim the choices for that shape.",
        "Choices with extreme verbs (proves, refutes, denies) are rarely right. Drop them and compare the two that remain.",
    ],
    "cross-text-connections": [
        "Summarise Text 1 in six words, then Text 2 in six words, and only then read the choices. The relationship is usually obvious.",
        "Ask: do they agree, partly agree, or disagree? Choose the choice that names that relationship before checking the details.",
        "Do not reread both passages. Go back only to the one line the choice mentions.",
    ],
    "central-ideas-and-details": [
        "Read the question first so you know whether it asks for the main idea or a detail, then read the passage once with that in mind.",
        "For a main idea, the first and last sentences carry most of the weight. For a detail, search for the key word and read just that line.",
        "Wrong choices are often true but too narrow or too broad. Pick the one that covers the whole passage, not one sentence.",
    ],
    "command-of-evidence": [
        "Decide what the claim needs before reading the options, then pick the option that directly says it, not one that merely sounds related.",
        "For a graph or table, read the title and the two axes first, then check each choice against one number only.",
        "If two choices both look supportive, ask which one would convince a doubtful reader. That is the stronger evidence.",
    ],
    "inferences": [
        "A good inference is the smallest step from the text. Pick the choice that needs no outside facts.",
        "Underline the one sentence that sets up the blank, and ignore the rest of the passage.",
        "Eliminate any choice with all, never, or always unless the passage says the same.",
    ],
    "boundaries": [
        "Cover the underlined part and check whether each side is a complete sentence. Two complete sentences need a period or semicolon, not a comma.",
        "Apply the rule from a short checklist instead of reading choices aloud: complete + complete, complete + list, or a break in the middle.",
        "A colon needs a complete sentence before it. A comma alone never joins two complete sentences.",
    ],
    "form-structure-and-sense": [
        "Find the subject and the verb first, ignoring phrases in between, and check that they agree before you read the choices.",
        "Check what the pronoun points to by reading back to the nearest noun. If it is unclear, choose the choice that names it.",
        "Read the sentence with each choice in the blank, but stop after the first clash. A wrong choice usually sounds wrong within a few words.",
    ],
    "rhetorical-synthesis": [
        "Read the goal sentence at the bottom first, then scan the bullet notes for only the facts that goal needs.",
        "Ignore notes that do not match the goal's audience or purpose. Usually only one or two notes matter.",
        "Pick the choice that uses the right notes in the right emphasis, rather than the one with the most details.",
    ],
    "transitions": [
        "Name the relationship between the two sentences before reading the choices: more of the same, contrast, cause, or example.",
        "The first word of the next sentence is a clue. Words like 'still' or 'yet' signal contrast, and 'for instance' signals an example.",
        "Skip rereading the whole paragraph. The sentence before the blank and the sentence after are enough.",
    ],
    # ---- algebra
    "linear-equations-in-one-variable": [
        "Do the same step to both sides and do not skip lines in your head. Fewer mental leaps means fewer slips and less time lost redoing.",
        "Multiply by the common denominator at once to clear fractions, rather than working with them.",
        "Plug a choice back in only if you are unsure. Checking one choice costs less than redoing the whole solve.",
    ],
    "linear-functions": [
        "Read the slope and intercept straight off the equation or table instead of rearranging. Slope is the change in y per 1 in x.",
        "For a word problem, label the constant (starting amount) and the rate (per unit) before writing anything.",
        "Use two easy points to find the slope: pick rows or points with whole numbers.",
    ],
    "linear-equations-in-two-variables": [
        "Pick x = 0 and y = 0 to find the intercepts quickly. Two points give you the line.",
        "Put the equation into y = mx + b only if the question asks for slope or intercept. Otherwise test the choice with a point.",
        "Substituting the point from the question into each choice is often faster than solving.",
    ],
    "systems-of-two-linear-equations-in-two-variables": [
        "Check the coefficients first. If one variable already matches, add or subtract the equations in one step.",
        "A question about 'no solution' or 'infinitely many' only needs the slopes: parallel lines, no solution; same line, infinitely many.",
        "If the numbers are small, substitute each answer choice into both equations instead of solving.",
    ],
    "linear-inequalities-in-one-or-two-variables": [
        "Treat it like an equation until the last step, and flip the sign only when you multiply or divide by a negative.",
        "Test one point (often 0, 0) to decide which side of the line is shaded.",
        "A solid line means 'or equal to' and a dashed line means strictly. Check that match before anything else.",
    ],
    # ---- advanced math
    "nonlinear-functions": [
        "Look for the vertex form or the x-intercepts in the equation before expanding anything. The graph's key points are usually given.",
        "For exponential growth, find the starting value and the multiplier per step, and ignore the rest.",
        "Use a table of two or three x values to compare choices when the algebra looks long.",
    ],
    "nonlinear-equations-in-one-variable-and-systems-of-equations-in-two-variables": [
        "Try factoring or the quick patterns (difference of squares, perfect square) before the quadratic formula.",
        "For a line crossing a curve, set the two expressions equal and solve once. Do not graph.",
        "Check answer choices by substitution when the equation looks messy. It is often a ten-second test.",
    ],
    "equivalent-expressions": [
        "Substitute a simple number such as x = 2 into the question and into each choice. The one that matches is equivalent.",
        "Combine like terms in one pass and do not expand more than you must.",
        "Look for a common factor to pull out before you multiply anything.",
    ],
    # ---- problem solving and data analysis
    "ratios-rates-proportional-relationships-and-units": [
        "Write the units next to every number and cancel them like fractions. If the units do not cancel, you set it up wrong.",
        "Set up one proportion with the unknown on top, then cross-multiply once.",
        "Convert units at the start, not the end, so you only carry one set of units through the problem.",
    ],
    "percentages": [
        "Turn each percent into a multiplier: increase by 20% is times 1.2, and decrease by 15% is times 0.85. One multiplication replaces three steps.",
        "For successive changes, multiply the multipliers. Do not add the percentages.",
        "Estimate with 10% first (move the decimal) and then check which choice is close.",
    ],
    "one-variable-data-distributions-and-measures-of-center-and-spread": [
        "Decide which measure is asked for before you compute anything. Median needs only the middle, not the sum.",
        "Adding or multiplying every value changes the mean and median the same way, but only multiplying changes the spread.",
        "For a table or dot plot, count with tallies once and write the total down.",
    ],
    "two-variable-data-models-and-scatterplots": [
        "Read the axes and the units before the choices, then draw an approximate line through the middle of the points.",
        "A prediction question only needs one point on your line. Do not compute the full equation unless asked.",
        "Compare the choices to the trend, not to individual dots. Outliers rarely decide it.",
    ],
    "probability-and-conditional-probability": [
        "Write the probability as a fraction of the right group (the 'given' group), then simplify at the end.",
        "For a table, circle the row or column the condition names and ignore the rest.",
        "Check your answer is between 0 and 1. If it is not, you flipped the fraction.",
    ],
    "inference-from-sample-statistics-and-margin-of-error": [
        "A margin of error gives a range: estimate plus or minus the margin. Compute both ends first and test the choices against them.",
        "Only generalise to the population the sample was drawn from, and only if it was random. That one check eliminates most wrong choices.",
        "A larger sample or a smaller margin means more precise. You rarely need the formula.",
    ],
    "evaluating-statistical-claims": [
        "Ask two questions: was the sample random, and was there a comparison group? The answers usually decide cause versus correlation.",
        "Cause needs a randomised experiment. Without random assignment, pick the choice that says 'associated with'.",
        "Eliminate any choice that extends the result to a bigger group than the sample came from.",
    ],
    # ---- geometry and trigonometry
    "area-and-volume": [
        "Write the formula first and substitute straight away. Most of the lost time is remembering it, so keep the reference sheet in view.",
        "Break a complicated shape into rectangles and triangles, then add or subtract once.",
        "Keep pi as pi until the end if the choices include it.",
    ],
    "lines-angles-and-triangles": [
        "Label every angle you can find on the figure as you go: straight line 180, triangle 180, vertical angles equal.",
        "Similar triangles: write the ratio of one pair of sides and use it once instead of calculating each side.",
        "Redraw the figure large if it is small. Mistakes usually come from reading the diagram wrong.",
    ],
    "right-triangles-and-trigonometry": [
        "Spot the common triples (3-4-5, 5-12-13, 8-15-17) and their multiples before using the Pythagorean theorem.",
        "Label sides opposite, adjacent and hypotenuse from the angle you are given, then pick sine, cosine or tangent in one move.",
        "Sine of an angle equals cosine of its complement. That shortcut answers many trig questions without a calculator.",
    ],
    "circles": [
        "Write the equation as (x - h)^2 + (y - k)^2 = r^2 and read the centre and radius off it directly. Completing the square is only needed if it is not in that form.",
        "For arc length and sector area, use the fraction of the circle: angle over 360 times the full circumference or area.",
        "Draw the radius to the point of tangency: it makes a right angle, which unlocks the Pythagorean theorem.",
    ],
}

_GENERIC = [
    "Read the question first, decide what is being asked, and only then read the rest. Unfocused reading is where most time goes.",
    "Skip the question if it is not clear after about a minute, mark it, and come back. A skipped question costs less than a stuck one.",
    "Eliminate two choices quickly, then decide between the last two instead of weighing all four.",
]


def par_seconds(section: str, difficulty: str | None) -> float:
    return PACE.get(section, PACE["math"]) * DIFFICULTY_FACTOR.get(difficulty or "", 1.0)


def question_timing(*, seconds: float | None, section: str, difficulty: str | None, skill_id: str, correct: bool, prior_slow_on_skill: int = 0) -> dict | None:
    """The note shown right after an answer. None when no time was recorded."""
    if not seconds or seconds <= 0:
        return None
    seconds = min(float(seconds), OUTLIER_CAP)
    par = par_seconds(section, difficulty)
    ratio = seconds / par
    tips = TIPS.get(skill_id) or _GENERIC
    if ratio <= 1.0:
        verdict = "on_time"
        message = f"On time: {clock(seconds)} against about {clock(par)} the test allows for this kind of question."
        tip = None
        if ratio < 0.4 and not correct:
            verdict = "rushed"
            message = f"That took only {clock(seconds)}, well under the {clock(par)} you have, and it was wrong."
            tip = "You have time to spare here. Spend it re-reading the question once and checking your answer against the choices before you submit."
    else:
        verdict = "way_over" if ratio > 1.5 else "over"
        message = f"Too long: {clock(seconds)} against about {clock(par)} the test allows for this kind of question."
        tip = tips[prior_slow_on_skill % len(tips)]
    return {"seconds": round(seconds), "par": round(par), "verdict": verdict, "message": message, "tip": tip}
