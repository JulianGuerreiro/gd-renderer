Measuring designs
=================

While rendering a design produces an image, measuring quantifies several aspects of the design, such as how much space each element occupies, where elements overlap and how much of each element remains visible.

These measurements can help evaluate a layout and identify potential defects. For example, when comparing several versions of a design, you might want to know whether a longer headline still fits in its text box or how much of it an image obscures. Across a collection of designs, the same checks can help narrow down which ones need a closer look.

An overlap may be intentional, as when a title sits over a photograph. In the invitation below, however, the title wraps onto a second line and overlaps the date. The circle also hides part of the venue name.

We refer to the pixels occupied by the rendered letters as *ink*. The ink typically covers only part of the text bounding box, leaving empty space between and around the letters. Where the title and date overlap, only pixels covered by both sets of letters count towards the overlap.

.. container:: measure-pair

   .. figure:: /images/measure/invitation.png
      :alt: Summer Sessions runs into Friday and a circle covers part of Hall.

      **Rendered design.** The date is hard to read and the venue name looks incomplete.

   .. figure:: /images/measure/inspect-overflow.png
      :alt: The coral letters of Sessions sit below a dashed rectangle around Summer.

      **Text overflow.** The entire second line falls outside the dashed outline representing the text bounding box.

.. container:: measure-pair

   .. figure:: /images/measure/inspect-overlap.png
      :alt: Violet marks a thin strip where the title and date share pixels.

      **Ink overlap.** The violet areas highlight the pixels shared by both the title and the date. Gaps between letters do not count towards the overlap.

   .. figure:: /images/measure/inspect-occlusion.png
      :alt: Amber stripes reveal the letters hidden behind the circle.

      **Occlusion.** The stripes reveal the part of “Hall” that the circle hides. Drawing order determines which element loses visibility.

The renderer draws elements in list order, so the circle can cover any of the three text elements.

.. literalinclude:: ../examples/measurement.py
   :start-after: # Invitation
   :end-before: # Inspect

:func:`~gd_renderer.measure.visualize` allows us to visually inspect potential issues in the rendered image.

.. literalinclude:: ../examples/measurement.py
   :start-after: # Inspect
   :end-before: # Focus

.. figure:: /images/measure/inspection.png
   :alt: The title has 53.5% of its ink outside its box, shares 2226 square pixels with the date and the venue has 13.2% hidden.

   **Overview.** Potential issues are detailed on the right side connected by a line to the corresponding element in the image.

.. list-table::
   :header-rows: 1

   * - What do you want to check?
     - Function
   * - Where does the problem appear?
     - :func:`~gd_renderer.measure.visualize`
   * - Will a title fit?
     - :func:`~gd_renderer.measure.measure_text`
   * - Which elements interfere with each other?
     - :func:`~gd_renderer.measure.measure_design`
   * - How often does a condition occur across the dataset?
     - :func:`~gd_renderer.measure.measure_dataset`

Text boxes and ink
------------------
There are different ways to measure text. The bounding box of a text element is usually provided by the design and determines how text is positioned during rendering. The ink mask is a pixel-level representation of the painted letters, while the ink bounds are the smallest rectangle around the painted letters. The ink bounds tend to be smaller and tighter than the text box, when there is no overflow. However, in some cases, the difference between the two can be significant. For example, when letters lean outside their box or have thick strokes or shadows, the ink bounds can be larger than the text box.

.. container:: type-comparison

   .. figure:: /images/measure/box.png
      :alt: A turquoise rectangle reserves extra space around Tides.

      **Text box.** The space reserved for the text that also determines its position within the design.

   .. figure:: /images/measure/mask.png
      :alt: Only the strokes of Tides are highlighted against the dark background.

      **Ink mask.** Only the painted pixels of each letter count. For example, the hole in the “d” stays empty.

   .. figure:: /images/measure/ink.png
      :alt: A gold rectangle touches the outermost painted pixels of Tides.

      **Ink bounds.** The tightest rectangle that contains all the ink.

Text overflow
-------------

Text overflow occurs when part of the rendered text extends beyond the bounding box of a text element. Depending on the font, individual letters may extend slightly beyond the edge of the box even when the text fits on a single line. If the text wraps onto an additional line, however, entire words may fall outside the box and overlap other elements in the design.

