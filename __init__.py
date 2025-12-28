import os
import json
import re
from aqt import mw
from aqt.editor import Editor
from aqt.qt import *
from aqt.utils import showInfo, tooltip
from anki.hooks import addHook

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False

# Load configuration
config_path = os.path.join(os.path.dirname(__file__), "config.json")

def load_config():
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

config = load_config()

# Configuration constants
STRATEGIES = config.get("strategies", {
    "Standard": {"max_width": 500, "alignment": "center"}
})
DECK_DEFAULTS = config.get("deck_defaults", {})
DEFAULT_STRATEGY = config.get("default_strategy", "Standard")
RESIZE_ON_PASTE = config.get("resize_on_paste", True)

# Track the current strategy for each editor instance
editor_strategies = {}

# ============================================================
# Image Resizing via HTML Editing (using BeautifulSoup)
# ============================================================

def build_style_string(max_width, min_width, alignment):
    """
    Build a CSS style string based on the given parameters.
    
    Args:
        max_width: Maximum width in pixels, or None to not set
        min_width: Minimum width in pixels, or None to not set
        alignment: Image alignment ("left", "center", or "right")
    
    Returns:
        CSS style string
    """
    styles = []
    styles.append("display: block")
    styles.append("height: auto")
    
    if max_width is not None:
        styles.append(f"max-width: {max_width}px")
    if min_width is not None:
        styles.append(f"min-width: {min_width}px")
        if max_width == min_width:
            styles.append(f"width: {min_width}px")
    
    if alignment == "center":
        styles.append("margin-left: auto")
        styles.append("margin-right: auto")
    elif alignment == "right":
        styles.append("margin-left: auto")
        styles.append("margin-right: 0")
    else:  # left
        styles.append("margin-left: 0")
        styles.append("margin-right: auto")
    
    return "; ".join(styles)

def update_img_style(img_tag, style_string):
    """
    Update the style attribute of an img element.
    Existing reshaper-related styles are replaced; other styles are preserved.
    
    Args:
        img_tag: BeautifulSoup img tag element
        style_string: New CSS style string to apply
    """
    # Properties managed by this addon
    reshaper_props = ['display', 'height', 'max-width', 'min-width', 'width', 'margin-left', 'margin-right']
    
    existing_style = img_tag.get('style', '')
    
    # Parse existing styles and filter out reshaper-managed properties
    if existing_style:
        parts = [p.strip() for p in existing_style.split(';') if p.strip()]
        filtered = []
        for part in parts:
            prop_name = part.split(':')[0].strip().lower()
            if prop_name not in reshaper_props:
                filtered.append(part)
        remaining = '; '.join(filtered)
        if remaining and not remaining.endswith(';'):
            remaining += '; '
        new_style = remaining + style_string
    else:
        new_style = style_string
    
    img_tag['style'] = new_style

def scale_images_in_html(html: str, max_width, min_width, alignment) -> str:
    """
    Apply styling to all <img> tags in the given HTML string.
    
    Args:
        html: HTML string to process
        max_width: Maximum width in pixels, or None to not set
        min_width: Minimum width in pixels, or None to not set
        alignment: Image alignment ("left", "center", or "right")
    
    Returns:
        Modified HTML string with styles applied to images
    """
    if not BS4_AVAILABLE:
        return html
    
    soup = BeautifulSoup(html, 'html.parser')
    imgs = soup.find_all('img')
    
    if not imgs:
        return html
    
    style_string = build_style_string(max_width, min_width, alignment)
    
    for img in imgs:
        # Skip images with the "icon" class
        if img.get('class') and 'icon' in img.get('class', []):
            continue
        update_img_style(img, style_string)
    
    return str(soup)

def apply_strategy_to_field(editor: Editor, strategy_name: str = None):
    """
    Apply a strategy to all images in the current field.
    
    This function modifies the note's field HTML directly and saves the changes,
    ensuring that the formatting persists after the note is saved.
    
    Args:
        editor: Anki Editor instance
        strategy_name: Name of the strategy to apply. If None, uses the current strategy.
    """
    if not BS4_AVAILABLE:
        tooltip("BeautifulSoup is not installed. This feature is unavailable.")
        return
    
    if strategy_name is None:
        strategy_name = editor_strategies.get(id(editor), DEFAULT_STRATEGY)
    
    strat = STRATEGIES.get(strategy_name)
    if not strat:
        tooltip(f"Strategy '{strategy_name}' not found.")
        return
    
    current_field = editor.currentField
    current_note = editor.note
    
    if current_field is None:
        tooltip("Please select a field first.")
        return
    
    if current_note is None:
        tooltip("No note is selected.")
        return
    
    field_html = current_note.fields[current_field]
    
    # Check if the field contains any images
    if '<img' not in field_html.lower():
        tooltip("No images found in this field.")
        return
    
    max_w = strat.get("max_width")
    min_w = strat.get("min_width")
    align = strat.get("alignment", "center")
    
    new_html = scale_images_in_html(field_html, max_w, min_w, align)
    
    if new_html == field_html:
        tooltip("No changes were made.")
        return
    
    # Update the field
    current_note.fields[current_field] = new_html
    
    # Save the note (if not in add mode)
    if not editor.addMode:
        current_note.flush()
    
    # Refresh the editor
    editor.loadNoteKeepingFocus()
    
    tooltip(f"Applied '{strategy_name}' style to images.")

