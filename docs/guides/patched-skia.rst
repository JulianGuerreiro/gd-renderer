Installing patched skia-python
==============================

Standard Skia rounds line heights to whole pixels. The rounding error accumulates with each line, which can move text out of alignment. The patched build preserves fractional line heights and lets gd-renderer identify the final line after automatic wrapping.

Install a prebuilt wheel
------------------------

The `prebuilt wheels <https://github.com/JulianGuerreiro/gd-renderer/releases/tag/skia-144.1-gd.1>`__ support CPython 3.12, 3.13 and 3.14 on macOS 11 or later (Apple Silicon) and Linux x86-64 (glibc 2.28 or later). Linux also requires system EGL, available on Ubuntu as ``libegl1``.

In an active virtual environment, the same command works for a fresh installation or an upgrade from standard Skia. The exact version selects the patched wheel.

.. include:: /skia-wheel.inc

.. _skia-uv-project:

Installing in a uv project
--------------------------

To make the patched wheels available whenever uv resolves the project dependencies, the project's ``pyproject.toml`` needs the following setting under ``[tool.uv]``.

.. code-block:: toml

   [tool.uv]
   find-links = ["https://julianguerreiro.github.io/gd-renderer/wheels/"]

The following command records the patched version alongside gd-renderer in the project dependencies.

.. code-block:: bash

   uv add gd-renderer "skia-python==144.1+gd.1"

Verify the installation in the project environment with ``uv run gd-render --check``.

Verify the installation
-----------------------

.. code-block:: bash

   gd-render --check

With both patches active, the **Text layout** section shows the following results.

.. code-block:: text

   Line heights    Fractional (19.5 px for a 19.5 px line)
   Line queries    Available

If you see ``Rounded`` or ``Unavailable``, check that the terminal is using the environment where you installed the wheel.

Example
-------

Each timetable row is 19.5 px tall, matching the line height of 13 px DejaVu Sans with a line spacing of 1.5. Standard Skia rounds that height to 20 px. Patched Skia preserves the fractional height.

.. list-table::
   :class: timetable
   :header-rows: 1

   * - Standard Skia · 20 px
     - Patched Skia · 19.5 px
   * - .. image:: /images/spacing/standard.png
          :alt: The times drift below their rows and the bottom of South Pier is cut off.
     - .. image:: /images/spacing/patched.png
          :alt: All twelve times align with their rows and South Pier is fully visible.

Although both versions start at the same position, rounding on the left adds half a pixel per line. After 12 lines, the text block measures **240 px** and extends six pixels beyond the canvas. On the right, the **234 px** block fits exactly.

What the patch changes
----------------------

The :download:`one-line patch </../patches/skia-144.1-line-height.patch>` removes a call to ``round`` in Skia’s ``InternalLineMetrics::height()``. The Python setting ``setApplyRoundingHack(False)`` affects line breaking and widths but leaves this calculation unchanged. This is why changing the Python setting alone cannot preserve fractional line heights.

The :download:`Python bindings patch </../patches/skia-python-144.1-lines.patch>` exposes Skia’s line count and the line containing each character. This lets the renderer measure the ink on the final line after automatic wrapping.

Build on Ubuntu 24.04 (x86-64)
------------------------------

The following commands build Skia from source in the repository root. You’ll need administrator privileges to install the system dependencies, but you can run the build itself as a regular user.

.. code-block:: bash

   sudo apt-get update
   sudo apt-get install -y python3.12-venv python3.12-dev \
     build-essential git patch ninja-build pkg-config \
     libfontconfig1-dev libfreetype-dev libgl-dev libgles-dev libegl-dev \
     libegl1 libexpat1-dev fonts-dejavu-core

In a fresh environment, installing the patched wheel before gd-renderer allows pip to use it to satisfy the Skia dependency.

.. code-block:: bash

   python3.12 -m venv .venv-patched
   source .venv-patched/bin/activate
   bash scripts/build_skia_linux.sh
   python -m pip install .

The :download:`build script </../scripts/build_skia_linux.sh>` checks out `skia-python v144.1 <https://github.com/skia-python/skia-python/tree/v144.1>`__, verifies the skia-python and Skia commits, applies both patches and installs the wheel.
