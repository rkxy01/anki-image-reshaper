import os
import json
import re
from aqt import mw, gui_hooks
from aqt.editor import Editor, EditorWebView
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
# For manual "fmt" button
# ============================================================

def build_style_string(max_width, min_width, alignment):
    """
    Build a CSS style string based on the given parameters.
    
    If max_width and min_width are both None (Full Width mode),
    returns an empty string to clear existing styles and restore original size.
    """
    # Full Width mode: no size constraints, clear existing styles
    if max_width is None and min_width is None:
        return ""
    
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

def update_img_style(img_tag, style_string, clear_size=False):
    """
    Update the style attribute of an img element.
    
    Args:
        img_tag: BeautifulSoup img tag element
        style_string: New CSS style string to apply
        clear_size: If True, remove all size-related properties (for Full Width mode)
    """
    reshaper_props = ['display', 'height', 'max-width', 'min-width', 'width', 'margin-left', 'margin-right']
    
    existing_style = img_tag.get('style', '')
    
    if existing_style:
        parts = [p.strip() for p in existing_style.split(';') if p.strip()]
        filtered = []
        for part in parts:
            prop_name = part.split(':')[0].strip().lower()
            if prop_name not in reshaper_props:
                filtered.append(part)
        remaining = '; '.join(filtered)
        if style_string:
            if remaining and not remaining.endswith(';'):
                remaining += '; '
            new_style = remaining + style_string
        else:
            new_style = remaining
    else:
        new_style = style_string
    
    if new_style:
        img_tag['style'] = new_style
    elif 'style' in img_tag.attrs:
        del img_tag['style']

def scale_images_in_html(html: str, max_width, min_width, alignment) -> str:
    """
    Apply styling to all <img> tags in the given HTML string.
    """
    if not BS4_AVAILABLE:
        return html
    
    soup = BeautifulSoup(html, 'html.parser')
    imgs = soup.find_all('img')
    
    if not imgs:
        return html
    
    style_string = build_style_string(max_width, min_width, alignment)
    
    for img in imgs:
        if img.get('class') and 'icon' in img.get('class', []):
            continue
        update_img_style(img, style_string)
    
    return str(soup)

def apply_strategy_to_field(editor: Editor, strategy_name: str = None, show_tooltip: bool = True):
    """
    Apply a strategy to all images in the current field.
    """
    if not BS4_AVAILABLE:
        if show_tooltip:
            tooltip("BeautifulSoup is not installed. This feature is unavailable.")
        return False
    
    if strategy_name is None:
        strategy_name = editor_strategies.get(id(editor), DEFAULT_STRATEGY)
    
    strat = STRATEGIES.get(strategy_name)
    if not strat:
        if show_tooltip:
            tooltip(f"Strategy '{strategy_name}' not found.")
        return False
    
    current_field = editor.currentField
    current_note = editor.note
    
    if current_field is None:
        if show_tooltip:
            tooltip("Please select a field first.")
        return False
    
    if current_note is None:
        if show_tooltip:
            tooltip("No note is selected.")
        return False
    
    field_html = current_note.fields[current_field]
    
    if '<img' not in field_html.lower():
        if show_tooltip:
            tooltip("No images found in this field.")
        return False
    
    max_w = strat.get("max_width")
    min_w = strat.get("min_width")
    align = strat.get("alignment", "center")
    
    new_html = scale_images_in_html(field_html, max_w, min_w, align)
    
    if new_html == field_html:
        if show_tooltip:
            tooltip("No changes were made.")
        return False
    
    current_note.fields[current_field] = new_html
    
    if not editor.addMode:
        current_note.flush()
    
    editor.loadNoteKeepingFocus()
    
    if show_tooltip:
        tooltip(f"Applied '{strategy_name}' style to images.")
    return True

# ============================================================
# Auto-resize on Paste/Drop (using QImage scaling)
# Similar approach to ImageResizer addon
# ============================================================

def get_current_strategy_for_editor(editor_web_view: EditorWebView):
    """Get the current strategy for the editor."""
    editor = editor_web_view.editor
    strategy_name = editor_strategies.get(id(editor), DEFAULT_STRATEGY)
    return STRATEGIES.get(strategy_name)

