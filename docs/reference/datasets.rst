Datasets
========

To render or measure a collection, gd-renderer needs its length and a way to retrieve a design by index. A Python list works for small collections, while an adapter such as ``Crello`` can load designs on demand.

.. currentmodule:: gd_renderer.datasets

.. autosummary::
   :toctree: generated

   Crello
   DesignDataset
   load_crello_fonts

The :doc:`Crello adapter </guides/crello>` requires optional dependencies.

.. seealso::

   :doc:`/guides/batch`.