With :func:`~gd_renderer.measure.measure_text`, we can measure how much of the text falls outside its bounding box (``ink_overflow``) and how much of the bounding box is covered by the text (``ink_coverage``).

For example, the title “Summer Sessions” in the invitation has a bounding box that is 700 px wide and 140 px high.

.. literalinclude:: ../examples/measurement.py
   :start-after: # Fit
   :end-before: # Highlight

.. code-block:: text
   :class: example-output

   2 lines
   53.5% of the lettering outside the box
   16.6% of the box filled

With the font used here, the title wraps onto two lines and **53.5% of its ink falls outside the bounding box**. The ink that remains inside covers **16.6% of the bounding box**. These percentages refer to different areas, so they do not add up to 100%.

.. container:: measurement-example

   .. image:: /images/measure/overflow.png
      :alt: The gold ink bounds of Tides extend to the right of the red box.

   .. container:: measurement-details

      **What if one word is too wide?**

      By default, the renderer keeps individual words together. If a word is wider than its bounding box, increasing the height of the box alone will therefore have no effect. In the example, “Tides” would fit in a wider box or could wrap onto a second line with a layout that :doc:`allows breaks inside words <fonts>`.

      The position of the rightmost edge of the ink relative to the left edge of the box is given by ``fit.ink_bbox.right``. For text with visible ink, we can compare this value with the width of the box (``fit.bbox_width``) to determine whether the text extends beyond its right edge.

When evaluating a design, we may only be interested in cases where the overflow affects a substantial part of the text. Two additional measurements allow us to distinguish these cases from small overhangs.

* **Horizontal word overflow** (``fit.horizontal_word_overflow``) occurs when all the ink of at least one word lies to the left or right of the bounding box. A word consists of consecutive characters separated from other words by whitespace, regardless of changes in style. Since part of “Tides” still lies inside the box, it does not count as word overflow.
* **Vertical line overflow** (``fit.vertical_line_overflow``) occurs in multiline text when more than 20% of the ink of the last line lies above or below the bounding box. The fraction of that line’s ink outside the box is given by ``fit.last_line_ink_overflow``.

We can visualize either type of overflow individually or combine them using ``overflow="both"``.

.. literalinclude:: ../examples/measurement.py
   :start-after: # Highlight
   :end-before: # Locate

.. container:: measure-pair

   .. figure:: /images/measure/overflow-word.png
      :alt: Sea starts inside the dashed text box. The entire word mist sits to its right in coral.

      **Word overflow.** With wrapping disabled, “mist” falls entirely outside the box. The ``overflow="word"`` option highlights only words that fall entirely outside the box horizontally.

   .. figure:: /images/measure/overflow-line.png
      :alt: Sea fits on the first line. The top of mist is lavender inside the box and the rest is coral below it.

      **Line overflow.** The box is too short for the second line. Lavender shows what fits and coral shows what falls outside. This view uses ``overflow="line"``.

To identify which words fall outside the bounding box or where the renderer breaks a line, we can use ``fit.overflowing_words`` and ``fit.line_breaks``. Both refer to character positions in the original text.

.. literalinclude:: ../examples/measurement.py
   :start-after: # Locate
   :end-before: # Fix

.. code-block:: text
   :class: example-output

   Next line starts with Sessions

With patched Skia and the fonts used here, ``fit.line_breaks`` is ``(7,)`` for our invitation example. Since character positions start at zero, index ``7`` refers to the eighth character in “Summer Sessions”, the “S” in “Sessions”. Both words fit horizontally, but the entire second line falls below the bounding box, so ``fit.last_line_ink_overflow`` is ``1.0``.

Increasing the width of a text box can also resolve vertical overflow if it reduces the number of lines. For example, increasing the width of the invitation title from 700 to 1040 px allows both words to fit on a single line.

.. literalinclude:: ../examples/measurement.py
   :start-after: # Fix
   :end-before: # Overlap

.. code-block:: text
   :class: example-output

   0.0

Text overlap
------------

Text overlap occurs when the letters of two text elements occupy some of the same pixels. This can make the text difficult to read even when both elements fit within their respective bounding boxes.

Since a text bounding box also includes the empty space around and between letters, two bounding boxes can overlap without the text itself overlapping. In the examples below, only the vertical position of the second word changes.

