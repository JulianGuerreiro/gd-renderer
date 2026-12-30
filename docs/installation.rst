Installation
============

.. warning::

   Faithful rendering of designs with fractional line heights requires a patched Skia build. Standard Skia rounds each line height to a whole pixel, so text can drift out of position over several lines. Before installing gd-renderer, see :doc:`why this happens and how to build patched Skia on Linux </guides/patched-skia>`.

Prerequisites
-------------

gd-renderer requires Python 3.12 or later.

**Ubuntu 24.04 (x86-64)**

On Ubuntu, the prerequisites are Python with virtual environment support, the EGL runtime and a system font.

.. code-block:: bash

   sudo apt-get update
   sudo apt-get install -y python3.12-venv libegl1 fonts-dejavu-core

**macOS (Apple Silicon)**

Python 3.12 is available through the `macOS installer <https://www.python.org/downloads/macos/>`__ or Homebrew.

.. code-block:: bash

   brew install python@3.12

Install from source
-------------------

The following commands clone gd-renderer and install it in a virtual environment.

.. code-block:: bash

   git clone https://github.com/JulianGuerreiro/gd-renderer.git
   cd gd-renderer
   python3.12 -m venv .venv
   source .venv/bin/activate
   python -m pip install .

In a new terminal, ``source .venv/bin/activate`` reactivates the environment from the same directory.

Verify the installation
-----------------------

.. code-block:: bash

   gd-render --check

On a Mac with standard Skia, the output looks like this.

.. code-block:: text

   gd-renderer 0.1.0
   Python 3.12.7 (Darwin arm64)
   skia-python 144.1

   Text layout
     Line heights    Rounded (20 px for a 19.5 px line)
     Line queries    Unavailable

   PNG processing
     Encoding        Skia
     Decoding        Skia

Rounded line heights and Skia PNG processing are the defaults. You can :doc:`render your first design </tutorial/designs>` with these defaults.

Optional features
-----------------

* :doc:`/guides/crello` — The command ``python -m pip install '.[crello]'`` installs the dependencies for loading Crello designs and fonts.
* :doc:`Patched Skia </guides/patched-skia>` — Preserves fractional line heights and identifies the final line of automatically wrapped text for overflow measurements.
* :doc:`/guides/native-acceleration` — Optional PNG codecs can speed up batch processing.
