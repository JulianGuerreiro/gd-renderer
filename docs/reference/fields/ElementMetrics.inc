Elements and canvas edges
-------------------------

``measure_design`` returns ``elements`` in paint order. Each has a zero-based ``index``, optional ``id`` and ``kind`` (text, image or shape). Dataset adapters can convert shapes to images.

.. list-table::
   :class: definitions
   :header-rows: 1

   * - Field
     - Meaning
   * - ``text``
     - :class:`TextMetrics` for a text element or ``None`` for an image or shape.
   * - ``ink_coverage``
     - Fraction of the bounding box painted before clipping. Text uses the local coverage in :class:`TextMetrics`. For shapes and images, divide total alpha by the scaled box area and cap the result at one.
   * - ``ink_canvas_overflow``
     - Fraction of ink outside the canvas. A painted element entirely outside the canvas gives one, while an empty mask gives ``None``.
   * - ``bbox_canvas_overflow``
     - Fraction of the rotated bounding box outside the canvas.
   * - ``bbox_margins``
     - Signed distances from the outermost box edges to the canvas in design pixels. Negative values indicate an overhang.

When rounding the output size drops part of a row or column, contained images and shapes can paint a fractional strip beyond that edge. Measurement ignores that strip. Text retains the full raster coverage because glyphs can extend beyond the box.

Visibility
----------

``element.ink_occlusion`` measures how much of the element’s on-canvas ink is hidden. Each later element removes its opacity times the remaining coverage at each pixel. Sharing a pixel and hiding a pixel are different operations. Two identical half-transparent masks have an overlap IoU of one, while the element in front hides only half the ink of the element behind it.

.. list-table::
   :class: definitions
   :header-rows: 1

   * - Field
     - Meaning
   * - ``ratio``
     - Fraction of on-canvas ink hidden by later elements.
   * - ``visible_ratio``
     - Fraction of on-canvas ink that remains visible.
   * - ``occluders``
     - Maps each covering element’s index to the fraction of original on-canvas ink it hides. The first opaque element gets credit even if another element later covers it.
   * - ``by_text``, ``by_images``, ``by_shapes``
     - Contributions grouped by the kind of element covering the ink.
   * - ``fully_occluded``
     - ``True`` if no on-canvas ink remains visible.

An element with no ink on the canvas has ``ink_occlusion=None``. Both this element and a fully covered element have ``is_invisible=True``.
