"""Run native checks with GD_PNG_DECODER and GD_PNG_ENCODER pointing to local bridges."""

import os
from pathlib import Path
from unittest.mock import Mock

import pytest
import skia

from gd_renderer import Design, Image
from gd_renderer.io import load_image, png_decode, png_encode
from gd_renderer.io.output import write_image
from gd_renderer.io.png_decode import FastPngDecoder
from gd_renderer.io.png_encode import FastPngEncoder, default_encoder


def test_shared_decoder(tmp_path, monkeypatch):
    raster = skia.Surface(8, 8).makeImageSnapshot()
    data = bytes(raster.encodeToData(skia.kPNG, 100))
    path = tmp_path / "input.png"
    path.write_bytes(data)
    decoder = Mock()
    decoder.decode.return_value = raster
    monkeypatch.delenv("GD_RENDERER_PNG_DECODER", raising=False)
    monkeypatch.setattr(png_decode, "_installed_decoder", lambda: decoder)
    assert load_image(path) is raster
    assert load_image(data) is raster
    design = Design(8, 8, [Image(x=0, y=0, image=raster)])
    Design.from_json(design.to_json())
    design.save(tmp_path / "image.json")
    Design.load(tmp_path / "image.json")
    assert decoder.decode.call_count == 4
    decoder.decode.return_value = None
    assert load_image(data).tobytes() == raster.tobytes()
    assert load_image(bytes(raster.encodeToData(skia.kJPEG, 90))).width() == 8
    monkeypatch.setenv("GD_RENDERER_PNG_DECODER", "skia")
    assert load_image(data).tobytes() == raster.tobytes()
    assert decoder.decode.call_count == 5
    with pytest.raises(ValueError, match="Cannot decode"):
        load_image(b"invalid")


def test_declined_decode_uses_skia(monkeypatch):
    for module in ("datasets", "PIL", "huggingface_hub"):
        pytest.importorskip(module)
    from gd_renderer.datasets.crello import _to_skia_image

    decoder = Mock()
    decoder.decode.return_value = None
    image = skia.Surface(8, 8).makeImageSnapshot()
    data = bytes(image.encodeToData(skia.kPNG, 100))
    monkeypatch.delenv("GD_RENDERER_PNG_DECODER", raising=False)
    monkeypatch.setattr(png_decode, "_installed_decoder", lambda: decoder)
    assert _to_skia_image(data).tobytes() == image.tobytes()
    decoder.decode.assert_called_once()
    decoder.reset_mock()
    monkeypatch.setenv("GD_RENDERER_PNG_DECODER", "skia")
    assert _to_skia_image(data, decoder).tobytes() == image.tobytes()
    decoder.decode.assert_called_once()


@pytest.fixture(params=[0, 128, 255])
def raster(request):
    surface = skia.Surface(33, 17)
    surface.getCanvas().clear(skia.ColorSetARGB(request.param, 15, 35, 230))
    return surface.makeImageSnapshot()


def test_native_encode(raster):
    path = os.getenv("GD_PNG_ENCODER")
    encoder = FastPngEncoder(Path(path)) if path else default_encoder()
    if encoder is None:
        pytest.skip("Optional PNG encoder unavailable")
    data = encoder.encode(raster)
    actual = skia.Image.MakeFromEncoded(skia.Data.MakeWithCopy(data)).makeRasterImage()
    expected = skia.Image.MakeFromEncoded(raster.encodeToData(skia.kPNG, 100)).makeRasterImage()
    assert actual.tobytes() == expected.tobytes()


def test_native_decode(raster):
    path = os.getenv("GD_PNG_DECODER")
    decoder = FastPngDecoder(Path(path)) if path else png_decode.default_decoder()
    if decoder is None:
        pytest.skip("Optional PNG decoder unavailable")
    data = raster.encodeToData(skia.kPNG, 100)
    encoded = skia.Image.MakeFromEncoded(data)
    result = decoder.decode(bytes(data), encoded)
    assert isinstance(result, skia.Image)
    assert result.tobytes() == encoded.makeRasterImage().tobytes()


def test_export_selection_and_fallback(tmp_path, monkeypatch):
    raster = skia.Surface(8, 8).makeImageSnapshot()
    path = tmp_path / "out.png"
    encoder = Mock()
    encoder.encode.return_value = b"native"
    monkeypatch.delenv("GD_RENDERER_PNG_ENCODER", raising=False)
    monkeypatch.setattr(png_encode, "_installed_encoder", lambda: encoder)
    write_image(path, raster)
    assert path.read_bytes() == b"native"
    write_image(path.with_suffix(".webp"), raster)
    info = skia.ImageInfo.MakeN32Premul(8, 8, skia.ColorSpace.MakeSRGB())
    tagged = skia.Surface.MakeRaster(info).makeImageSnapshot()
    write_image(path, tagged)
    encoder.encode.assert_called_once()
    encoder.encode.side_effect = RuntimeError("unsupported")
    write_image(path, raster)
    assert path.read_bytes() == bytes(raster.encodeToData(skia.kPNG, 100))
    monkeypatch.setenv("GD_RENDERER_PNG_ENCODER", "skia")
    assert default_encoder() is None


def test_unloadable_bridge(tmp_path, monkeypatch):
    monkeypatch.setattr(png_encode.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(png_encode.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(png_encode.platform, "machine", lambda: "arm64")
    path = tmp_path / "lib/gd_renderer/fpnge-Darwin-arm64.so"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"invalid library")
    assert png_encode._installed_encoder.__wrapped__() is None
    path.rename(path.with_name("wuffs.so"))
    assert png_decode._installed_decoder.__wrapped__() is None
