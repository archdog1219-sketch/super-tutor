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
    "A gym charges a one-time sign-up fee of \\$25 plus \\$12 per month. Which equation gives the total cost $C$, in dollars, after $m$ months?",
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
add("m6", "percentages", "medium", "A jacket regularly costs \\$80. It is discounted by $25\\%$, and then $10\\%$ sales tax is added to the sale price. What is the final cost?",
    "\\$66.00", ["\\$68.00", "\\$64.00", "\\$70.00"],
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

sols = [r for r in range(-20, 21) if r * r == 4 * r + 12]
assert sorted(sols) == [-2, 6]
add("m11", "nonlinear-equations-in-one-variable-and-systems-of-equations-in-two-variables", "medium",
    "If $x^2 = 4x + 12$ and $x > 0$, what is the value of $x$?", 6, [2, 4, 12],
    "Move everything to one side: $x^2 - 4x - 12 = 0$, which factors as $(x - 6)(x + 2) = 0$. The positive solution is $x = 6$.")
data = [3, 5, 5, 6, 8, 9, 13]
mean = sum(data) / len(data)
assert mean == 7 and sorted(data)[3] == 6
add("m12", "one-variable-data-distributions-and-measures-of-center-and-spread", "easy",
    "The data set 3, 5, 5, 6, 8, 9, 13 has 7 values. What is the mean of the data set?", 7, [5, 6, 10],
    "The sum is $3 + 5 + 5 + 6 + 8 + 9 + 13 = 49$, and $49 \\div 7 = 7$. (6 is the median and 5 is the mode.)")
pred = 2.5 * 8 + 4
assert pred == 24
add("m13", "two-variable-data-models-and-scatterplots", "easy",
    "A line of best fit for a scatterplot of plant height $y$, in centimeters, against weeks of growth $x$ is $y = 2.5x + 4$. What height does the line predict after 8 weeks?",
    "24 centimeters", ["20 centimeters", "14.5 centimeters", "32 centimeters"],
    "Substitute $x = 8$: $y = 2.5(8) + 4 = 20 + 4 = 24$.")
from fractions import Fraction
pr = Fraction(18, 18 + 12)
assert pr == Fraction(3, 5)
add("m14", "probability-and-conditional-probability", "medium",
    "A club has 30 members: 18 juniors and 12 seniors. If one member is chosen at random, what is the probability that the member is a junior?",
    "$\\frac{3}{5}$", ["$\\frac{2}{5}$", "$\\frac{3}{2}$", "$\\frac{18}{12}$"],
    "There are 18 juniors out of 30 members: $\\frac{18}{30} = \\frac{3}{5}$.")
low, high = 0.42 - 0.03, 0.42 + 0.03
assert isclose(low, 0.39) and isclose(high, 0.45)
add("m15", "inference-from-sample-statistics-and-margin-of-error", "medium",
    "A random sample of students found that 42% prefer morning classes, with a margin of error of 3 percentage points. Which range of values is plausible for the percent of all students who prefer morning classes?",
    "Between 39% and 45%", ["Between 42% and 45%", "Exactly 42%", "Between 3% and 42%"],
    "The margin of error goes both ways from the sample result: $42 - 3 = 39$ and $42 + 3 = 45$.")
add("m16", "evaluating-statistical-claims", "medium",
    "Researchers randomly assigned 200 volunteers to either drink green tea daily or not. After a year, the tea group had lower average blood pressure. Which conclusion is best supported?",
    "Drinking green tea daily likely caused lower blood pressure among people like these volunteers.",
    ["Drinking green tea lowers blood pressure for everyone.", "Lower blood pressure causes people to drink green tea.", "No conclusion is possible because the study used volunteers."],
    "Random assignment supports a cause-and-effect conclusion, but only for people like those studied (volunteers), not for everyone.")
third = 180 - 48 - 67
assert third == 65
add("m17", "lines-angles-and-triangles", "easy",
    "Two angles of a triangle measure $48^{\\circ}$ and $67^{\\circ}$. What is the measure of the third angle?",
    "$65^{\\circ}$", ["$115^{\\circ}$", "$19^{\\circ}$", "$75^{\\circ}$"],
    "The angles of a triangle add up to $180^{\\circ}$: $180 - 48 - 67 = 65$.")
hyp = (9 ** 2 + 12 ** 2) ** 0.5
assert hyp == 15
add("m18", "right-triangles-and-trigonometry", "easy",
    "A right triangle has legs of length 9 and 12. What is the length of its hypotenuse?", 15, [21, 13, 108],
    "By the Pythagorean theorem, $c^2 = 9^2 + 12^2 = 81 + 144 = 225$, so $c = 15$.")
r2 = 25
assert r2 == 5 ** 2
add("m19", "circles", "medium",
    "In the $xy$-plane, a circle has equation $(x - 2)^2 + (y + 3)^2 = 25$. What is the radius of the circle?", 5, [25, 3, 2],
    "The equation has the form $(x - h)^2 + (y - k)^2 = r^2$, so $r^2 = 25$ and $r = 5$.")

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

add("r7", "cross-text-connections", "hard",
    "Based on the texts, how would the author of Text 2 most likely respond to the claim in Text 1?",
    "By arguing that the experiment's short length may hide effects that appear only over time",
    ["By agreeing that hand-written notes always lead to better learning", "By claiming that students should not take notes at all", "By pointing out that the experiment used too many students"],
    "Text 2 says short studies can miss slow effects, so its author would question a conclusion drawn from a one-week study.",
    passage="Text 1\nIn a one-week study, students who typed their notes remembered as much as students who wrote by hand. The researchers concluded that the way notes are taken makes no difference.\n\nText 2\nMany habits change learning slowly. A study that lasts only days can miss differences that build up over a whole semester.")
add("r8", "command-of-evidence", "medium",
    "Which finding, if true, would most directly support the gardener's claim?",
    "Beds planted with marigolds had about half as many aphids as beds without them.",
    ["Marigolds grow well in full sun.", "Aphids are most common in early summer.", "Some gardeners prefer planting marigolds for their color."],
    "The claim is that marigolds reduce aphids. Only the comparison of aphid counts with and without marigolds bears directly on it.",
    passage="A gardener claims that planting marigolds between vegetable rows reduces the number of aphids, small insects that damage crops.")
add("r9", "inferences", "medium", "Which choice most logically completes the text?",
    "the songbirds avoid the feeders mainly because of the cats, not because of the food.",
    ["the songbirds prefer seeds to any other food.", "cats are unable to climb the fence.", "the feeders were filled less often in the second month."],
    "The only thing that changed was the cats' access to the yard, and the birds returned when the cats were kept out, so the cats best explain the avoidance.",
    passage="Songbirds rarely visited the feeders in a backyard where cats roamed freely. After a fence kept the cats out, with the same feeders and the same food, the birds visited daily. This suggests that ______")
add("r10", "rhetorical-synthesis", "medium",
    "The student wants to emphasize how long the bridge took to build. Which choice most effectively uses relevant information from the notes to accomplish this goal?",
    "Construction of the Larkin Bridge, which spans 900 meters, took fourteen years to complete.",
    ["The Larkin Bridge spans 900 meters across the river.", "The Larkin Bridge opened in 1931 and is made of steel.", "Engineers designed the Larkin Bridge to carry trains."],
    "Only this choice states the length of the construction period, fourteen years, which is the student's goal.",
    passage="While researching a topic, a student has taken the following notes:\n\n- The Larkin Bridge spans 900 meters.\n- Construction began in 1917.\n- It opened in 1931, fourteen years later.\n- It is made of steel and was designed to carry trains.")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("\n".join(json.dumps(q, ensure_ascii=False) for q in questions) + "\n", encoding="utf-8")
print(f"wrote {len(questions)} questions to {OUT}")
