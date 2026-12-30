Measurement
===========

``gd_renderer.measure`` reports measurements for a single text element, a complete design or a dataset. A text element can be measured in isolation, but determining how much of it is visible requires the full design, including the canvas and any elements drawn above it.

.. currentmodule:: gd_renderer.measure

.. autosummary::
   :toctree: generated
   :nosignatures:

   measure_text
   measure_design
   measure_dataset
   visualize

Measurement results
-------------------

.. autosummary::
   :toctree: generated
   :nosignatures:

   TextMetrics
   ElementMetrics
   DesignMetrics
   DatasetMetrics

.. code-block:: python

   from gd_renderer import Design, Text
   from gd_renderer.measure import measure_design

   design = Design(320, 180).add(Text(content="Sale", font_size=48))
   report = measure_design(design)
   element = report.elements[0]
   print(element.text.ink_overflow)     # Outside the text box
   print(element.ink_canvas_overflow)   # Outside the canvas

.. code-block:: text
   :class: example-output

   0.0
   0.0

Ink masks and bounding boxes
----------------------------

An **ink mask** records how much each pixel is painted. A fully opaque pixel contributes one, a half-transparent pixel contributes half, and transparent pixels contribute zero. The hole in an “O” contributes nothing, even if another element sits inside it. These measurements use alpha alone, so white text on a white background still has ink.

Names containing ``bbox`` refer to rectangles. An element’s bounding box reserves space for it, while a text element’s ``ink_bbox`` encloses its painted pixels, including the gaps between letters. The ink bounds locate the outer edges of the lettering, while the mask determines coverage and overlap.

Inspect a rendered design
-------------------------

``visualize(design)`` highlights text overflow, off-canvas ink, overlapping text and text hidden by shapes or images. If none of these issues occur, it returns the original render. The ``mode`` argument selects a more detailed view.

.. code-block:: python

   from gd_renderer.measure import visualize

   visualize(design, mode="overflow", elements=[0]).save("fit.png")

.. list-table::
   :header-rows: 1

   * - Mode
     - What to look for
   * - ``"overflow"``
     - Coral shows ink outside a dashed text box.
   * - ``"overlap"``
     - Violet marks the shared ink of any two elements. Each pixel counts at the lower of their two opacities.
   * - ``"occlusion"``
     - Amber stripes reveal ink hidden by later elements. The percentage counts only ink on the canvas.
   * - ``"canvas"``
     - The white edge marks the original canvas. Coral reveals clipped ink in an extended margin.
   * - ``"bounds"``
     - Turquoise marks each element’s bounding box. Gold marks the ink bounds of text.

In ``mode="overflow"``, ``overflow="word"`` highlights entire words outside the left or right edge of the box. For multiline text, ``overflow="line"`` highlights the last line if more than 20% of its ink lies above or below the box. Lavender marks the part within the vertical limits and coral marks the rest. The setting ``overflow="both"`` combines the checks. A label indicates when the renderer cannot isolate the relevant ink.

The selection ``elements=[2]`` focuses the view on the third element in drawing order. Overlap shows every pair involving that element, while occlusion shows what covers it. The other elements still contribute to the measurements.

Annotations and off-canvas margins can make the output larger than ``max_size``. The option ``labels=False`` hides the side panel.

Resolution and datasets
-----------------------

``max_size`` limits the longest side of the raster. When you measure a design, all text masks use the design’s scale. When you measure a text element on its own, its box determines the scale. Distances always use design pixels.

Measurements are most accurate at native resolution because downsampling can affect thin strokes and antialiasing. Rotating a local mask can also change antialiased edges slightly.

Masks use 8-bit alpha and include two font sizes of padding around text to accommodate unusual overhangs. Large masks are painted in tiles at the requested resolution, including the ink outside the canvas. Each full alpha mask still requires one byte per pixel. If a mask exceeds 256 million pixels, reduce ``max_size``.

.. seealso::

   :doc:`/tutorial/measurement` and :doc:`/guides/analysis`.
