"""Build the reference from the installed package."""

from docutils import nodes

project = "gd-renderer"
extensions = ["sphinx_design", "sphinx.ext.autodoc", "sphinx.ext.autosummary", "sphinx.ext.napoleon"]
templates_path = ["_templates"]
html_theme = "furo"
html_title = project
html_show_sourcelink = False
exclude_patterns = ["_build"]
autodoc_typehints = "description"
autodoc_member_order = "bysource"
pygments_style = "default"
pygments_dark_style = "github-dark"

html_logo = "images/bounds.png"
html_favicon = "images/favicon.png"
html_static_path = ["_static"]
html_extra_path = ["_extra"]
html_css_files = ["branding.css"]


html_theme_options = {
    "light_css_variables": {
        "color-brand-primary": "#09675f",
        "color-brand-content": "#08665e",
        "color-brand-visited": "#455870",
        "color-link--hover": "#b03927",
        "color-link--visited--hover": "#b03927",
        "color-sidebar-background": "#f4f8f7",
    },
    "dark_css_variables": {
        "color-brand-primary": "#80d6c9",
        "color-brand-content": "#90ddd2",
        "color-brand-visited": "#b1c1dd",
        "color-link--hover": "#ff9987",
        "color-link--visited--hover": "#ff9987",
        "color-sidebar-background": "#142326",
    },
}


def hide_result_constructor(app, what, name, obj, options, signature, return_annotation):
    """Readers inspect results and implement the dataset protocol."""
    if what == "class" and name.endswith(("Metrics", ".DesignDataset")):
        app.env.current_document.autodoc_annotations.pop(name, None)
        return "", None


def trim_example_lines(app, doctree):
    """Exclude blank lines captured before literalinclude end markers."""
    for block in doctree.findall(nodes.literal_block):
        if block.rawsource.endswith("\n\n") and block.rawsource == block.astext():
            block.rawsource = block.rawsource.rstrip("\n") + "\n"
            block[0] = nodes.Text(block.rawsource)


def setup(app):
    app.connect("doctree-read", trim_example_lines)
    # Run after Sphinx records the constructor annotations.
    app.connect("autodoc-process-signature", hide_result_constructor, priority=800)
