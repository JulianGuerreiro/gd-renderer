Reading a report
----------------

``id`` preserves the design identifier, if supplied. The entry ``report.elements[i]`` contains the :class:`ElementMetrics` for element ``i``, with the backmost element at index zero.

Overlap
-------

``report.ink_overlap`` includes every pair sharing painted pixels on the canvas. At each pixel the intersection is the smaller of the two alpha values. Each pair uses the original masks, even if a third element hides both. ``report.bbox_overlap`` compares rotated bounding boxes before canvas clipping.

.. code-block:: python

   text_pairs = report.overlaps("text", "text")
   logos_and_labels = report.overlaps("image", "text")
   reserved_space = report.overlaps("image", "text", source="bbox")

You can request the element kinds in either order. The ``first`` and ``second`` indices always follow paint order, and an empty tuple means no pairs matched.

.. list-table::
   :class: definitions
   :header-rows: 1

   * - Field
     - Meaning
   * - ``area``
     - Intersection in square design pixels.
   * - ``iou``
     - Intersection divided by the union.
   * - ``iomin``
     - Intersection divided by the smaller area. A small label entirely inside a large image can have an ``iomin`` of one and a low ``iou``.

For the share of ink hidden by later elements, see :class:`ElementMetrics`.

Design summaries
----------------

``report.text_ink_overflow``, ``report.ink_occlusion`` and ``report.text_ink_occlusion`` each provide a distribution. Canvas overflow is grouped by element type, as in ``report.ink_canvas_overflow.images`` or ``report.bbox_canvas_overflow.text``. Both also support ``shapes``.

.. list-table::
   :class: definitions
   :header-rows: 1

   * - Field
     - Meaning
   * - ``count``
     - Number of elements with an available measurement.
   * - ``affected``
     - Number of elements with a positive value. Even faint edge pixels can qualify.
   * - ``rate``
     - Fraction of measured elements affected, or ``None`` for an empty group.
   * - ``mean``
     - Average of the measured fractions, including zeros, or ``None`` for an empty group.

The stricter checks are available as ``report.text_horizontal_word_overflow`` and ``report.text_vertical_line_overflow``. Each counts painted text elements once, even if several words overflow. The fields ``count``, ``affected`` and ``rate`` give the number checked, the number flagged and the fraction flagged, respectively. If any painted element has an unknown result, ``affected`` and ``rate`` are both ``None``. With no painted elements the counts are zero and the rate is ``None``.

``report.summary()`` includes element counts, overlap pair counts, text coverage, overflow, occlusion and rates of missing fonts and invisible or fully covered elements. ``ink_overlap_pairs`` counts all pairs, while ``text_ink_overlap_pairs`` counts text against text. The fully covered rate excludes elements without on-canvas ink. The invisible rate includes every element.
