Reading a dataset report
------------------------

.. list-table::
   :class: definitions
   :header-rows: 1

   * - Attribute or method
     - Purpose
   * - ``reports``
     - One :class:`DesignMetrics` per design in input order. For example, ``results.reports[0].elements`` contains the measurements for the first design’s elements.
   * - ``summary()``
     - Dataset size and average measurements per design.
   * - ``to_csv(path)``
     - Writes one row per design with its index, ID and summary fields.
   * - ``to_json(path)``
     - Saves the dataset summary and detailed reports for individual elements and pairs.

Each design has equal weight in ``summary()``. For example, if one design has one overflowing element out of one and another has zero out of nine, the mean overflow rate is 50%. Counting elements across the dataset gives 10%.

The ``designs`` field counts input designs, while all other counts are averages per design. For an empty dataset, the summary contains only ``designs`` with a value of zero.

Averages generally skip unavailable values. The exception is a word or line check with an unknown result for a painted text element. In that case, the corresponding dataset rate is ``None``.

Both exports omit raster masks.
