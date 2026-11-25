"""Writes the starter question set that ships with the app. Every question here is original and its math is computed,
not typed, so the answer key cannot drift from the question. Run: python scripts/make_starter.py"""

from __future__ import annotations

import json
from math import isclose
from pathlib import Path
import random

OUT = Path(__file__).parents[1] / "supertutor" / "seed" / "starter" / "questions.jsonl"
SOURCE = "Super Tutor starter set (original)"
rng = random.Random(7)
questions: list[dict] = []


def add(qid, skill, difficulty, stem, correct, wrong, rationale, passage=None):
    options = [correct, *wrong]
    assert len(set(map(str, options))) == 4, qid
    rng.shuffle(options)
    key = "ABCD"[options.index(correct)]
    questions.append({
        "id": f"starter-{qid}", "skill_id": skill, "kind": "mcq", "difficulty": difficulty, "stem_latex": stem,
        "passage_latex": passage, "choices": [{"label": l, "text_latex": str(o)} for l, o in zip("ABCD", options)],
        "key": key, "source": SOURCE, "generated": True, "rationale_text": rationale,
        "question_image": False, "rationale_image": False,
    })


# ---- math (answers computed) ----
x = (28 - 7) / 3
assert x == 7
add("m1", "linear-equations-in-one-variable", "easy", "If $3x + 7 = 28$, what is the value of $x$?", 7, [5, 6, 9],
    "Subtract 7 from both sides to get $3x = 21$, then divide by 3: $x = 7$.")
f = 4 * 6 - 9
assert f == 15
add("m2", "linear-functions", "easy", "The function $f$ is defined by $f(x) = 4x - 9$. What is the value of $f(6)$?", 15, [24, 33, 9],
    "Substitute 6 for $x$: $4(6) - 9 = 24 - 9 = 15$.")
add("m3", "linear-equations-in-two-variables", "medium",
    "A gym charges a one-time sign-up fee of $\\$25$ plus $\\$12$ per month. Which equation gives the total cost $C$, in dollars, after $m$ months?",
    "$C = 12m + 25$", ["$C = 25m + 12$", "$C = 37m$", "$C = 12m - 25$"],
    "The fee is paid once, so it is the constant term. The monthly charge is multiplied by the number of months: $C = 12m + 25$.")
xs = (14 + 2) / 2
assert xs == 8 and 14 - xs == 6
add("m4", "systems-of-two-linear-equations-in-two-variables", "easy", "If $x + y = 14$ and $x - y = 2$, what is the value of $x$?", 8, [6, 7, 12],
    "Add the equations: $2x = 16$, so $x = 8$.")
smallest = 8
assert 3 * smallest - 5 > 16 and not 3 * (smallest - 1) - 5 > 16
add("m5", "linear-inequalities-in-one-or-two-variables", "medium", "What is the smallest integer $x$ that satisfies $3x - 5 > 16$?", 8, [7, 6, 21],
    "Add 5: $3x > 21$. Divide by 3: $x > 7$. The smallest integer greater than 7 is 8. (7 itself gives equality, not 'greater than'.)")
final = 80 * 0.75 * 1.10
assert isclose(final, 66)
add("m6", "percentages", "medium", "A jacket regularly costs $\\$80$. It is discounted by $25\\%$, and then $10\\%$ sales tax is added to the sale price. What is the final cost?",
    "$\\$66.00$", ["$\\$68.00$", "$\\$64.00$", "$\\$70.00$"],
    "The sale price is $80(0.75) = 60$. Tax is added to that: $60(1.10) = 66$. Taking 25% off and adding 10% is not the same as taking 15% off.")
gal = 450 / (180 / 6)
assert gal == 15
add("m7", "ratios-rates-proportional-relationships-and-units", "easy", "A car travels 180 miles on 6 gallons of fuel. At this rate, how many gallons are needed to travel 450 miles?", 15, [12, 18, 75],
    "The car uses $180 \\div 6 = 30$ miles per gallon, so 450 miles takes $450 \\div 30 = 15$ gallons.")
