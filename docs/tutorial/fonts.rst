Fonts and text layout
=====================

A :class:`~gd_renderer.Text` element can contain a plain string or a sequence of styled **spans**. A :class:`~gd_renderer.Span` applies a style to part of a sentence without creating a separate element.

In the example below, the first span makes “Live music” italic and the last makes “8 pm” bold (``weight=700``) and gold. All three spans inherit the font size from the text element.

.. container:: design-step

   .. literalinclude:: ../examples/typography.py
      :start-at: from gd_renderer import
      :end-before: # Narrow the invitation

   .. container:: invitation

      .. image:: /images/type/heading.png
         :alt: Live music starts at 8 pm on one line, with the time in bold gold.

      .. image:: /images/type/narrow.png
         :alt: The same sentence in a narrower space, with “at 8 pm” on the second line.

The renderer joins spans exactly as written, so the spaces at either end of ``" starts at "`` are part of the text. Without them, the sentence would read “Live musicstarts at8 pm”.

The first invitation omits the text element’s width and height. The box grows to fit the sentence, even if it extends past the canvas. Only an explicit line break (``\n``) starts a new line.

The second invitation is 600 px wide, with 48 px margins on either side of a 504 px text box. As the sentence wraps, the box grows taller and “8 pm” moves with the rest of the text. A separate element for the time would need repositioning.

.. literalinclude:: ../examples/typography.py
   :start-after: # Narrow the invitation

The exact line breaks depend on the system fonts. The element returned by ``renderer.resolve(narrow).elements[0]`` has the calculated dimensions, while the original element retains its automatic height.

.. _custom-fonts:

Load custom fonts
-----------------

A heading that fits on one machine may wrap on another if the system fonts have different character widths. Supplying the same font files to both renderers makes the layout more consistent.

The example below assumes that the ``fonts`` directory contains the regular and bold faces of Inter. The renderer loads the directory, while the text element specifies the family by name.

.. code-block:: python

   from gd_renderer import Design, Text
   from gd_renderer.rendering import Renderer

   custom = Renderer(fonts="./fonts", missing_fonts="error")
   title = Text(
       content="Live music",
       font_family="Inter", font_size=64, weight=700,
   )
   custom.render(Design(600, 100, [title])).save("custom.png")

For a single file, you can pass its path directly, for example ``Renderer(fonts="./fonts/Inter-Regular.ttf")``. The renderer accepts TTF, OTF and TTC files.

The family name comes from inside the font file and can differ from the filename. :class:`~gd_renderer.fonts.FontRegistry` lists the families and styles available in a directory.

.. code-block:: python

   from gd_renderer.fonts import FontRegistry

   fonts = FontRegistry()
   fonts.add_directory("./fonts")
   for family in fonts.families():
       for style in fonts.styles(family):
           print(family, style)

.. code-block:: text
   :class: example-output

   Inter FontStyle(weight=400, italic=False, width=5)
   Inter FontStyle(weight=700, italic=False, width=5)

By default, the renderer issues a warning and allows a substitute when a family is missing. Skia can also draw individual characters with a fallback font. With ``missing_fonts="error"``, a missing family or a character with no available glyph stops the export.

For fonts that require repairs, ``FontRegistry(font_cache_dir="./font-cache")`` caches the repaired files across runs. Fonts that need no repairs bypass the cache.

Line and letter spacing
-----------------------

The ``letter_spacing`` setting adds space between letters, in pixels, either across a text element or within a single span. In the examples below, the same capital letters take up more width as the spacing increases.

.. container:: type-comparison

   .. figure:: /images/type/letters-0.png
      :alt: Live music in capitals with normal spacing.

      ``letter_spacing=0``

   .. figure:: /images/type/letters-1.png
      :alt: Live music with slightly wider gaps between letters.

      ``letter_spacing=3``

   .. figure:: /images/type/letters-2.png
      :alt: Live music with the widest gaps between letters.

      ``letter_spacing=6``

A little extra space between lines can make a schedule easier to follow. The text element’s ``line_spacing`` setting multiplies the font size, so a value of ``1.25`` gives a 64 px font a line height of 80 px.

.. container:: type-comparison

   .. figure:: /images/type/lines-0.png
      :alt: Three schedule entries with a line height of 64 pixels.

      ``line_spacing=1.0``

   .. figure:: /images/type/lines-1.png
      :alt: The same entries with a line height of 80 pixels.

      ``line_spacing=1.25``

   .. figure:: /images/type/lines-2.png
      :alt: The same entries with a line height of 96 pixels.

      ``line_spacing=1.5``

Standard Skia rounds fractional line heights to whole pixels. If the last row needs to line up precisely with other elements, see :doc:`/guides/patched-skia`.

Wrapping and overflow
---------------------

The width of a text box determines where lines wrap. A word that is wider than the box can extend past its right edge, while additional lines can extend below the box and cover nearby elements.

In all three examples, “soundtracks” is wider than the shaded box, whose right edge is marked in coral. Only the wrapping mode changes.

.. container:: type-comparison

   .. figure:: /images/type/word.png
      :alt: Soundtracks stays whole on the second line and crosses the right edge.

      **Word.** The default keeps “soundtracks” together even when it crosses the edge.

   .. figure:: /images/type/character.png
      :alt: Soundtracks splits across two lines inside the box.

      **Character.** The word breaks across two lines to fit the box.

   .. figure:: /images/type/none.png
      :alt: New soundtracks continues on one line beyond the box.

      **None.** The title stays on one line unless you insert a line break.

In a narrow column, ``"character"`` allows long names or codes to break across lines. With ``"none"``, only explicit newlines (``\n``) start a new line.

.. code-block:: python

   from gd_renderer import Design, Text
   from gd_renderer.rendering import Renderer, TextLayoutOptions

   label = Text(
       width=280, height=160, content="New soundtracks",
       font_size=64, line_spacing=1.25,
   )
   renderer = Renderer(text_layout=TextLayoutOptions(wrap_mode="character"))
   renderer.render(Design(720, 320, [label])).save("wrapped.png")

Crello layout preset
--------------------

The :ref:`Crello preset <layout-presets>` uses the height of the text box to decide whether to give a title more room horizontally. Both examples use the same typeface. The blue area shows the text box and the red line marks its right edge.

.. container:: measure-pair

   .. figure:: /images/general.png
      :alt: Night Signals wraps onto a second line below the text box.

      **General.** The title wraps at the space and extends below the box.

   .. figure:: /images/crello.png
      :alt: Night Signals stays on one line and crosses the red edge.

      **Crello.** The title stays on one line and extends past the right edge.

.. seealso::

   :doc:`Measure text overflow <measurement>` to find text that extends beyond its box.
