# Anki Image Reshaper

A simple Anki addon that automatically reshapes and aligns images.

## Features

- **Auto-Formatting**: Automatically applies the selected strategy when images are pasted or dropped.
- **Strategies**: Choose from multiple resizing strategies (e.g., Standard, Icon, Full Width).
- **Deck Defaults**: Automatically switches strategy based on the current deck.
- **Manual Control**: Select a strategy from the dropdown and apply it with the "fmt" button.

## How It Works

### Auto-Formatting on Paste/Drop

When you paste or drop an image, the addon applies CSS styles (e.g., `max-width`, alignment) to the image after it is inserted. **The original image is preserved at full resolution**, so you can switch to "Full Width" later to restore the original size.

### Manual Formatting with "fmt" Button

When you click the "fmt" button, the addon modifies the HTML of the current field using BeautifulSoup:

1. The field's HTML is parsed.
2. All `<img>` tags are updated with CSS styles (e.g., `max-width`, `margin-left`).
3. The modified HTML is saved back to the note.

This applies CSS-based sizing, which preserves the original image resolution.

## Dependencies

- **BeautifulSoup4**: Usually bundled with Anki. If not available, install via:
  ```bash
  pip install beautifulsoup4
  ```

## Configuration

You can customize strategies in `config.json`.

### Example Config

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

- `strategies`: Define named resizing rules. `min_width` can be used alongside `max_width`. If `min_width` == `max_width`, the image is forced to that exact size.
- `deck_defaults`: Map deck names to strategy names.
- `default_strategy`: The fallback strategy if no deck default is found.

## Installation

1. Copy the `anki-image-reshaper` folder to your Anki addons directory.
2. Restart Anki.

## License

MIT

