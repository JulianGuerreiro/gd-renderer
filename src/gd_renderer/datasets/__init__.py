"""Dataset adapters are loaded only when requested."""

from typing import TYPE_CHECKING, Protocol

from ..design import Design
from .crello_fonts import load_crello_fonts

if TYPE_CHECKING:
    from .crello import Crello

__all__ = ["Crello", "DesignDataset", "load_crello_fonts"]


class DesignDataset(Protocol):
    """A collection that supports counting and indexing designs.

    A list already works. To build designs on demand, implement ``__len__()`` and
    ``__getitem__(index)`` for integer indices from zero through ``len(dataset) - 1``.
    See :doc:`/guides/batch` for parallel rendering.

    Examples
    --------
    >>> from gd_renderer import Design, Text
    >>> class Labels:
    ...     titles = ("Small", "Large")
    ...     def __len__(self):
    ...         return len(self.titles)
    ...     def __getitem__(self, index):
    ...         return Design(120, 60).add(Text(content=self.titles[index]))
    >>> Labels()[1].elements[0].text
    'Large'
    """

    def __len__(self) -> int: ...
    def __getitem__(self, index: int, /) -> Design: ...


def __getattr__(name):
    if name == "Crello":
        from .crello import Crello

        return Crello
    raise AttributeError(name)
