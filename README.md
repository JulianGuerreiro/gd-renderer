# gd-renderer

![gd-renderer — Render and measure designs in Python](docs/images/banner.png)

**gd-renderer** is a Python library for creating, rendering and measuring graphic designs. Each design consists of editable text, images and shapes. You can save it as JSON or render it with Skia as a PNG or WebP image.

| [Render](#quick-start) | [Measure](#measure-a-design) | [Edit](#edit-a-design) |
| --- | --- | --- |
| ![Night Signals concert poster](docs/images/poster.png) | ![Text bounds and the percentage of the circle hidden by the title](docs/images/analysis.png) | ![Day Signals matinee poster](docs/images/matinee.png) |
| Export designs as PNG or WebP images. | Identify overflow, overlap and hidden elements. | Change the content and position of individual elements. |

## Features

Parallel rendering and consistent pixel-based measurements make gd-renderer particularly well suited to rendering large numbers of designs during training and evaluating generated designs.

- **Dataset support** — Work with a list of designs, a custom dataset or the built-in [Crello adapter](https://julianguerreiro.github.io/gd-renderer/guides/crello.html).
- **Batch processing** — Render and measure datasets in parallel on Linux and macOS, loading designs on demand.
- **Evaluation** — Inspect individual designs with visual overlays, export one row per design to CSV or save detailed measurements as JSON.
- **PNG acceleration** — Use Wuffs for decoding and FPNGE for encoding, with automatic Skia fallback.
- **Text layout** — Combine styled text spans, custom fonts and configurable line wrapping.
- **Design files** — Save editable JSON with embedded images or share image assets across designs.

The Crello benchmarks show how [worker count affects rendering time](https://julianguerreiro.github.io/gd-renderer/guides/batch.html#rendering-performance) and how much [Wuffs and FPNGE speed up PNG export](https://julianguerreiro.github.io/gd-renderer/guides/native-acceleration.html#png-export-performance).

## Installation

gd-renderer requires Python 3.12 or later. The [installation guide](https://julianguerreiro.github.io/gd-renderer/installation.html) covers system dependencies and virtual environment setup. The following commands install gd-renderer from source.

```bash
git clone https://github.com/JulianGuerreiro/gd-renderer.git
cd gd-renderer
python -m pip install .
```

For [Crello](https://julianguerreiro.github.io/gd-renderer/guides/crello.html) support, the following command includes the optional dataset dependencies.

```bash
python -m pip install '.[crello]'
```

> [!WARNING]
> Standard Skia rounds fractional line heights to whole pixels. It can also leave line breaks and vertical overflow unknown for automatically wrapped text. For fractional line heights and exact line queries, see [Building patched skia-python](https://julianguerreiro.github.io/gd-renderer/guides/patched-skia.html).

## Quick start

### Render a design

The example below places a title over a circle and saves both the rendered image and the editable design.

```python
from gd_renderer import Design, Ellipse, Text
from gd_renderer.rendering import Renderer

design = Design(
    width=640,
    height=320,
    background="#102E35",
    elements=[
        Ellipse(x=370, y=40, width=240, height=240, color="#F4775D"),
        Text(
            x=36,
            y=122,
            content="Night Signals",
            font_size=64,
            weight=700,
            color="#FFF6E4",
        ),
    ],
)
Renderer().render(design).save("design.png")
design.save("design.json")
```

### Measure a design

How much of the circle does the title cover? The circle is the first element, so its measurements are in `report.elements[0]`.

```python
from gd_renderer.measure import measure_design

report = measure_design(design)
circle = report.elements[0]
print(f"The title covers {circle.ink_occlusion.ratio:.1%} of the circle.")
```

With the system font used for the images below, the example prints the following result.

```text
The title covers 3.9% of the circle.
```

The percentage can vary with the font because the measurement counts only the pixels covered by the letters.

### Edit a design

Changing the title creates a second design while preserving the original.

```python
edited = design.update_element(1, content="Day Signals")
Renderer().render(edited).save("edited.png")
```

| Original | Edited |
| --- | --- |
| ![Night Signals over a coral circle](docs/images/quick-start/original.png) | ![Day Signals over the same circle](docs/images/quick-start/edited.png) |

### Render and measure a dataset

A list of designs is enough to get started. The same code works with a dataset that loads designs by index.

```python
from gd_renderer.measure import measure_dataset
from gd_renderer.rendering import BatchRenderer

designs = [design, edited]
BatchRenderer().render(designs, "renders")
results = measure_dataset(designs)
results.to_csv("measurements.csv")
```

The first row of measurements has index `0` and corresponds to `renders/000000.png`. For larger datasets, both `BatchRenderer` and `measure_dataset` accept a `workers` argument. Using the same fonts, layout settings and measurement resolution across runs makes the results easier to compare.

## Documentation

- [Creating and editing designs](https://julianguerreiro.github.io/gd-renderer/tutorial/designs.html) · [Fonts and text layout](https://julianguerreiro.github.io/gd-renderer/tutorial/fonts.html) · [Measuring designs](https://julianguerreiro.github.io/gd-renderer/tutorial/measurement.html)
- [Rendering design datasets](https://julianguerreiro.github.io/gd-renderer/guides/batch.html) · [Measuring design datasets](https://julianguerreiro.github.io/gd-renderer/guides/analysis.html) · [Native acceleration](https://julianguerreiro.github.io/gd-renderer/guides/native-acceleration.html)
- [Command line](https://julianguerreiro.github.io/gd-renderer/reference/cli.html) · [Building the documentation and API reference](https://julianguerreiro.github.io/gd-renderer/development.html#build-the-documentation)

## Contributing

See the [contributing guide](https://julianguerreiro.github.io/gd-renderer/development.html) for the project layout and test instructions.

## Citation

If you use gd-renderer in your research, please cite this repository. Include the version or commit you used so others can reproduce your results. Citation metadata is available in [CITATION.cff](CITATION.cff).

```bibtex
@misc{guerreiro2026gdrenderer,
  author = {Andrade Guerreiro, Julian Jorge},
  title  = {{gd-renderer}: A Python library for rendering and measuring graphic designs},
  year   = {2026},
  url    = {https://github.com/JulianGuerreiro/gd-renderer},
  note   = {GitHub repository, version 0.1.0}
}
```

## Acknowledgements

gd-renderer grew out of cr-renderer, the Crello renderer from CyberAgent AI Lab’s [OpenCOLE project](https://github.com/CyberAgentAILab/OpenCOLE). We drew on cr-renderer’s document format and color parsing, and our Crello font aliases follow its font mapping.

Please also consider citing the [OpenCOLE paper](https://openaccess.thecvf.com/content/CVPR2024W/GDUG/papers/Inoue_OpenCOLE_Towards_Reproducible_Automatic_Graphic_Design_Generation_CVPRW_2024_paper.pdf).

```bibtex
@inproceedings{inoue2024opencole,
  title     = {{OpenCOLE: Towards Reproducible Automatic Graphic Design Generation}},
  author    = {Naoto Inoue and Kento Masui and Wataru Shimoda and Kota Yamaguchi},
  booktitle = {Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition Workshops (CVPRW)},
  year      = {2024}
}
```

## License

[Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.
