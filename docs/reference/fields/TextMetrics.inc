Local coordinates
-----------------

``measure_text`` measures a text element in its local coordinates before rotation, clipping or occlusion. The origin is the top left of the resolved box. You can also access these measurements through ``report.elements[i].text``.

.. list-table::
   :class: definitions
   :header-rows: 1

   * - Field
     - Meaning
   * - ``ink_coverage``
     - Ink inside the box divided by box area. Empty text has zero coverage.
   * - ``ink_overflow``
     - Ink outside the box divided by all the element’s ink. A value of 0.1 means 10% falls outside. Empty masks give ``None``.
   * - ``horizontal_word_overflow``
     - ``True`` if a whole word has ink but none of it touches the horizontal extent of the box. A word ends at whitespace, even if it spans several styles.
   * - ``overflowing_words``
     - Pairs of start and end offsets for those words. The slice ``element.text[start:end]`` retrieves the original text, excluding the end offset.
   * - ``vertical_line_overflow``
     - ``True`` for multiline text when more than 20% of the final line’s ink falls above or below the box.
   * - ``last_line_ink_overflow``
     - Fraction of the final line’s ink outside vertically. Single lines and blank final lines score zero on painted elements.
   * - ``line_breaks``
     - Original Python string offsets of the first non-whitespace character on each subsequent nonblank line. Blank lines still contribute to ``line_count``.
   * - ``ink_bbox``
     - Local left, top, right and bottom coordinates in design pixels, with width and height properties. Empty masks give ``None``.
   * - ``bbox_width``, ``bbox_height``
     - Bounding box dimensions after automatic sizing.
   * - ``intrinsic_width``
     - Width in design pixels required without automatic wrapping.
   * - ``line_count``
     - Physical line count. With standard Skia, gd-renderer estimates the count from paragraph height and spacing, which can lead to an undercount when font sizes vary.
   * - ``missing_fonts``
     - Unavailable requested families.
   * - ``missing_glyphs``
     - Distinct characters without font coverage after checking fallback. This does not verify shaped sequences. Strict font handling raises an error for either missing families or uncovered characters.

An empty tuple means no matching words or breaks. The directional ink checks return ``None`` for an empty mask or when the relevant ink cannot be isolated reliably. With standard Skia, the renderer can also return ``None`` for automatic line breaks and final-line measurements. The :doc:`patched build </guides/patched-skia>` supports exact line queries.

If the box ends partway through a pixel, the measurement splits that pixel’s alpha in proportion to the area on each side.
