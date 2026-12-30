Using Crello
============

Crello is a dataset of layered graphic design templates. The ``Crello`` adapter converts each template into a gd-renderer design as you access it, so you can work with individual elements or process a whole dataset split.

.. warning::

   We **strongly recommend** :doc:`installing patched Skia <patched-skia>` for Crello designs. Standard Skia rounds fractional line heights to whole pixels. In multiline text, the rounding error accumulates and can shift the last lines out of place, affecting both the rendered design and text overflow measurements.

   Installing the ``crello`` extra alone does not install patched Skia.

Install the adapter
-------------------

The ``crello`` extra includes the dependencies for the `Crello v5 dataset <https://huggingface.co/datasets/cyberagent/crello/tree/5.0.0>`__. In a uv project, you can add it with ``uv add "gd-renderer[crello]"``. In an active virtual environment, the installation command depends on your package manager.

.. tab-set::

   .. tab-item:: uv
      :sync: uv

      .. code-block:: bash

         uv pip install "gd-renderer[crello]"

   .. tab-item:: pip
      :sync: pip

      .. code-block:: bash

         python -m pip install "gd-renderer[crello]"

The first dataset request can download several gigabytes, even for a small slice. Review the `dataset terms <https://huggingface.co/datasets/cyberagent/crello#licensing-information>`__ before working with the designs.

.. _crello-font-setup:

Prepare the fonts
-----------------

The :download:`conversion script </../scripts/convert_crello_fonts.py>` takes the downloaded `Crello v5 font archive <https://huggingface.co/datasets/cyberagent/crello/blob/5.0.0/resources/fonts.pickle>`__ and writes the converted fonts to a new directory. The command below assumes that you saved the script in the current directory.

.. warning::

   Only convert pickle files from trusted sources, since loading them can execute code. The converter rejects global references but cannot guarantee that an arbitrary file is safe.

.. code-block:: bash

   python convert_crello_fonts.py /path/to/fonts.pickle ./crello-fonts

The font files and ``crello-fonts.json`` must remain together. Check the font licenses before redistributing them.

.. _layout-presets:

Render a design
---------------

The renderer uses its general text layout settings by default. The ``TextLayoutOptions.crello()`` preset adjusts line wrapping, letter spacing and alignment to approximate the original layout. Some designs may still look different.

.. code-block:: python

   from gd_renderer.datasets import Crello, load_crello_fonts
   from gd_renderer.rendering import Renderer, TextLayoutOptions

   dataset = Crello(split="validation")
   renderer = Renderer(
       fonts=load_crello_fonts("./crello-fonts"),
       text_layout=TextLayoutOptions.crello(),
   )
   design = dataset[0]
   renderer.render(design, max_size=1080).save("first.png")

The command-line option ``--crello`` applies the same layout preset to a saved design, as in ``gd-render design.json -o design.png --crello``.

Render and measure a split
--------------------------

For the first four records, the example limits previews to 512 px but measures each design at native resolution to preserve fine strokes. Replacing ``sample`` with ``dataset`` in both calls processes the entire split.

.. code-block:: python

   from gd_renderer.measure import measure_dataset
   from gd_renderer.rendering import BatchRenderer

   sample = Crello(split="validation[:4]")
   BatchRenderer(renderer=renderer).render(sample, "previews", max_size=512)
   results = measure_dataset(sample, renderer=renderer)
   results.to_csv("crello.csv")

Each row in ``crello.csv`` includes the design ID and the index used in the preview filename. See :doc:`batch` for parallel processing and :doc:`analysis` for an analysis of the validation split.
