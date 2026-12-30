Rendering design datasets
=========================

``BatchRenderer`` renders a collection of designs using a common set of available fonts and text layout settings. Each design is saved as a separate image, with its filename corresponding to its index in the dataset. This allows us to match rendered images to their original designs, even when multiple workers finish out of order.

.. container:: batch-grid

   .. image:: /images/batch/000000.png
      :alt: Forest in green and gold
   .. image:: /images/batch/000001.png
      :alt: Coast in navy and coral
   .. image:: /images/batch/000002.png
      :alt: Desert in terracotta and cream
   .. image:: /images/batch/000003.png
      :alt: Mountains in indigo and lavender

Batch rendering
---------------

Each record in the example below supplies a title, two colors and an ID that links the design to its source.

The script starts in an empty working directory. Each row becomes a :class:`~gd_renderer.Design`, and its position in the list determines the output filename. Forest comes first, so its image goes to ``renders/000000.png``.

.. literalinclude:: ../examples/batch.py
   :start-at: from pathlib
   :end-before: # Save the designs

By default, ``BatchRenderer()`` creates its own renderer. If we have already configured fonts or text layout for individual designs, ``BatchRenderer(renderer=renderer)`` reuses those settings.

Since each run replaces files with matching names, separate output directories preserve earlier versions for comparison.

.. tip::

   Once :ref:`FPNGE is installed <install-fpnge>`, the batch renderer and CLI automatically use it for eligible PNGs. The output of ``gd-render --check`` identifies the active encoder.

Load designs on demand
----------------------

Keeping thousands of designs in memory can be expensive, especially if each includes images. Saving the four designs as separate JSON files allows the renderer to load each one as needed.

.. literalinclude:: ../examples/batch.py
   :start-after: # Save the designs
   :end-before: # Load on demand

The renderer uses ``len(dataset)`` to find out how many designs to expect, then calls ``dataset[index]`` when a worker needs a particular design. Between requests, the adapter keeps only the sorted file paths.

.. literalinclude:: ../examples/batch.py
   :start-after: # Load on demand
   :end-before: # Map the outputs

Choose an output resolution
---------------------------

The ``max_size`` parameter limits the longest side of each preview. Here a 600 × 400 design becomes a 300 × 200 preview with a quarter as many pixels to draw and encode. Smaller designs retain their original size. Without ``max_size``, the renderer uses each design’s native resolution.

The order of the sorted paths determines which preview belongs to each source file.

.. literalinclude:: ../examples/batch.py
   :start-after: # Map the outputs

.. code-block:: text
   :class: example-output

   001.json previews/000000.png
   002.json previews/000001.png
   003.json previews/000002.png
   004.json previews/000003.png

Here, ``002.json`` becomes ``previews/000001.png``. Saving this mapping alongside the previews preserves the correspondence if a new file later changes the sort order.

.. tip::

   The command ``gd-render ./designs -o ./renders-by-name`` preserves each filename stem, so ``002.json`` becomes ``002.png``. Both examples read only the top level of the directory.

Render designs in parallel
--------------------------

Each worker processes a different design, but starting extra processes takes time. For a small dataset like this one, a single worker is usually faster.

On Linux and macOS, comparing the same batch with one and four workers gives an initial indication of how much parallel rendering helps. The best worker count depends on the time saved and the memory available.

With the ``JSONDataset`` class defined above, a Python script can render the same designs with four workers.

.. literalinclude:: ../examples/parallel.py
   :start-at: if __name__

.. list-table::
   :header-rows: 1

   * - Platform
     - Worker setup
   * - Linux
     - The default, ``fork``, requires a single-threaded parent. Multithreaded programs can use ``start_method="spawn"``.
   * - macOS
     - Workers use ``spawn``. Each receives a copy of the dataset and reopens the font files.
   * - Windows
     - Only one worker is supported.

Rendering performance
---------------------

The best worker count depends partly on how long each design takes to render. At native resolution, workers spend more time drawing each image, so the cost of starting a process accounts for a smaller share of the total time.

The charts show how much faster each machine rendered the 1,823 designs in the Crello validation split compared with a single worker at the same resolution. Each step along the horizontal axis doubles the worker count.

.. container:: measure-pair

   .. figure:: /images/batch/scaling-mac.svg
      :alt: On the Mac, speedup peaks at 3.0 times with eight workers at 512 px and 4.0 times with ten workers at native resolution.

      **macOS, 10 cores.** Eight workers reduced rendering time from 8.31 to 2.75 seconds at 512 px and from 20.69 to 5.34 seconds at native resolution. Beyond ten workers, rendering took longer.

   .. figure:: /images/batch/scaling-linux.svg
      :alt: On Linux, speedup peaks at 23.4 times with 48 workers at 512 px and 29.1 times with 64 workers at native resolution.

      **Linux, 64 cores.** At 512 px, 48 workers rendered the split in 0.72 seconds. At native resolution, increasing the worker count to 64 brought the time down to 1.62 seconds.

Each timing is the median of three runs with Crello text layout and Wuffs decoding. The :ref:`render benchmark <benchmark-workloads>` includes reading records, drawing each design and starting and stopping workers. It discards each image in memory. For timings that include saving the images, see :ref:`png-export-performance`.
