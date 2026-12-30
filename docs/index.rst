gd-renderer
===========

.. image:: images/banner.png
   :alt: gd-renderer — Render and measure designs in Python.
   :class: home-banner

**gd-renderer** is a Python library for creating, rendering and measuring layered graphic designs. Each design consists of individually editable elements such as text, images and shapes. Designs can be saved as JSON or rendered with Skia as PNG or WebP images.

.. container:: home-posters

   .. container::

      .. image:: images/poster.png
         :alt: Render the Night Signals concert poster
         :target: tutorial/designs.html

      **Render**

      The renderer exports designs as PNG or WebP.

   .. container::

      .. image:: images/analysis.png
         :alt: Inspect the poster’s text bounds and element visibility
         :target: tutorial/measurement.html

      **Measure**

      Measurements reveal text overflow, overlap and hidden elements.

   .. container::

      .. image:: images/matinee.png
         :alt: Edit the poster to create the Day Signals matinee
         :target: tutorial/designs.html#edit-an-element

      **Edit**

      Each element’s content and position can change independently.

.. rubric:: Documentation

.. container:: home-docs

   .. container::

      **Getting started**

      :doc:`Install gd-renderer <installation>`, :doc:`render a design <tutorial/designs>` or use the :doc:`command line <reference/cli>`.

   .. container::

      **Tutorials**

      Work with :doc:`fonts <tutorial/fonts>` and :ref:`images <image-elements>`, or :doc:`measure text fit and element visibility <tutorial/measurement>`.

   .. container::

      **Guides**

      :doc:`Render <guides/batch>` and :doc:`measure <guides/analysis>` design datasets, work with :doc:`Crello <guides/crello>` or share :doc:`design files <guides/design-format>`.

   .. _home-api:

   .. container::

      **Reference**

      :doc:`reference/design` · :doc:`reference/rendering` · :doc:`reference/fonts` · :doc:`reference/datasets` · :doc:`reference/measure`

.. toctree::
   :caption: Getting started
   :hidden:
   :maxdepth: 1

   installation
   reference/cli

.. toctree::
   :caption: Tutorials
   :hidden:
   :maxdepth: 1

   tutorial/designs
   tutorial/fonts
   tutorial/measurement

.. toctree::
   :caption: Guides
   :hidden:
   :maxdepth: 1

   guides/batch
   guides/analysis
   guides/crello
   guides/design-format

.. toctree::
   :caption: Reference
   :hidden:
   :maxdepth: 1

   reference/design
   reference/rendering
   reference/fonts
   reference/datasets
   reference/measure

.. toctree::
   :caption: Advanced installation
   :hidden:
   :maxdepth: 1

   guides/patched-skia
   guides/native-acceleration

.. toctree::
   :caption: Development
   :hidden:
   :maxdepth: 1

   development
