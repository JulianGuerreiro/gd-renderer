Working with design files
=========================

A design file keeps the text, images and shapes in a design editable. Once we have converted a dataset to design files, we can render or measure the designs again without loading the original dataset. Since gd-renderer stores designs as JSON, other applications can also read and write them directly.

JSON structure
--------------

A design file contains the canvas dimensions and an ordered list of elements. Each element has a ``type`` that determines which fields it accepts. Elements are drawn from back to front in the order they appear in the list, so later elements can cover earlier ones.

The example below describes a single text element on a dark background. The two spans allow “world” to appear in bold and gold.

.. code-block:: json

   {
     "width": 640,
     "height": 200,
     "background": "#102E35",
     "elements": [
       {
         "type": "text",
         "x": 32,
         "y": 56,
         "font_size": 60,
         "color": "#FFFFFF",
         "content": [
           {"content": "Hello "},
           {"content": "world", "weight": 700, "color": "#FABD66"}
         ]
       }
     ]
   }

The :download:`JSON schema </../src/gd_renderer/io/design.schema.json>` (Draft 7) lists the required and optional fields for each element type. Applications that generate design files can use it to check their output before loading it into gd-renderer.

Embedded and shared images
--------------------------

By default, each image is stored as a Base64-encoded PNG in ``image.png_base64``. This keeps the entire design in one file, which makes it easy to share.

When many designs use the same photograph or logo, storing a copy in every file can take up considerable space. With ``assets_dir``, designs saved in the same directory can share a single copy of each image.

.. code-block:: python

   design.save("design.json", assets_dir="assets")

Each image now has an ``image.path`` such as ``assets/<sha256>.png``. The filename is based on the image contents, so identical PNGs share a file. Saving an edited design leaves unused images in place because other designs may still reference them.

``Design.load("design.json")`` resolves these paths relative to the design file. Moving or sharing the design therefore requires keeping the assets directory in the same relative location.

What a design file preserves
----------------------------

A design file stores the font settings but does not include the fonts themselves. Reproducing a render requires the same fonts, Skia build and text layout settings.

Automatic dimensions remain automatic when a design is saved. If the size of a text box needs to stay fixed after editing the text, ``renderer.resolve(design).save("fixed.json")`` saves the current dimensions of all elements.

Image elements preserve the rasterized pixels. The original compressed files and any SVG drawing instructions cannot be recovered from the stored PNGs.

.. warning::

   Design files and their assets should come from trusted sources. The loader rejects unknown fields and element types, absolute paths, URLs, parent directory traversal and links outside the design directory. It does not limit the file size or the number of decoded pixels.
