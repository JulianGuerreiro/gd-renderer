"""Render a simple design, edit it and frame a photograph."""

# Create a design
from gd_renderer import Design, Ellipse, Image, Rectangle, Span, Text
from gd_renderer.io import load_image
from gd_renderer.rendering import Renderer

renderer = Renderer()
canvas = Design(width=800, height=440, background="#102E35")

# Add shapes
sun = Ellipse(x=506, y=42, width=244, height=244, color="#FABD66")
hill = Rectangle(
    x=440,
    y=215,
    width=450,
    height=250,
    radius=64,
    angle=-18,
    color="#129D92",
)
foreground = Rectangle(
    x=290,
    y=300,
    width=580,
    height=240,
    radius=68,
    angle=12,
    color="#066965",
    opacity=0.85,
)
landscape = canvas.add(sun, hill, foreground)
renderer.render(landscape).save("landscape.png")

# Add text
caption = Text(
    x=48,
    y=60,
    width=420,
    height=36,
    font_size=18,
    letter_spacing=3,
    color="#8ED8CC",
    content="FIELD NOTES   /   01",
)
title = Text(
    x=44,
    y=132,
    width=440,
    height=186,
    font_size=76,
    line_spacing=1.1,
    color="#FFF4DF",
    content=[
        Span("Hello\n", weight=700),
        Span("World", italic=True),
    ],
)
accent = Rectangle(x=48, y=378, width=88, height=6, radius=3, color="#FABD66")
design = landscape.add(caption, title, accent)

# Render and save
renderer.render(design).save("design.png")
design.save("design.json")

# Edit an element
restored = Design.load("design.json")
sunset = restored.with_changes(background="#41274D")
sunset = sunset.update_element(0, y=134, color="#FF775C")
renderer.render(sunset).save("sunset.png")
sunset.save("sunset.json")

# Add an image
photo = load_image("coffee.png")
frame = Rectangle(x=56, y=40, width=528, height=368, color="#FFF4DF")
picture = Image(x=80, y=64, width=480, image=photo)
framed = Design(640, 448, [frame, picture], background="#152439")
renderer.render(framed).save("print.png")
