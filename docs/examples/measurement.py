"""Check a design for potential defects."""

# Invitation
from gd_renderer import Design, Ellipse, Text
from gd_renderer.measure import measure_design, measure_text, visualize
from gd_renderer.rendering import Renderer

title = Text(
    x=80,
    y=60,
    width=700,
    height=140,
    content="Summer Sessions",
    font_size=112,
    weight=700,
    color="#FFF4DF",
    line_spacing=1.2,
)
date = Text(
    x=80,
    y=268,
    content="FRIDAY   /   8 PM",
    font_size=52,
    weight=700,
    color="#FABD66",
)
venue = Text(x=80, y=532, content="The Riverside Hall", font_size=72, color="#8ED8CC")
disk = Ellipse(x=590, y=320, width=360, height=360, color="#FF775C")
design = Design(1200, 740, [title, date, venue, disk], background="#102E35")

# Inspect
Renderer().render(design).save("invitation.png")
visualize(design).save("inspection.png")

# Focus
for mode, index in [("overflow", 0), ("overlap", 0), ("occlusion", 2)]:
    image = visualize(design, mode=mode, elements=[index], labels=False)
    image.save(f"inspect-{mode}.png")

# Fit
fit = measure_text(title)
print(fit.line_count, "lines")
if fit.ink_overflow is not None:
    print(f"{fit.ink_overflow:.1%} of the lettering outside the box")
print(f"{fit.ink_coverage:.1%} of the box filled")

# Highlight
review = visualize(design, mode="overflow", overflow="both", labels=False)
review.save("text-review.png")

# Locate
if fit.line_breaks is not None:
    for start in fit.line_breaks:
        print("Next line starts with", title.text[start:].split()[0])
if fit.overflowing_words is not None:
    for start, end in fit.overflowing_words:
        print("Outside the box", title.text[start:end])

# Fix
wider = design.update_element(0, width=1040)
print(measure_text(wider.elements[0]).ink_overflow)

# Overlap
report = measure_design(design)
for pair in report.overlaps("text", "text"):
    print(pair.first, pair.second, f"{pair.area:.2f} px²")

# Clip
cropped = wider.update_element(3, x=930)
visualize(cropped, mode="canvas").save("inspect-canvas.png")
circle = measure_design(cropped).elements[3]
print(f"Right margin: {circle.bbox_margins.right:g} px")
print(f"Outside the canvas: {circle.bbox_canvas_overflow:.1%} of the box")
print(f"Outside the canvas: {circle.ink_canvas_overflow:.1%} of the ink")

# Hidden
cover = report.elements[2].ink_occlusion
if cover is not None:
    print(f"{cover.ratio:.1%} hidden")
    for index, fraction in cover.occluders.items():
        print(f"Element {index} hides {fraction:.1%}")
