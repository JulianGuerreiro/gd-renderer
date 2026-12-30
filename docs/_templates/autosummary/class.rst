{{ objname | escape | underline }}

.. currentmodule:: {{ module }}

.. autoclass:: {{ objname }}
{% if objname != 'FontStyle' %}   :members:
{% endif %}
{% if objname.endswith("Metrics") %}
.. include:: ../fields/{{ objname }}.inc
{% endif %}