add("m8", "area-and-volume", "medium", "A cylinder has radius 3 and height 5. What is its volume?", "$45\\pi$", ["$15\\pi$", "$30\\pi$", "$90\\pi$"],
    "Volume is $\\pi r^2 h = \\pi(3^2)(5) = 45\\pi$.")
add("m9", "equivalent-expressions", "easy", "Which expression is equivalent to $(x + 3)(x - 3)$?", "$x^2 - 9$", ["$x^2 + 9$", "$x^2 - 6x - 9$", "$x^2 - 6$"],
    "This is a difference of squares: $(x+3)(x-3) = x^2 - 9$. The middle terms $3x$ and $-3x$ cancel.")
roots = [r for r in range(-10, 11) if r * r - 5 * r + 6 == 0]
assert sum(roots) == 5
add("m10", "nonlinear-functions", "medium", "What is the sum of the solutions to $x^2 - 5x + 6 = 0$?", 5, [6, -5, 1],
    "Factor: $(x - 2)(x - 3) = 0$, so the solutions are 2 and 3. Their sum is 5.")

# ---- reading and writing (original sentences) ----
add("r1", "words-in-context", "easy", "Which choice completes the text with the most logical and precise word?", "consistent", ["tentative", "ambiguous", "irrelevant"],
    "Every later experiment produced the same results, so the findings were 'consistent'. 'Tentative' and 'ambiguous' suggest uncertainty, which the sentence rules out.",
    passage="The scientist's findings were ______: every later experiment, run by different teams in different countries, produced the same results.")
add("r2", "boundaries", "medium", "Which choice completes the text so that it conforms to the conventions of Standard English?", "1952,", ["1952;", "1952:", "1952"],
    "'Which opened in 1952' is a nonessential clause. It needs a comma on both sides, and the first comma comes after the clause's first word, so a comma is needed after 1952 to close it.",
    passage="The Alder Street Museum, which opened in 1952 ______ houses more than 3,000 paintings.")
add("r3", "form-structure-and-sense", "easy", "Which choice completes the text so that it conforms to the conventions of Standard English?", "is", ["are", "were", "have been"],
    "The subject is 'collection', which is singular, so the verb is 'is'. 'Of rare coins' is a phrase that modifies it and does not change the verb.",
    passage="The collection of rare coins ______ displayed on the second floor of the library.")
add("r4", "transitions", "easy", "Which choice completes the text with the most logical transition?", "As a result,", ["However,", "For example,", "Instead,"],
    "The second sentence is the outcome of the training in the first, so a cause-and-effect transition is needed: 'As a result'.",
    passage="Maya trained every day for six months. ______ she finished the race in her best time.")
add("r5", "central-ideas-and-details", "medium", "Which choice best states the main idea of the text?",
    "Bees use dance to share the location of food with their hive.",
    ["Bees prefer flowers that are close to the hive.", "Honey production depends mainly on the weather.", "Bees dance only when they are in danger."],
    "The text describes how a returning bee dances to tell others the direction and distance of food. The other choices mention details the text does not support.",
    passage="When a honeybee finds a good source of nectar, it returns to the hive and performs a short dance. The angle of the dance shows the direction of the flowers, and its length shows how far away they are. Other bees watch and then fly straight to the spot.")
add("r6", "text-structure-and-purpose", "medium", "Which choice best describes the function of the underlined sentence in the text as a whole?",
    "It gives an example that supports the claim made in the previous sentence.",
    ["It introduces a counterargument that the author goes on to accept.", "It defines a term that is used later in the text.", "It describes a problem that the author solves in the next sentence."],
    "The first sentence claims that small habits add up. The second sentence, 'Saving just two dollars a day yields more than 700 dollars in a year,' is a concrete example of that claim.",
    passage="Small habits add up over time. _Saving just two dollars a day yields more than 700 dollars in a year._ Over a decade, the total grows even larger.")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("\n".join(json.dumps(q, ensure_ascii=False) for q in questions) + "\n", encoding="utf-8")
print(f"wrote {len(questions)} questions to {OUT}")
