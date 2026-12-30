Creating and editing designs
============================

A :class:`~gd_renderer.Design` consists of a canvas and an ordered sequence of elements. Each element represents text, an image or a shape. Editing an element returns a new design, so you can render several variations from the same starting point.

Create a canvas
---------------

The landscape below starts with an empty 800 × 440 px canvas and a dark teal background.

.. literalinclude:: ../examples/design.py
   :start-after: # Create a design
   :end-before: # Add shapes

Add shapes
----------

Each element’s ``x`` and ``y`` coordinates correspond to the top left position of its bounding box before rotation. The origin is at the top left of the canvas, with ``x`` increasing to the right and ``y`` increasing downwards.

The example below draws a sun as an ellipse with equal width and height, then rotates two rounded rectangles to form hills. Because the renderer draws elements in list order, the hills cover part of the sun, while the corners that extend beyond the canvas edges are clipped.

Each edit returns a new design. Here, ``canvas.add(...)`` creates the landscape and leaves the original canvas empty.

.. container:: design-step

   .. literalinclude:: ../examples/design.py
      :start-after: # Add shapes
      :end-before: # Add text

   .. image:: /images/landscape.png
      :alt: A gold sun behind two overlapping teal hills

Add text
--------

The caption and title sit above the landscape, with a short gold rectangle beneath the title. A ``Span`` allows individual parts of a text element to have different styles. Here, the title consists of two spans, one for “Hello” in bold and another for “World” in italics.

.. literalinclude:: ../examples/design.py
   :start-after: # Add text
   :end-before: # Render and save

Render and save the design
--------------------------

The example saves the finished image as a PNG and the design itself as :doc:`JSON </guides/design-format>`. The JSON file keeps the sun, hills and lettering editable. Since the renderer uses system fonts here, the lettering may look different on your machine.

.. container:: design-step

   .. literalinclude:: ../examples/design.py
      :start-after: # Render and save
      :end-before: # Edit an element

   .. image:: /images/design.png
      :alt: Cream lettering beside a gold sun and teal hills

Edit an element
---------------

The sunset version starts from the saved JSON file. The ``with_changes`` method gives the sky a purple background, while ``update_element`` moves the sun down by 92 px and changes its color to coral. The sun is the first element, so its index is ``0``. Saving the sunset under a different name preserves the original design.

.. container:: design-step

   .. literalinclude:: ../examples/design.py
      :start-after: # Edit an element
      :end-before: # Add an image

   .. image:: /images/sunset.png
      :alt: The same design with a purple sky and a coral sun setting behind the hills

.. _image-elements:

Add an image
------------

The following example assumes that :download:`coffee.png <../examples/coffee.png>` is in the working directory. :func:`~gd_renderer.io.load_image` loads the photograph from disk. It sits on a cream rectangle large enough to leave a 24 px border on all four sides.

.. container:: design-step

   .. literalinclude:: ../examples/design.py
      :start-after: # Add an image

   .. image:: /images/print.png
      :alt: A photograph of a cup of coffee in a cream frame on a navy background

Setting the width to 480 px scales the 600 × 400 px photograph to 480 × 320 px. If specifying only the height, gd-renderer adjusts the width in the same way to preserve the proportions. With neither dimension specified, the image retains its original size. With both specified, it stretches to fit the bounding box.

Photo by Rachel Michetti, courtesy of Pikolo Espresso Bar, via `scikit-image <https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.coffee>`_ (CC0).

.. seealso::

   :doc:`fonts` and :doc:`measurement`.