def resize_qimage(img: QImage, max_width, min_width) -> QImage:
    """
    Resize a QImage based on max_width and min_width settings.
    
    Args:
        img: QImage to resize
        max_width: Maximum width in pixels
        min_width: Minimum width in pixels (for fixed-size images)
    
    Returns:
        Resized QImage
    """
    if img.isNull():
        return img
    
    current_width = img.width()
    target_width = None
    
    # Determine target width
    if min_width is not None and min_width == max_width:
        # Fixed size
        target_width = min_width
    elif max_width is not None and current_width > max_width:
        # Scale down to max_width
        target_width = max_width
    elif min_width is not None and current_width < min_width:
        # Scale up to min_width (if upscaling is desired)
        target_width = min_width
    
    if target_width is not None and target_width != current_width:
        return img.scaledToWidth(target_width, Qt.TransformationMode.SmoothTransformation)
    
    return img

def contains_image(mime: QMimeData) -> bool:
    """Check if the mime data contains an image."""
    if mime.hasImage() and mime.imageData() is not None:
        return True
    if mime.hasUrls():
        for url in mime.urls():
            url_str = url.toString().lower()
            if url_str.startswith("file://"):
                for ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.tiff']:
                    if url_str.endswith(ext):
                        return True
    return False

def on_editor_will_process_mime(
    mime: QMimeData, 
    editor_web_view: EditorWebView, 
    internal: bool, 
    extended: bool, 
    drop_event: bool
) -> QMimeData:
    """
    Hook called when paste/drop is about to be processed.
    Resize the image in the mime data before Anki processes it.
    """
    if not RESIZE_ON_PASTE:
        return mime
    
    if not contains_image(mime):
        return mime
    
    # Get the current strategy
    strat = get_current_strategy_for_editor(editor_web_view)
    if not strat:
        return mime
    
    max_w = strat.get("max_width")
    min_w = strat.get("min_width")
    align = strat.get("alignment", "center")
    
    # Try to get image data
    img = None
    
    if mime.hasImage() and mime.imageData() is not None:
        img = QImage(mime.imageData())
    elif mime.hasUrls():
        for url in mime.urls():
            url_str = url.toString()
            if url_str.startswith("file://"):
                # Local file
                if os.name == 'nt':  # Windows
                    file_path = url_str[8:]  # Remove "file:///"
                else:
                    file_path = url_str[7:]  # Remove "file://"
                img = QImage(file_path)
                if not img.isNull():
                    break
    
    # Schedule CSS styling after paste completes
    editor = editor_web_view.editor
    strategy_name = editor_strategies.get(id(editor), DEFAULT_STRATEGY)
    
    def apply_css_after_paste():
        """Apply CSS styling after paste is complete and fields are synced."""
        def do_apply():
            if editor.note is None:
                return
            # Apply to all fields that have images
            strat = STRATEGIES.get(strategy_name)
            if not strat:
                return
            max_w = strat.get("max_width")
            min_w = strat.get("min_width")
            align = strat.get("alignment", "center")
            
            changed = False
            for i, field_html in enumerate(editor.note.fields):
                if '<img' in field_html.lower():
                    new_html = scale_images_in_html(field_html, max_w, min_w, align)
                    if new_html != field_html:
                        editor.note.fields[i] = new_html
                        changed = True
            
            if changed:
                if not editor.addMode:
                    editor.note.flush()
                editor.loadNoteKeepingFocus()
        
        # First save the current field, then apply CSS
        editor.saveNow(do_apply)
    
    # Schedule after a delay to ensure paste completes
    QTimer.singleShot(200, apply_css_after_paste)
    
    # Note: We do NOT resize the actual image pixels here.
    # This preserves the original image so users can switch to "Full Width" later.
    # All sizing is done via CSS styles which can be changed.
    
    return mime

# ============================================================
# UI Components
# ============================================================

class ReshaperUI(QWidget):
    """
    Custom widget containing strategy dropdown and format button.
    """
    
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.layout = QHBoxLayout()
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(2)
        self.setLayout(self.layout)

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

# Register the paste/drop hook
try:
    gui_hooks.editor_will_process_mime.append(on_editor_will_process_mime)
except AttributeError:
    # Hook might not exist in older Anki versions
    pass
