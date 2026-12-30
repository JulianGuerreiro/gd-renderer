"""Measure a collection and flag designs for review."""

from gd_renderer.datasets import Crello, load_crello_fonts
from gd_renderer.measure import measure_dataset
from gd_renderer.rendering import Renderer, TextLayoutOptions

dataset = Crello(split="validation")
renderer = Renderer(
    fonts=load_crello_fonts("./crello-fonts"),
    text_layout=TextLayoutOptions.crello(),
)

# Measure
results = measure_dataset(dataset, renderer=renderer)
results.to_csv("measurements.csv")
results.to_json("reports.json")

# Filter
review = []
unknown = []
for i, report in enumerate(results.reports):
    word = report.text_horizontal_word_overflow.affected
    line = report.text_vertical_line_overflow.affected
    if word is None or line is None:
        unknown.append(i)

    exceeds_limit = any(
        element.text and (element.text.ink_overflow or 0) > 0.05 for element in report.elements
    )
    if exceeds_limit or word or line:
        review.append(i)

print(len(review), len(unknown))
