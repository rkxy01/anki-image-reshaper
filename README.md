# Anki Image Reshaper

**Anki Image Reshaper** is an add-on for the spaced repetition software [Anki](https://apps.ankiweb.net/). It automates image resizing and alignment within the Anki editor.

## Overview

Anki Image Reshaper applies CSS styles (such as `max-width` and `margin`) to images based on user-defined "Strategies". This allows for consistent control over displayed image size and position without altering the original image file's resolution.

Key features include:

*   **Automatic Formatting**: Automatically applies the selected strategy when images are pasted or dragged and dropped.
*   **Strategy Switching**: Select from multiple resizing configurations like "Standard", "Icon", or "Full Width" via a dropdown menu.
*   **Deck-Specific Defaults**: Automatically switches strategies based on the currently selected deck.
*   **Manual Application**: Apply the current strategy to existing images in a field using the "Apply" button.

## Mechanism

This add-on operates on the Anki Editor (WebView) as follows:

### Non-Destructive CSS Application

When an image is added to the editor or when the "Apply" button is clicked, the add-on adds CSS styles to the `<img>` tags.
For example, it appends styles like `max-width: 500px; margin: 0 auto;` to limit the display width and center the image.
Since the actual image data (pixel count) is not modified, you can easily restore the original display size by selecting the "Full Width" strategy.

## Configuration

Settings are managed via the `config.json` file located in the add-on folder.

### Configuration Example

```json
{
    "strategies": {
        "Standard": {
            "max_width": 500,
            "min_width": null,
            "alignment": "center"
        },
        "Icon": {
            "max_width": 50,
            "min_width": 50,
            "alignment": "left"
        }
    },
    "deck_defaults": {
        "My Icon Deck": "Icon"
    },
    "default_strategy": "Standard",
    "resize_on_paste": true
}
```

*   **strategies**: Defines resizing rules.
    *   `max_width`: Maximum display width (in pixels).
    *   `min_width`: Minimum display width (in pixels).
    *   `alignment`: Alignment (`center`, `left`, `right`).
*   **deck_defaults**: Maps deck names to strategy names. The add-on automatically switches strategies when a specific deck is selected.
*   **default_strategy**: The default strategy to use.
*   **resize_on_paste**: Whether to automatically apply styles when pasting images (`true`/`false`).

## Dependencies

*   **BeautifulSoup4**: Used for HTML parsing. This is typically bundled with Anki standard distributions.

## License

GNU General Public License v3.0
