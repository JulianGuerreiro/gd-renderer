"""Render the same invitation at two widths."""

from gd_renderer import Design, Span, Text
from gd_renderer.rendering import Renderer

heading = Text(
    x=48,
    y=40,
    font_size=64,
    line_spacing=1.25,
    color="#FFF4DF",
    content=[
        Span("Live music", italic=True),
        Span(" starts at "),
        Span("8 pm", weight=700, color="#FABD66"),
    ],
)
design = Design(960, 160, [heading], background="#102E35")
renderer = Renderer()
renderer.render(design).save("heading.png")

# Narrow the invitation
narrow = design.with_changes(width=600, height=240).update_element(0, width=504)
renderer.render(narrow).save("narrow.png")
