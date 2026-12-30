Contributing
============

Set up your environment
-----------------------

An editable installation makes changes to the Python source available immediately. After checking the :doc:`system requirements </installation>`, you can clone the repository and create a development environment in its root directory.

.. code-block:: bash

   git clone https://github.com/JulianGuerreiro/gd-renderer.git
   cd gd-renderer

.. tab-set::

   .. tab-item:: uv
      :sync: uv

      .. code-block:: bash

         uv venv --python 3.12 --seed
         source .venv/bin/activate
         uv pip install -e '.[crello]' pytest build

   .. tab-item:: pip
      :sync: pip

      .. code-block:: bash

         python3.12 -m venv .venv
         source .venv/bin/activate
         python -m pip install -e '.[crello]' pytest build

Run the tests
-------------

With **standard Skia**, the following command excludes tests that require fractional line heights or exact line queries.

.. code-block:: bash

   python -m pytest -m "not patched_skia"

The **patched Skia** build supports the full suite.

.. code-block:: bash

   python -m pytest

The :doc:`native tests </guides/native-acceleration>` need additional compiled libraries. Small, generated designs and fonts allow new tests to run without downloading datasets.

Check the package
-----------------

The command ``python -m build`` creates a source archive and wheel. The **Package** workflow tests standard Skia and skips the checks marked ``patched_skia``.

The pre-release check is a manual run of **Patched Skia** on the release branch in GitHub Actions. The workflow must already be on the default branch. It builds Skia on Ubuntu, checks fractional line heights, line queries and interpreter shutdown, then runs the full suite with the Crello dependencies.

Source map
----------

.. list-table::
   :class: definitions
   :header-rows: 1

   * - Location
     - Responsibility
   * - ``src/gd_renderer/design.py`` and ``elements.py``
     - Designs, elements and text spans
   * - ``io/``
     - Design serialization, image export and atomic file writes
   * - ``rendering/``
     - Single and batch rendering, Skia styles, paragraph layout and drawing elements
   * - ``measure/``
     - Text fit, canvas overflow, overlap, visibility and dataset reports
   * - ``fonts/``
     - Font file registration, inspection and repairs
   * - ``datasets/``
     - Optional Crello adapter, font aliases and manifest loading
   * - ``io/png_*.py`` and top-level ``native/``
     - Optional PNG bindings and their C/C++ sources
   * - ``utils/``
     - Worker scheduling, macOS worker setup and runtime checks
   * - ``cli.py``
     - JSON command line

The ``gd_renderer`` package exports the design model. Renderers, fonts, datasets and measurements are available from their respective packages. The core API works without Hugging Face, Pillow or native accelerators.

Python style
------------

* The project uses Python 3.12 syntax, double quotes, four spaces and a 100-character line length.
* Internal fields follow ``snake_case``, while dataset adapters preserve external names.
* Public signatures include type annotations with built-in generics. Nontrivial APIs have NumPy-style docstrings.
* Comments near the relevant code explain numerical tolerances and performance decisions.
* Rendering and measurement share the same layout logic.

The following commands check formatting, lint and types from the repository root.

.. code-block:: bash

   python -m pip install ruff==0.17.8 pyright==1.1.407
   ruff format --check .
   ruff check .
   pyright

Serial and parallel renders can agree even when both have changed. A before-and-after comparison with the same designs and fonts helps identify these changes. Intentional differences should have a short explanation and a regression test. The same inputs also serve as a basis for :ref:`comparing serial and parallel throughput <benchmark-workloads>`.

Validation and error handling
-----------------------------

Type annotations describe ordinary Python arguments. Models and public options validate constraints that affect layout, numerical stability or native calls at the point where each constraint is defined.

External documents require schema validation as well as checks on file paths and image data. Internal helpers can then rely on those checks. The code uses standard exceptions and catches specific failures only to recover or add context, such as the input filename in a batch.

.. _benchmark-workloads:

Run the benchmarks
------------------

Both commands assume an installed checkout. The first uses generated designs and system fonts, while the second requires the :doc:`Crello dependencies and converted fonts </guides/crello>` and may download several gigabytes.

.. code-block:: bash

   python scripts/benchmark.py --count 10 --repeat 1
   python scripts/benchmark.py --crello --crello-fonts ./crello-fonts \
       --stream --count 1823 --max-size 512 --repeat 3 --workers 1 2 4 8

Replacing ``--max-size 512`` with ``--native`` measures all three workloads at native resolution. On a machine with the optional bridge, a second run with ``GD_RENDERER_PNG_ENCODER=skia`` provides a comparison with Skia. The diagnostics identify the active encoder.

Each operation runs once to warm up before the timed passes. The script reports the median wall time and divides the design count by that median to get throughput.

- **render** draws the designs and discards each raster.
- **png** draws the designs, encodes PNGs and replaces files in a temporary directory.
- **measure** computes reports, including pixel coverage, without exporting them.

For Crello, ``--stream`` converts records on demand, including image decoding in each pass. Without it, the script builds a list of designs before timing. Without ``--crello-fonts``, the renderer uses system fonts with fallback.

Timing starts after dataset setup and initial font registration. Each parallel pass includes worker startup, data transfer and shutdown.

A reproducible comparison records the commit, command, diagnostics, CPU, filesystem and machine load for both runs. The dataset revision, font files and layout settings should stay the same. A separate CLI run on a directory of JSON files includes font setup and loading from disk in the timing.

Build the documentation
-----------------------

The following commands install the documentation tools alongside the editable project and Crello dependencies, then build and serve the documentation from the repository root.

.. code-block:: bash

   python -m pip install -r docs/requirements.txt
   python -m sphinx -W --keep-going -d docs/_build/doctrees docs docs/_build/html
   python -m http.server 8000 --directory docs/_build/html

The local preview is available at ``http://localhost:8000``.

The documentation sources are the reStructuredText files under ``docs/`` and the public docstrings in the Python source. Sphinx regenerates the API pages in ``docs/reference/generated/`` during the build. New public exports belong in the corresponding autosummary list under ``docs/reference/``.

The Documentation workflow checks each push and pull request. Publishing from a public repository requires GitHub Actions as the Pages source. The workflow deploys successful builds from ``main`` on pushes and manual runs. Private repositories only run the build.