def apply_strategy_to_all_fields(editor: Editor, strategy_name: str = None):
    """
    Apply a strategy to all images in all fields of the current note.
    
    Args:
        editor: Anki Editor instance
        strategy_name: Name of the strategy to apply
    """
    if not BS4_AVAILABLE:
        tooltip("BeautifulSoup is not installed. This feature is unavailable.")
        return
    
    if strategy_name is None:
        strategy_name = editor_strategies.get(id(editor), DEFAULT_STRATEGY)
    
    strat = STRATEGIES.get(strategy_name)
    if not strat:
        tooltip(f"Strategy '{strategy_name}' not found.")
        return
    
    current_note = editor.note
    
    if current_note is None:
        tooltip("No note is selected.")
        return
    
    max_w = strat.get("max_width")
    min_w = strat.get("min_width")
    align = strat.get("alignment", "center")
    
    changed = False
    for i, field_html in enumerate(current_note.fields):
        if '<img' in field_html.lower():
            new_html = scale_images_in_html(field_html, max_w, min_w, align)
            if new_html != field_html:
                current_note.fields[i] = new_html
                changed = True
    
    if not changed:
        tooltip("No images found to format.")
        return
    
    if not editor.addMode:
        current_note.flush()
    
    editor.loadNoteKeepingFocus()
    tooltip(f"Applied '{strategy_name}' style to all images.")

# ============================================================
# UI Components
# ============================================================

class ReshaperUI(QWidget):
    """
    Custom widget containing strategy dropdown and format button.
    Added to the Anki editor toolbar.
    """
    
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.layout = QHBoxLayout()
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(2)
        self.setLayout(self.layout)

        # Prevent focus stealing from the editor
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        # Strategy dropdown
        self.combo = QComboBox()
        self.combo.addItems(list(STRATEGIES.keys()))
        self.combo.setToolTip("Select image reshaping strategy")
        self.combo.setFocusPolicy(Qt.FocusPolicy.ClickFocus) 
        
        current = editor_strategies.get(id(editor), DEFAULT_STRATEGY)
        self.combo.setCurrentText(current)
        
        self.combo.currentTextChanged.connect(self.on_combo_changed)
        self.layout.addWidget(self.combo)

        # Format button
        self.btn = QPushButton("fmt")
        self.btn.setToolTip("Apply formatting to images in the current field")
        self.btn.setFixedWidth(40)
        
        self.btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn.clicked.connect(self.on_btn_clicked)
        self.layout.addWidget(self.btn)

    def on_combo_changed(self, text):
        """Handle strategy dropdown change."""
        # Return focus to the editor
        self.editor.web.setFocus()
        editor_strategies[id(self.editor)] = text

    def on_btn_clicked(self):
        """Handle format button click."""
        strategy_name = self.combo.currentText()
        apply_strategy_to_field(self.editor, strategy_name)

    def update_for_deck(self):
        """Update the selected strategy based on the current deck."""
        try:
            note = self.editor.note
            if note:
                did = note.model()['did']
                deck = mw.col.decks.get(did)
                if deck:
                    deck_name = deck['name']
                    default_strat = DECK_DEFAULTS.get(deck_name, DEFAULT_STRATEGY)
                    if default_strat in STRATEGIES:
                        if self.combo.currentText() != default_strat:
                            self.combo.setCurrentText(default_strat)
        except:
            pass

# ============================================================
# Hook Handlers
# ============================================================

def on_editor_init(editor: Editor):
    """Initialize strategy tracking for the editor."""
    current_strat = DEFAULT_STRATEGY
    editor_strategies[id(editor)] = current_strat

def setup_editor_buttons_revised(buttons, editor):
    """Add the ReshaperUI widget to the editor toolbar."""
    ui = ReshaperUI(editor)
    editor.reshaper_ui = ui
    
    layout = None
    if hasattr(editor, "iconsBox") and editor.iconsBox:
        layout = editor.iconsBox.layout()
    elif hasattr(editor, "buttonLayout"):
        layout = editor.buttonLayout
    else:
        if hasattr(editor, "widget"):
             if editor.widget.layout():
                 editor.widget.layout().insertWidget(0, ui)
                 return buttons

    if layout:
        layout.addWidget(ui)
    
    return buttons

def on_note_load(editor):
    """Update the strategy dropdown when a note is loaded."""
    if hasattr(editor, "reshaper_ui"):
        editor.reshaper_ui.update_for_deck()

# Register hooks
addHook("editor_did_init", on_editor_init)
addHook("setupEditorButtons", setup_editor_buttons_revised)
addHook("loadNote", on_note_load)
