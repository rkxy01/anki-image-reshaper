# Anki Image Reshaper

A simple Anki addon that automatically reshapes and aligns images.

## Features

- **Strategies**: Choose from multiple resizing strategies (e.g., Standard, Icon, Full Width).
- **Deck Defaults**: Automatically switches strategy based on the current deck.
- **Manual Control**: Select a strategy from the dropdown in the editor and apply it to images with the "fmt" button.

## How It Works

This addon modifies the HTML of note fields directly using BeautifulSoup. When you click the "fmt" button:

1. The current field's HTML is parsed.
2. All `<img>` tags are updated with CSS styles (e.g., `max-width`, `margin-left`).
3. The modified HTML is saved back to the note.

This ensures that the formatting persists when the card is reviewed or synced.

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

