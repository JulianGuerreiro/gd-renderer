"""Transfer a batch to spawned workers without sharing native Skia handles."""

import io
import pickle
from weakref import WeakValueDictionary

import skia

from ..fonts import FontRegistry
from ..io.png_decode import FastPngDecoder
from ..rendering import Renderer


def _renderer(source, paths, cache, missing, layout):
    if source is not None:
        from ..datasets import load_crello_fonts

        fonts = load_crello_fonts(source, font_cache_dir=cache)
    else:
        fonts = FontRegistry(font_cache_dir=cache)
    for path in paths:
        fonts.add_file(path)
    return Renderer(fonts, missing_fonts=missing, text_layout=layout)


def _reduce_renderer(renderer):
    fonts = renderer._registry
    return _renderer, (
        getattr(fonts, "_source", None),
        tuple(fonts._paths) if fonts else (),
        fonts._cache if fonts else None,
        renderer.missing_fonts,
        renderer.text_layout,
    )


def _image(pixels, size, color, alpha, profile):
    space = (
        {"srgb": skia.ColorSpace.MakeSRGB, "linear": skia.ColorSpace.MakeSRGBLinear}[profile]()
        if profile
        else None
    )
    return skia.Image.frombytes(pixels, size, color, alpha, space)


class _SharedImage:
    def __init__(self, image):
        self.image = image

    def __reduce__(self):
        return reduce_image(self.image)


# The pickle or deepcopy memo keeps the proxy alive for one transfer.
# Never cache pixel bytes or register a global reducer for skia.Image.
_shared: WeakValueDictionary = WeakValueDictionary()


def reduce_element(element, image):
    proxy = _shared.setdefault(image, _SharedImage(image))
    return _restore_element, (type(element), vars(element) | {"image": proxy})


def _restore_element(cls, fields):
    # A shallow copy passes the original proxy without invoking its reducer.
    if isinstance(fields["image"], _SharedImage):
        fields = fields | {"image": fields["image"].image}
    return cls(**fields)


def reduce_image(image):
    space = image.colorSpace()
    profile = None
    if space is not None:
        if space.isSRGB():
            profile = "srgb"
        elif skia.ColorSpace.Equals(space, skia.ColorSpace.MakeSRGBLinear()):
            profile = "linear"
        else:
            raise ValueError("Custom image color profiles require workers=1 with spawn")
    return _image, (
        image.tobytes(),
        (image.width(), image.height()),
        image.colorType(),
        image.alphaType(),
        profile,
    )


def _reduce_decoder(decoder):
    return FastPngDecoder, (decoder.library,)


def pack(job) -> bytes:
    # Scope reducers to this batch so unrelated multiprocessing users are unaffected.
    buffer = io.BytesIO()
    pickler = pickle.Pickler(buffer, protocol=pickle.HIGHEST_PROTOCOL)
    pickler.dispatch_table = {
        Renderer: _reduce_renderer,
        skia.Image: reduce_image,
        FastPngDecoder: _reduce_decoder,
    }
    try:
        pickler.dump(job)
    except (TypeError, AttributeError, pickle.PicklingError) as exc:
        raise TypeError(
            "spawned workers need a picklable dataset and renderer. Try workers=1."
        ) from exc
    return buffer.getvalue()
