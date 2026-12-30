Native acceleration
===================

Skia handles PNG input and output by default. For large batches, you can use alternative PNG codecs to reduce the time spent reading image elements or writing rendered designs.

.. list-table::
   :header-rows: 1

   * - Component
     - Purpose
     - Activation
   * - FPNGE
     - Saves PNGs from batch renders and the command line
     - Automatic after installation
   * - Wuffs
     - Reads PNGs in JSON designs, Crello and custom datasets
     - Automatic after installation

.. _png-export-performance:

PNG export performance
----------------------

PNG encoding can take longer than drawing the design, particularly at high resolutions. In this example, ``BatchRenderer`` rendered all 1,823 designs in the Crello validation split and saved each one as a PNG in a new directory on local storage.

.. list-table::
   :header-rows: 1

   * - Platform
     - Resolution
     - Skia
     - FPNGE + Wuffs
     - Speedup
   * - Apple M4
     - 512 px
     - 8.87 s
     - 3.16 s
     - 2.8×
   * - Apple M4
     - Native
     - 39.65 s
     - 6.42 s
     - 6.2×
   * - Dual AMD EPYC 7513
     - 512 px
     - 2.30 s
     - 0.75 s
     - 3.1×
   * - Dual AMD EPYC 7513
     - Native
     - 9.41 s
     - 1.96 s
     - 4.8×

The times are medians of three runs with eight workers on macOS and 48 on Linux. Both configurations used the same Crello fonts and layout settings with fractional line heights. At 512 px, ``max_size`` limits the longest side of each image.

FPNGE accounted for most of the time saved. Its lossless PNGs took up about 14% more space at 512 px and 16% more at native resolution. Wuffs made little difference on the Mac. On Linux at 512 px, adding Wuffs to FPNGE reduced export time from 1.00 to 0.75 seconds.

Supported platforms
-------------------

Both codecs work with standard and patched Skia. The build requires Git and compilers for C and C++17. The commands below assume that the current directory is the repository root and that the virtual environment containing gd-renderer is active.

* **macOS on Apple Silicon** — The Xcode Command Line Tools provide the compilers. The build uses :download:`an include patch </../patches/fpnge-sse2neon.patch>` and `sse2neon <https://github.com/DLTcollab/sse2neon>`__ to translate SSE instructions to NEON.
* **Linux on x86-64** — The CPU must support SSE4.1. Optional libdeflate support requires ``pkg-config`` and ``libdeflate-dev`` at build time.

The build script downloads pinned source revisions and installs the libraries in ``$VIRTUAL_ENV/lib/gd_renderer/``. Each environment needs its own build, and running Python sessions need a restart to detect the libraries. Skia remains available on other platforms.

.. _install-fpnge:

Install the PNG encoder
-----------------------

The following command installs only `FPNGE <https://github.com/veluca93/fpnge>`__. The combined build in the next section includes both FPNGE and Wuffs.

.. code-block:: bash

   bash scripts/build_codecs.sh

``BatchRenderer`` and ``gd-render`` automatically use FPNGE for eligible PNGs, falling back to Skia for images with color profiles and other unsupported inputs. Compression and file size can vary between encoders. JSON assets, WebP exports and direct calls to ``skia.Image.save`` keep their usual encoders.

Enable the PNG decoder
----------------------

The combined build installs both Wuffs and FPNGE.

.. code-block:: bash

   bash scripts/build_codecs.sh --decoder

Once installed, Wuffs decodes eligible PNGs in Crello records and JSON designs, including those rendered from the command line. Skia handles other formats and unsupported PNGs, including animated and 16-bit images.

For a custom dataset, :func:`~gd_renderer.io.load_image` accepts either a file path or encoded image bytes. For example, a dataset that stores each photograph in a separate file can load it when a design is requested.

.. code-block:: python

   from gd_renderer import Image
   from gd_renderer.io import load_image

   photo = load_image("photo.png")
   element = Image(x=0, y=0, image=photo)

If a dataset already supplies decoded images, there is no decoding step to accelerate. Calls to ``skia.Image.open()`` continue to use Skia.

Verify the installation
-----------------------

.. code-block:: bash

   gd-render --check
   python -m pip install pytest
   python -m pytest -q -rs tests/test_png.py

With both libraries active, the report shows ``FPNGE (Skia fallback)`` under **Encoding** and ``Wuffs (Skia fallback)`` under **Decoding**.

Compare codecs
--------------

Either codec can be disabled independently. Unsetting the corresponding variable restores automatic selection.

.. code-block:: bash

   export GD_RENDERER_PNG_ENCODER=skia
   export GD_RENDERER_PNG_DECODER=skia
   gd-render --check
   # Run your batch here.
   unset GD_RENDERER_PNG_ENCODER GD_RENDERER_PNG_DECODER

For tests only, ``GD_PNG_ENCODER`` and ``GD_PNG_DECODER`` can point to specific library files.
