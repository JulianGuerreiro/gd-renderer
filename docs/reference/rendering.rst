Rendering
=========

``Renderer`` holds the font and text layout settings used to draw a design. You can reuse the same renderer for individual images and for batch exports by passing it to ``BatchRenderer``.

.. currentmodule:: gd_renderer.rendering

.. autosummary::
   :toctree: generated

   BatchRenderer
   MissingFontError
   Renderer
   TextLayoutOptions

Wrapping modes
--------------

``Renderer()`` uses word wrapping by default. The Crello preset (``text_layout=TextLayoutOptions.crello()``) enables height-aware wrapping and Crello letter spacing. Both presets preserve explicit newlines.

.. list-table::
   :header-rows: 1

   * - ``wrap_mode``
     - Behavior with a fixed width
   * - ``word``
     - Widens the layout when needed to keep long words together. Ink can extend beyond the box.
   * - ``character``
     - Allows Skia to split a long word to fit a narrow column.
   * - ``height``
     - If wrapping makes the text too tall, the renderer widens a single-line layout to fit its content or a multiline layout to fit its longest word. Text can still overflow vertically.
   * - ``none``
     - Preserves only explicit breaks, even if a line extends past the box.

Stored line breaks
------------------

Some datasets supply ``Text.line_indices`` with one nonnegative integer per character, including newlines. The ``line_break_policy`` setting on :class:`TextLayoutOptions` determines how the renderer interprets those labels.

.. list-table::
   :class: definitions
   :header-rows: 1

   * - ``line_break_policy``
     - Behavior with stored labels
   * - ``auto``
     - Ignores stored labels and wraps the text automatically. Both presets use this default.
   * - ``prefer``
     - Uses valid labels if the lines fit or automatic wrapping would make the text too tall. Invalid labels trigger automatic wrapping.
   * - ``strict``
     - Uses the supplied labels even if the lines overflow. Invalid labels raise ``ValueError`` during layout.

Without labels, all three policies use the selected wrapping mode. Accepted labels override automatic wrapping.
