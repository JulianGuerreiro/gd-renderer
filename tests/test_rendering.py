import pytest
import skia

from gd_renderer import Design, Ellipse, Image, Rectangle, Span, Text
from gd_renderer.rendering import Renderer


@pytest.mark.parametrize(
    "width,height,limit,size",
    [
        (8, 3, None, (8, 3)),
        (8, 3, 16, (8, 3)),
        (8, 3, 4, (4, 2)),
        (8, 2, 2, (2, 1)),
        (2, 16, 2, (1, 2)),
    ],
)
def test_canvas_scaling(width, height, limit, size):
    image = Renderer().render(Design(width, height), max_size=limit)
    assert (image.width(), image.height()) == size


def test_image_paint_order():
    def element(color):
        surface = skia.Surface(2, 2)
        surface.getCanvas().clear(color)
        return Image(image=surface.makeImageSnapshot(), width=2, height=2)

    red = element(skia.ColorRED)
    blue = element(skia.ColorBLUE)
    image = Renderer().render(Design(2, 2, [red, blue]))
    assert image.tobytes() == blue.image.tobytes()


def test_element_rotation_and_transparent_background():
    box = Rectangle(x=4, y=8, width=12, height=4, angle=90, opacity=0.5)
    pixels = Renderer().render(Design(20, 20, [box], background=None)).toarray()
    assert pixels[5, 10, 3] == 128
    assert pixels[10, 5, 3] == 0


def test_shapes_and_background():
    design = Design(
        20,
        20,
        [
            Rectangle(width=20, height=20, radius=8, color="#FFFFFF"),
            Ellipse(width=10, height=10, x=5, y=5, color="#222222"),
        ],
        background="#111111",
    )
    pixels = Renderer().render(design).toarray()
    assert pixels[0, 0, 0] == 17
    assert pixels[2, 10, 0] == 255
    assert pixels[10, 10, 0] == 34


def test_styled_spans_and_text_opacity():
    text = Text(
        content=[Span("A"), Span("B", color="#0000FF", weight=700)],
        color="#FF0000",
        font_size=48,
        width=200,
        height=80,
        opacity=0.5,
    )
    image = Renderer().render(Design(200, 80, [text], background=None))
    pixels = image.toarray(colorType=skia.kRGBA_8888_ColorType)
    assert pixels[:, :, 3].max() == 128
    assert pixels[:, :, 0].max() > 0
    assert pixels[:, :, 2].max() > 0
    assert pixels[:, :, 1].max() == 0


def test_zero_opacity_skips_every_element():
    elements = [
        Text(content="Hidden", width=100, height=40, opacity=0),
        Rectangle(width=100, height=40, opacity=0),
        Image(image=skia.Surface(2, 2).makeImageSnapshot(), width=100, height=40, opacity=0),
    ]
    assert not Renderer().render(Design(100, 40, elements, background=None)).toarray().any()


def test_color_alpha_combines_with_opacity():
    element = Rectangle(width=10, height=10, color="#FF000080", opacity=0.5)
    image = Renderer().render(Design(10, 10, [element], background=None))
    assert image.toarray()[5, 5, 3] == 64


def test_oversized_output_requires_max_size():
    design = Design(200_000, 200_000, [])
    with pytest.raises(ValueError, match="max_size"):
        Renderer().render(design)
    assert Renderer().render(design, max_size=64).width() == 64


def test_image_sampling():
    stripes = skia.Image.frombytes((b"\x00\x00\x00\xff" + b"\xff" * 4) * 32, (8, 8))
    renderer = Renderer()
    design = Design(8, 8, [Image(image=stripes)])
    for size in (2, 4):
        pixels = renderer.render(design, max_size=size).toarray()
        assert abs(pixels[:, :, 0].astype(float) - 127.5).max() <= 1
    enlarged = renderer.render(Design(32, 32, [Image(image=stripes, width=32)]))
    assert 0 < enlarged.toarray()[0, 3, 0] < 255


def test_display_p3():
    p3 = skia.ColorSpace.MakeRGB(skia.cms.NamedTransferFn.kSRGB, skia.cms.NamedGamut.kDisplayP3)
    image = skia.Image.frombytes(
        bytes([200, 50, 50, 255]), (1, 1), skia.kRGBA_8888_ColorType, colorSpace=p3
    )
    result = Renderer().render(Design(1, 1, [Image(image=image)]))
    assert result.toarray(colorType=skia.kRGBA_8888_ColorType)[0, 0].tolist() == pytest.approx(
        [218, 24, 40, 255], abs=1
    )


def test_copy_image_design():
    import pickle
    from copy import deepcopy

    image = skia.Image.frombytes(
        bytes([10, 20, 30, 255]), (1, 1), colorSpace=skia.ColorSpace.MakeSRGB()
    )
    design = Design(6, 6, [Image(image=image, width=3, x=1, id="photo")])
    renderer = Renderer()
    for restored in (deepcopy(design), pickle.loads(pickle.dumps(design))):
        assert restored.elements[0].id == "photo"
        assert restored.elements[0].image.colorSpace().isSRGB()
        assert renderer.render(restored).tobytes() == renderer.render(design).tobytes()


@pytest.mark.parametrize("hidden", [0, 255])
def test_transparent_pixels_do_not_tint_edges(tmp_path, hidden):
    import numpy as np

    pixels = np.array([[[255, 0, 0, 255], [0, hidden, 0, 0]]], dtype=np.uint8)
    image = Image(image=skia.Image.fromarray(pixels), width=3, height=1)
    design = Design(3, 1, [image], background="#ffffff")
    renderer = Renderer()
    rendered = renderer.render(design)
    assert rendered.toarray(colorType=skia.kRGBA_8888_ColorType)[0, 1].tolist() == [
        255,
        128,
        128,
        255,
    ]
    path = tmp_path / "design.json"
    design.save(path)
    assert renderer.render(Design.load(path)).tobytes() == rendered.tobytes()


def test_shared_image_transfer():
    import pickle
    from copy import copy, deepcopy

    from gd_renderer.utils.spawn import pack

    pixels = skia.Surface(128, 128).makeImageSnapshot()
    designs = [Design(128, 128, [Image(image=pixels, x=i)]) for i in range(10)]
    assert copy(designs[0].elements[0]).image is pixels
    for dump in (pickle.dumps, pack):
        payload = dump(designs)
        assert len(payload) < 2 * len(pixels.tobytes())
        restored = pickle.loads(payload)
        assert all(d.elements[0].image is restored[0].elements[0].image for d in restored)
    copied = deepcopy(designs)
    assert all(d.elements[0].image is copied[0].elements[0].image for d in copied)
