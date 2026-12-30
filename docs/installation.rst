Installation
============

gd-renderer is available on `PyPI <https://pypi.org/project/gd-renderer/>`__. The standard installation uses Skia from PyPI and works well for designs with single-line text or no text.

.. warning::

   For designs with **multiline text**, we strongly recommend `installing patched Skia <Improved text layout_>`_. Standard Skia rounds fractional line heights to whole pixels. The rounding error accumulates with each line, which can shift text out of alignment and affect overflow measurements.

System requirements
-------------------

.. list-table::
   :header-rows: 1

   * - Platform
     - Requirements
   * - Linux (x86-64)
     - Python 3.12 or later, EGL and a system font
   * - macOS (Apple Silicon)
     - Python 3.12 or later

On Ubuntu 24.04, the following packages provide the system libraries and fonts.

.. code-block:: bash

   sudo apt-get update
   sudo apt-get install -y libegl1 fonts-dejavu-core

Installing gd-renderer
----------------------

The following commands create a virtual environment and install gd-renderer. In an existing `uv <https://docs.astral.sh/uv/>`__ project, a single ``uv add gd-renderer`` is enough.

.. tab-set::

   .. tab-item:: uv
      :sync: uv

      .. code-block:: bash

         uv venv --python 3.12 --seed
         source .venv/bin/activate
         uv pip install gd-renderer

   .. tab-item:: pip
      :sync: pip

      On Ubuntu 24.04, the ``python3.12-venv`` package provides virtual environment support. On macOS, Python 3.12 is available through `Homebrew <https://formulae.brew.sh/formula/python@3.12>`__ or the `Python installer <https://www.python.org/downloads/macos/>`__.

      .. code-block:: bash

         python3.12 -m venv .venv
         source .venv/bin/activate
         python -m pip install gd-renderer

In a new terminal, ``source .venv/bin/activate`` reactivates the environment from the same directory.

Improved text layout
--------------------

The patched build preserves fractional line heights and provides exact line queries. Without these queries, line breaks and vertical overflow may be unknown for automatically wrapped text.

Prebuilt wheels are available for CPython 3.12–3.14 on Linux x86-64 (glibc 2.28 or later) and macOS 11 or later (Apple Silicon).

In an active virtual environment, the following command replaces standard Skia.

.. include:: skia-wheel.inc

For uv projects, see :ref:`skia-uv-project`. The :doc:`patched Skia guide </guides/patched-skia>` also illustrates how rounding affects text placement.

Optional features
-----------------

.. list-table::
   :header-rows: 1

   * - Feature
     - Purpose
   * - :doc:`Crello support </guides/crello>`
     - Load designs and fonts from the Crello dataset.
   * - :doc:`Native PNG acceleration </guides/native-acceleration>`
     - Speed up PNG decoding and encoding during batch processing.

Verifying the installation
--------------------------

The following command reports which features are active in your environment.

.. code-block:: bash

   gd-render --check

In a uv project, the equivalent command is ``uv run gd-render --check``.

.. list-table::
   :header-rows: 1

   * - Diagnostic
     - Standard
     - With optional extensions
   * - Line heights
     - Rounded
     - Fractional
   * - Line queries
     - Unavailable
     - Available
   * - PNG encoding
     - Skia
     - FPNGE
   * - PNG decoding
     - Skia
     - Wuffs

You can :doc:`render your first design </tutorial/designs>` with the standard installation. For an editable installation from source, see :doc:`/development`.