.. container:: measure-pair

   .. figure:: /images/measure/separate.png
      :alt: Two turquoise boxes intersect in the gap between the words.

      **Boxes overlap.** The letters are still separate.

   .. figure:: /images/measure/overlap.png
      :alt: The second word sits higher and covers part of the first.

      **Letters overlap.** Some pixels belong to both words.

For a given design, :func:`~gd_renderer.measure.measure_design` returns a report that includes all pairs of elements with overlapping ink (``report.ink_overlap``). If we are interested in how much of the invitation title overlaps the date, we can restrict the measurement to pairs of text elements.

.. literalinclude:: ../examples/measurement.py
   :start-after: # Overlap
   :end-before: # Clip

.. code-block:: text
   :class: example-output

   0 1 2226.44 px²

Each row gives the indices of the two elements in drawing order, starting at zero, followed by the area of their overlap in square design pixels. In the invitation, the title and date correspond to elements 0 and 1.

Canvas overflow
---------------

Canvas overflow describes how much of an element extends beyond the edges of the design. Only the part inside the canvas appears in the rendered image. While cropping a decorative shape may be intentional, cutting off even a small part of a line of text can make it difficult to read.

We can measure the fraction of the element’s bounding box outside the canvas (``bbox_canvas_overflow``) or the fraction of its ink outside the canvas (``ink_canvas_overflow``). The distinction is particularly useful for irregular shapes and images with transparent backgrounds, where much of the bounding box may be empty.

For example, moving the circle in the invitation to the right places its left edge at 930 px. With a diameter of 360 px, the circle now extends beyond the 1200 px wide canvas.

.. literalinclude:: ../examples/measurement.py
   :start-after: # Clip
   :end-before: # Hidden

.. code-block:: text
   :class: example-output

   Right margin: -90 px
   Outside the canvas: 25.0% of the box
   Outside the canvas: 19.5% of the ink

.. container:: measurement-example

   .. image:: /images/measure/canvas.png
      :alt: The canvas cuts off a quarter of the circle’s square box on the right.

   .. container:: measurement-details

      **How much gets cut off?**

      The right margin is **−90 px**. A negative margin tells you how far the box extends beyond the canvas.

      The canvas cuts off **25%** of the square box but only **19.5%** of the circle because the missing strip includes empty corners. The report gives these fractions as ``0.25`` and approximately ``0.195``.

.. figure:: /images/measure/inspect-canvas.png
   :alt: A white line marks the right edge of the canvas and coral reveals the missing segment of the circle.

   **Canvas overflow.** The inspection extends the image so you can see the missing ink beyond the white edge.

For a logo with transparent margins, a negative bounding box margin can therefore coincide with an ``ink_canvas_overflow`` of zero. In this case, the entire logo remains on the canvas.

Occlusion
---------

Occlusion describes how much of an element is hidden by other elements in the design. While the area of overlap between two elements is the same regardless of their drawing order, the order determines which of the two is obscured. The opacity of the element drawn on top determines how much of the underlying element remains visible.

The ``ink_occlusion`` measurement refers to the fraction of an element’s ink inside the canvas that is hidden. Fully transparent elements and elements entirely outside the canvas have no occlusion measurement.

For example, we can use the report returned by ``measure_design(design)`` to determine how much of the venue name (element 2) in the invitation is hidden and which elements cover it.

.. literalinclude:: ../examples/measurement.py
   :start-after: # Hidden

.. code-block:: text
   :class: example-output

   13.2% hidden
   Element 3 hides 13.2%

The circle hides about 13% of the venue’s lettering. Its index in the design, ``3``, identifies it in ``cover.occluders``.

.. container:: measurement-example

   .. image:: /images/measure/occlusion.png
      :alt: A translucent teal rectangle covers the right half of a disk. A solid yellow rectangle covers its bottom half.

   .. container:: measurement-details

      **What if two shapes cover the same area?**

      The teal rectangle covers half the disk at half opacity, hiding about a quarter of the disk. The yellow rectangle hides everything still visible in the bottom half.

      The shared area counts only once. In total, **62.5%** of the disk is hidden and **37.5%** remains visible.

.. seealso::

   :doc:`/reference/measure` and :doc:`/guides/analysis`.
