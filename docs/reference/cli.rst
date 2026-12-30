Command line
============

gd-renderer includes a command-line tool, ``gd-render``, for rendering saved designs without writing a Python script. It accepts a single JSON file or a directory of designs.

For a single design, the output filename determines the image format. The following commands produce a full-size PNG and a WebP preview where the longest side is at most 480 pixels.

.. code-block:: bash

   gd-render design.json -o design.png
   gd-render design.json -o preview.webp --max-size 480

For a batch export, both paths refer to directories.

.. code-block:: bash

   gd-render ./designs -o ./renders

Each JSON file produces a PNG with the same base name, so ``designs/poster.json`` becomes ``renders/poster.png``. The command skips subdirectories and rejects output names that differ only in case. Existing files with matching names are replaced.

Options
-------

.. program:: gd-render

.. option:: -o PATH, --output PATH

   The output path names a file for a single design or a directory for a batch. Diagnostic commands require neither input nor output paths.

.. option:: --fonts PATH

   Loads fonts from a file or directory. The default is to use system fonts.

.. option:: --strict-fonts

   Stops the render if a requested font family is missing.

.. option:: --crello

   Applies the Crello preset for text wrapping, letter spacing and alignment.

.. option:: --max-size PIXELS

   Limits the longest side to a positive number of pixels without enlarging smaller designs. The value must be an integer.

.. option:: --workers COUNT

   Directory rendering uses one worker by default. On Linux and macOS, ``--workers 4`` processes up to four designs at a time.

.. option:: --check

   Reports the installed versions, measured line height and PNG backends, then exits.

.. option:: -h, --help

   Lists the available arguments and exits.

.. option:: --version

   Prints the installed version and exits.
