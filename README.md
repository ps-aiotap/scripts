# extract-podcast-transcript

Extract full transcripts from **Apple Podcasts** on macOS.

The Podcasts app only lets you copy transcript text in small chunks. This script reads the cached TTML file from your local Podcasts library and writes the full transcript to a file.

## Requirements

- macOS with Apple Podcasts installed
- Python 3.9+
- Episode transcript must be cached locally (open transcript in Podcasts or download the episode first)

## Usage

```bash
# List matching episodes
python3 extract_podcast_transcript.py --list "local AI"

# Extract to file
python3 extract_podcast_transcript.py "Why Local AI Matters" --podcast "AI Daily Brief" -o transcript.txt

# Print TTML source path only
python3 extract_podcast_transcript.py "Why Local AI Matters" --show-path

# Output formats: paragraphs (default), plain, sentences
python3 extract_podcast_transcript.py "Episode title" -f plain -o transcript.txt
```

## Options

| Flag | Description |
|------|-------------|
| `--podcast`, `-p` | Filter by podcast name (substring) |
| `--list`, `-l` | List matches without extracting |
| `--output`, `-o` | Write to file instead of stdout |
| `--format`, `-f` | `paragraphs`, `plain`, or `sentences` |
| `--show-path` | Print cached TTML file path |

## How it works

1. Queries `~/Library/Group Containers/243LU875E5.groups.com.apple.podcasts/Documents/MTLibrary.sqlite`
2. Resolves the episode's `ZTRANSCRIPTIDENTIFIER`
3. Reads the cached TTML from `.../Library/Cache/Assets/TTML/`
4. Converts TTML to plain text

## License

MIT
