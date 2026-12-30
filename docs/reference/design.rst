Designs and elements
====================

A ``Design`` stores its elements in drawing order, from back to front. Each element is a rectangle, ellipse, image or piece of text. A ``Span`` belongs to a text element and has no position of its own.

The constructors convert NumPy integer, floating-point and boolean scalars to their Python equivalents. Canvas dimensions and font weights require integers, even when a floating-point value such as ``640.0`` represents a whole number.

.. currentmodule:: gd_renderer

.. autosummary::
   :toctree: generated

   Design
   Ellipse
   Image
   Rectangle
   Span
   Text

Loading images
--------------

.. autofunction:: gd_renderer.io.load_image

.. seealso::

   :doc:`/tutorial/designs`.
