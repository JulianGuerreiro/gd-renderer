Measuring design datasets
=========================

Measuring a collection of designs allows us to describe typical layouts and identify designs that may need closer inspection. For example, we can compare how many text elements each design contains and how often the text extends beyond its bounding box.

Collect measurements
--------------------

With :func:`~gd_renderer.measure.measure_dataset`, we can measure a list of designs or an entire dataset. The resulting report contains the measurements for each design, which allows us to compare designs and inspect individual elements when a measurement stands out.

In the following example, we measure the validation split of Crello v5 using the :ref:`converted fonts <crello-font-setup>` in ``./crello-fonts``. By omitting ``max_size``, we measure each design at its original resolution.

.. literalinclude:: ../examples/analysis.py
   :start-at: from gd_renderer
   :end-before: # Filter

The resulting CSV has one row per design with its index and ID, while the JSON also includes measurements for individual elements. The results below cover all 1,823 designs in the validation split, rendered with the Crello fonts and :doc:`patched Skia <patched-skia>` on macOS.

Dataset statistics
------------------

When comparing layouts across a dataset, we may be interested in how many elements a design typically contains and how many of these are text elements. Since a few designs with a large number of elements can raise the average considerably, it is also useful to look at the median.

With pandas, we can calculate both from the measurements in the CSV file. In the output below, the row labeled ``50%`` gives the median for each column.

.. code-block:: python

   import pandas as pd

   df = pd.read_csv("measurements.csv", index_col="index")
   print(df[["elements", "texts", "text_ink_coverage"]].describe())

.. code-block:: text
   :class: example-output

             elements        texts  text_ink_coverage
   count  1823.000000  1823.000000        1799.000000
   mean     10.659901     4.228195           0.217249
   std       5.763598     3.347679           0.071103
   min       1.000000     0.000000           0.027692
   25%       7.000000     2.000000           0.168106
   50%      10.000000     4.000000           0.214041
   75%      13.000000     5.000000           0.258264
   max      49.000000    37.000000           0.557778

.. container:: measure-pair

   .. figure:: /images/data/elements.svg
      :alt: The most common count is seven elements, found in 186 designs.

      **Elements per design.** The median is 10 elements, though one design has as many as 49.

   .. figure:: /images/data/texts.svg
      :alt: The most common count is two text elements, found in 382 designs.

      **Text elements per design.** The median is 4 text elements. In 24 designs there is no text.

Potential design defects
------------------------

When evaluating a dataset for potential design defects, we can count how many designs contain at least one affected element. For example, a design in which three text elements extend beyond their bounding boxes counts once towards the number of designs with text overflow.

If we are interested in how widespread the issue is within a design, we can also measure the fraction of text elements that overflow. Three overflowing text elements may account for all of the text elements in one design and only a small fraction in another.

.. container:: measurement-example

   .. image:: /images/data/checks.svg
      :alt: Of 1,823 designs, 1,216 have text outside a box, 110 have overlapping text, 35 have invisible elements, 18 have final line overflow, 16 have text off canvas, 15 have fully covered elements and one has word overflow.

   .. container:: measurement-details

      **Potential defects in Crello.** A design can contribute to several bars if it meets more than one condition.

      For example, two text elements may overlap while part of the text also extends beyond the canvas.

We can identify designs in which part of the text falls outside the canvas by checking whether ``text_ink_canvas_overflow_rate`` is greater than zero. Similarly, ``text_ink_overlap_pairs`` gives the number of pairs of text elements that share painted pixels.

.. code-block:: python

   clipped = df[df["text_ink_canvas_overflow_rate"] > 0]
   overlapping = df[df["text_ink_overlap_pairs"] > 0]
   print(len(clipped), len(overlapping))

.. code-block:: text
   :class: example-output

   16 110

Filter designs for review
-------------------------

Text overflow can range from a single stroke extending slightly beyond a bounding box to an entire line falling outside it. When deciding which designs to inspect, we can take the extent of the overflow into account by measuring the fraction of each text element’s ink outside its bounding box.

.. container:: measurement-example

   .. image:: /images/data/threshold.svg
      :alt: Raising the threshold from zero to ten percent reduces the review list from 1,216 designs to 45.

   .. container:: measurement-details

      **Text overflow.** In the Crello validation split, 1,216 designs contain at least one text element with ink outside its bounding box.

      If we only consider text elements with more than 5% of their ink outside the box, this number decreases to 121 designs.

For longer paragraphs, a short final line may account for less than 5% of the ink even if it falls entirely outside the bounding box. To include these cases, we can also check for vertical line overflow, which occurs when more than 20% of the last line’s ink lies above or below the box in multiline text.

The example below combines these two checks with horizontal word overflow, which occurs when an entire word falls to the left or right of the bounding box.

.. literalinclude:: ../examples/analysis.py
   :start-after: # Filter

.. code-block:: text
   :class: example-output

   125 0

Together, the three checks identify **125 designs** for review. The second number tells us how many designs had an unavailable word or line measurement. In this case, both measurements were available for every design with painted text.
